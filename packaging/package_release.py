#!/usr/bin/env python3
"""Validate and archive the Kanshasai Subtitle Renderer release."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import tomllib  # ty: ignore[import-not-found]  # release tooling runs on Python 3.12
from build_overlay import OVERLAY_FILES, missing_overlay_files, unexpected_overlay_entries
from build_renderer import RENDERER_DIR_NAME, wrong_renderer_files
from embed_web import render_module as render_embedded_web
from plugin_files import PANEL_DIR_NAME, PLUGIN_MANIFEST_NAME, wrong_plugin_files

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "kanshasai-subtitle-renderer"
EXECUTABLE_NAME = f"{APP_NAME}.exe"
DIST_ROOT = PACKAGE_ROOT / "dist"
ARCHIVE_DIR = DIST_ROOT / "release"
CHECKSUMS_NAME = "SHA256SUMS.txt"
OVERLAY_DIR_NAME = "steamvr-overlay"
README_TXT_NAME = "README.txt"
README_TXT_SOURCE = PACKAGE_ROOT / "packaging" / README_TXT_NAME
LICENSE_TXT_NAME = "LICENSE.txt"
LICENSE_SOURCE = PACKAGE_ROOT / "LICENSE"
SUBTITLES_DIR_NAME = "subtitles"
# 主包顶层只能有这些文件和文件夹。steamvr-overlay/ 是否必须有，由 --require-overlay 决定。
TOP_LEVEL_NAMES = frozenset(
    {
        EXECUTABLE_NAME,
        "_internal",
        OVERLAY_DIR_NAME,
        RENDERER_DIR_NAME,
        SUBTITLES_DIR_NAME,
        PLUGIN_MANIFEST_NAME,
        PANEL_DIR_NAME,
        README_TXT_NAME,
        LICENSE_TXT_NAME,
    }
)
SERVER_START_TIMEOUT = 60
# 不经过系统代理：代理访问不到本机的控制台。
LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
CHUNK_SIZE = 1024 * 1024
SEVENZIP_ENV_VAR = "KANSHASAI_SUBTITLE_RENDERER_7Z"
SEVENZIP_COMPRESSION_ARGS = ("-t7z", "-mx=9", "-mfb=273", "-ms=on", "-mmt=2", "-bd", "-y")


class ReleaseError(RuntimeError):
    """Raised when a release cannot be built or verified safely."""


@dataclass(frozen=True)
class SevenZipEntry:
    """One file or directory entry reported by 7-Zip's technical listing."""

    name: str
    is_dir: bool
    encrypted: bool


def read_project_version(package_root: Path = PACKAGE_ROOT) -> str:
    with open(package_root / "pyproject.toml", "rb") as stream:
        data = tomllib.load(stream)
    try:
        return str(data["project"]["version"])
    except (KeyError, TypeError) as exc:
        raise ReleaseError(f"Could not read project.version from {package_root / 'pyproject.toml'}") from exc


def read_package_version(package_root: Path = PACKAGE_ROOT) -> str:
    init_file = package_root / "kanshasai_subtitle_renderer" / "__init__.py"
    try:
        tree = ast.parse(init_file.read_text(encoding="utf-8"), filename=str(init_file))
    except (OSError, SyntaxError) as exc:
        raise ReleaseError(f"Could not read {init_file}") from exc
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets):
            continue
        try:
            value = ast.literal_eval(node.value)
        except (ValueError, SyntaxError) as exc:
            raise ReleaseError(f"Could not read __version__ from {init_file}") from exc
        if isinstance(value, str):
            return value
    raise ReleaseError(f"Could not find __version__ in {init_file}")


def release_tag(version: str) -> str:
    return f"{APP_NAME}@{version}"


def main_archive_name(version: str) -> str:
    return f"{release_tag(version)}-windows-x64.7z"


def validate_release_tag(tag: str, version: str) -> None:
    expected = release_tag(version)
    if tag != expected:
        raise ReleaseError(
            f"Release tag {tag!r} does not match pyproject.toml version {version!r}; expected {expected!r}."
        )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_7zip() -> str:
    override = os.environ.get(SEVENZIP_ENV_VAR)
    if override:
        if Path(override).is_file():
            return str(Path(override).resolve())
        resolved = shutil.which(override)
        if resolved:
            return resolved
        raise ReleaseError(f"{SEVENZIP_ENV_VAR} does not point to a 7-Zip executable: {override}")
    for command in ("7z", "7zz", "7za"):
        resolved = shutil.which(command)
        if resolved:
            return resolved
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            if not base:
                continue
            for name in ("7z.exe", "7zz.exe"):
                candidate = Path(base) / "7-Zip" / name
                if candidate.is_file():
                    return str(candidate)
    raise ReleaseError(
        f"7-Zip command-line program was not found. Install 7-Zip or set {SEVENZIP_ENV_VAR} to the executable path."
    )


def _run_7zip(args: Sequence[str], *, operation: str, cwd: Path | None = None) -> str:
    try:
        completed = subprocess.run(
            [find_7zip(), *args],
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as exc:
        raise ReleaseError(f"Could not run 7-Zip to {operation}: {exc}") from exc
    if completed.returncode != 0:
        output = "\n".join(part.strip() for part in (completed.stdout, completed.stderr) if part.strip())
        if len(output) > 2000:
            output = output[-2000:]
        detail = f": {output}" if output else "."
        raise ReleaseError(f"7-Zip could not {operation} (exit code {completed.returncode}){detail}")
    return completed.stdout


def _create_7zip_archive(archive_path: Path, inputs: Sequence[str], *, cwd: Path) -> None:
    archive_path = archive_path.resolve()
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = archive_path.with_name(archive_path.name + ".tmp")
    if temporary.exists():
        temporary.unlink()
    try:
        _run_7zip(
            ["a", *SEVENZIP_COMPRESSION_ARGS, str(temporary), *inputs],
            cwd=cwd,
            operation=f"create {archive_path.name}",
        )
        os.replace(temporary, archive_path)
    except BaseException:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass
        raise


def _list_7zip_entries(archive_path: Path) -> list[SevenZipEntry]:
    if not archive_path.is_file():
        raise ReleaseError(f"Missing release archive: {archive_path}")
    output = _run_7zip(
        ["l", "-slt", "-ba", str(archive_path)],
        operation=f"list {archive_path.name}",
    )
    raw_entries: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in output.splitlines():
        if not line.strip():
            if current:
                raw_entries.append(current)
                current = {}
            continue
        key, separator, value = line.partition(" = ")
        if separator:
            current[key] = value
    if current:
        raw_entries.append(current)

    entries: list[SevenZipEntry] = []
    for raw in raw_entries:
        path_text = raw.get("Path")
        if path_text is None:
            raise ReleaseError(f"{archive_path.name}: 7-Zip returned an entry without a path.")
        name = path_text.replace("\\", "/")
        if name.endswith("/"):
            name = name.rstrip("/")
        attributes = raw.get("Attributes", "")
        entries.append(
            SevenZipEntry(
                name=name,
                is_dir=attributes.startswith("D") or raw.get("Folder") == "+",
                encrypted=raw.get("Encrypted") == "+",
            )
        )
    return entries


def _validate_7zip_entries(entries: Sequence[SevenZipEntry], archive_name: str) -> None:
    names = [entry.name for entry in entries]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise ReleaseError(f"{archive_name} contains duplicate entries: {duplicates}")
    for entry in entries:
        if entry.encrypted:
            raise ReleaseError(f"{archive_name} must not contain encrypted entries: {entry.name}")
        if not entry.name or ":" in entry.name:
            raise ReleaseError(f"{archive_name} contains an unsafe archive path: {entry.name!r}")
        pure = PurePosixPath(entry.name)
        if pure.is_absolute() or any(part in ("", ".", "..") for part in entry.name.split("/")):
            raise ReleaseError(f"{archive_name} contains an unsafe archive path: {entry.name!r}")


def _extract_7zip(archive_path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    _run_7zip(
        ["x", "-y", "-bd", f"-o{destination.resolve()}", str(archive_path.resolve())],
        operation=f"extract {archive_path.name}",
    )


def read_release_readme(package_root: Path = PACKAGE_ROOT) -> bytes:
    path = package_root / "packaging" / README_TXT_NAME
    if not path.is_file():
        raise ReleaseError(f"Missing release README: {path}")
    content = path.read_bytes()
    try:
        content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ReleaseError(f"Release README is not valid UTF-8: {path}") from exc
    if not content.strip():
        raise ReleaseError(f"Release README is empty: {path}")
    return content


def validate_embedded_web(package_root: Path) -> None:
    embedded_path = package_root / "kanshasai_subtitle_renderer" / "embedded_web.py"
    if not embedded_path.is_file():
        raise ReleaseError(f"Missing embedded web module: {embedded_path}")
    try:
        expected = render_embedded_web(package_root)
    except OSError as exc:
        raise ReleaseError(f"Could not read console web sources or compiled catalogs: {exc}") from exc
    if embedded_path.read_text(encoding="utf-8") != expected:
        raise ReleaseError(
            "kanshasai_subtitle_renderer/embedded_web.py is out of date; run: python packaging/embed_web.py"
        )


def validate_overlay(run_dir: Path, *, required: bool = False) -> None:
    """检查可选的 SteamVR 组件文件夹。

    正式发布时 ``required`` 为真，避免漏掉组件；在没有 Visual Studio 的电脑上仍然可以打包测试。
    """
    overlay_dir = run_dir / OVERLAY_DIR_NAME
    if not overlay_dir.exists():
        if required:
            raise ReleaseError(
                f"The main package must contain the SteamVR overlay helper, but {overlay_dir} is missing. "
                "Run: python packaging/build_overlay.py, then build with PyInstaller again."
            )
        return
    missing = missing_overlay_files(overlay_dir)
    if missing:
        raise ReleaseError(f"The SteamVR overlay folder is incomplete; missing in {overlay_dir}: " + ", ".join(missing))
    unexpected = unexpected_overlay_entries(overlay_dir)
    if unexpected:
        raise ReleaseError(
            f"The SteamVR overlay folder must contain only {', '.join(OVERLAY_FILES)}; "
            f"found in {overlay_dir}: " + ", ".join(unexpected)
        )


def validate_subtitle_folders(run_dir: Path) -> None:
    """主包带核对过的字幕渲染器和空的字幕文件夹。字幕是第三方内容，不分发。"""
    renderer = run_dir / RENDERER_DIR_NAME
    wrong = wrong_renderer_files(renderer)
    if wrong:
        raise ReleaseError(
            f"The subtitle renderer in {renderer} has missing, changed or extra files: {', '.join(wrong)}. "
            "Run: python packaging/build_renderer.py, then build with PyInstaller again."
        )
    subtitles = run_dir / SUBTITLES_DIR_NAME
    if not subtitles.is_dir() or any(subtitles.iterdir()):
        raise ReleaseError(f"The main package must contain an empty subtitles folder: {subtitles}")


def validate_plugin_files(run_dir: Path) -> None:
    """主包带 plugin.json 和页面组件，其他程序靠它们加载本工具。plugin.json 里的版本必须是程序的版本。"""
    wrong = wrong_plugin_files(run_dir, read_package_version())
    if wrong:
        raise ReleaseError(
            f"The plugin files in {run_dir} are missing, changed or extra: {', '.join(wrong)}. "
            "Build with PyInstaller again."
        )


def validate_dist(run_dir: Path, *, require_overlay: bool = False) -> None:
    if not run_dir.is_dir():
        raise ReleaseError(f"Frozen build output directory is missing: {run_dir}")
    required = (EXECUTABLE_NAME, README_TXT_NAME, LICENSE_TXT_NAME)
    missing = [name for name in required if not (run_dir / name).is_file()]
    if not (run_dir / "_internal").is_dir():
        missing.append("_internal")
    if missing:
        raise ReleaseError("The frozen build output is incomplete; missing: " + ", ".join(missing))
    unexpected = sorted(path.name for path in run_dir.iterdir() if path.name not in TOP_LEVEL_NAMES)
    if unexpected:
        raise ReleaseError("The main package contains unexpected files or folders: " + ", ".join(unexpected))
    if (run_dir / README_TXT_NAME).read_bytes() != read_release_readme():
        raise ReleaseError(
            f"The main package {README_TXT_NAME} does not match packaging/{README_TXT_NAME}: "
            f"{run_dir / README_TXT_NAME}"
        )
    if (run_dir / LICENSE_TXT_NAME).read_bytes() != LICENSE_SOURCE.read_bytes():
        raise ReleaseError(f"The main package {LICENSE_TXT_NAME} does not match LICENSE: {run_dir / LICENSE_TXT_NAME}")
    loose_web_assets = [
        f"_internal/kanshasai_subtitle_renderer/{name}"
        for name in ("locale", "static", "templates")
        if (run_dir / "_internal" / "kanshasai_subtitle_renderer" / name).exists()
    ]
    if loose_web_assets:
        raise ReleaseError(
            "Flask templates, static files and message catalogs must be embedded in the executable; found loose files: "
            + ", ".join(loose_web_assets)
        )
    validate_overlay(run_dir, required=require_overlay)
    validate_subtitle_folders(run_dir)
    validate_plugin_files(run_dir)


def run_frozen_self_check(run_dir: Path) -> None:
    exe = run_dir / EXECUTABLE_NAME
    env = os.environ.copy()
    env["KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER"] = "1"
    try:
        completed = subprocess.run(
            [str(exe), "--self-check"],
            cwd=str(run_dir),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ReleaseError(f"Could not run the frozen application self-check: {exc}") from exc
    if completed.stdout:
        print(completed.stdout.rstrip())
    if completed.stderr:
        print(completed.stderr.rstrip(), file=sys.stderr)
    if completed.returncode != 0:
        raise ReleaseError(f"The frozen application self-check failed with exit code {completed.returncode}.")


def _get_json(url: str) -> Any:
    with LOCAL_OPENER.open(url, timeout=10) as response:
        return json.load(response)


def check_server(command: Sequence[str], cwd: Path) -> None:
    """启动控制台，确认状态和字幕两个接口有正确的回答，再结束它。"""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {**os.environ, "KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "1", "KANSHASAI_SUBTITLE_RENDERER_PORT": str(port)}
    # Windows 上和双击启动一样使用单独的命令窗口。输出到管道时，中文可能因为系统代码页而无法输出，程序会退出。
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    process = subprocess.Popen(command, cwd=cwd, env=env, creationflags=flags)
    try:
        base_url = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + SERVER_START_TIMEOUT
        while True:
            if process.poll() is not None:
                raise ReleaseError(f"The console stopped during startup with exit code {process.returncode}.")
            try:
                status = _get_json(f"{base_url}/api/status")
                break
            except (OSError, ValueError) as exc:
                if time.monotonic() > deadline:
                    raise ReleaseError(f"The console did not answer /api/status: {exc}") from exc
                time.sleep(0.5)
        if status.get("ok") is not True:
            raise ReleaseError(f"/api/status returned an unexpected answer: {status}")
        try:
            subtitles = _get_json(f"{base_url}/api/subtitles")
        except (OSError, ValueError) as exc:
            raise ReleaseError(f"The console did not answer /api/subtitles: {exc}") from exc
        if subtitles.get("ok") is not True or subtitles.get("renderer") != "ready":
            raise ReleaseError(f"/api/subtitles returned an unexpected answer: {subtitles}")
    finally:
        process.terminate()
        process.wait(timeout=30)
    print("The console started, answered /api/status and /api/subtitles, and stopped.")


def run_frozen_server_check(run_dir: Path) -> None:
    # 在副本里运行，程序写出的文件不会进入压缩包。
    with tempfile.TemporaryDirectory(prefix="kanshasai-subtitle-renderer-server-") as temporary:
        copy = Path(temporary) / APP_NAME
        shutil.copytree(run_dir, copy)
        check_server([str(copy / EXECUTABLE_NAME)], copy)


def create_main_archive(run_dir: Path, archive_path: Path) -> None:
    if run_dir.name != APP_NAME:
        raise ReleaseError(f"Expected the frozen output directory to be named {APP_NAME!r}: {run_dir}")
    _create_7zip_archive(archive_path, [run_dir.name], cwd=run_dir.parent)


def validate_main_archive(archive_path: Path, *, require_overlay: bool = False) -> None:
    """先检查压缩包里的路径，再解压，并对解压结果做与构建产物相同的检查。"""
    entries = _list_7zip_entries(archive_path)
    _validate_7zip_entries(entries, archive_path.name)
    outside = sorted(
        entry.name for entry in entries if entry.name != APP_NAME and not entry.name.startswith(f"{APP_NAME}/")
    )
    if outside:
        raise ReleaseError(f"{archive_path.name} must have a single top-level {APP_NAME}/ directory; found: {outside}")
    with tempfile.TemporaryDirectory(prefix="kanshasai-subtitle-renderer-main-7z-") as temporary:
        _extract_7zip(archive_path, Path(temporary))
        validate_dist(Path(temporary) / APP_NAME, require_overlay=require_overlay)


def write_checksum_file(archive: Path, checksum_path: Path) -> str:
    line = f"{sha256_file(archive)}  {archive.name}"
    with open(checksum_path, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(line + "\n")
    return line


def clear_generated_archives(output_dir: Path) -> None:
    if not output_dir.exists():
        return
    for pattern in (f"{APP_NAME}@*.7z", f"{APP_NAME}@*.7z.tmp"):
        for path in output_dir.glob(pattern):
            if path.is_file():
                path.unlink()
    checksum_path = output_dir / CHECKSUMS_NAME
    if checksum_path.is_file():
        checksum_path.unlink()


def package_release(
    version: str,
    tag: str | None = None,
    *,
    run_smoke: bool = True,
    require_overlay: bool = False,
) -> list[Path]:
    if tag is not None:
        validate_release_tag(tag, version)
    validate_embedded_web(PACKAGE_ROOT)
    run_dir = DIST_ROOT / APP_NAME
    validate_dist(run_dir, require_overlay=require_overlay)
    if run_smoke:
        run_frozen_self_check(run_dir)
        run_frozen_server_check(run_dir)

    output_dir = ARCHIVE_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    clear_generated_archives(output_dir)

    archive = output_dir / main_archive_name(version)
    print(f"Creating {archive} ...")
    create_main_archive(run_dir, archive)
    validate_main_archive(archive, require_overlay=require_overlay)

    checksum_path = output_dir / CHECKSUMS_NAME
    line = write_checksum_file(archive, checksum_path)
    print(f"{archive.name}: {archive.stat().st_size} bytes")
    print(line)
    print(f"Checksums: {checksum_path}")
    return [archive, checksum_path]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser("validate-tag", help="check the release tag against pyproject.toml")
    validate.add_argument("--tag", help="tag being released")

    package = commands.add_parser(
        "package",
        help="validate the frozen build output and create the release archive",
    )
    package.add_argument("--tag", help="tag being released")
    package.add_argument(
        "--skip-self-check",
        action="store_true",
        help="do not run the frozen application",
    )
    package.add_argument(
        "--require-overlay",
        action="store_true",
        help="fail unless the main package contains the SteamVR overlay helper",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        version = read_project_version()
        package_version = read_package_version()
        if package_version != version:
            raise ReleaseError(
                f"kanshasai_subtitle_renderer.__version__ {package_version!r} does not match pyproject.toml version {version!r}."
            )
        tag = args.tag
        if tag is not None:
            validate_release_tag(tag, version)
        if args.command == "validate-tag":
            if tag is None:
                print(f"Package version {version} is consistent; no release tag to validate.")
            else:
                print(f"Release tag {tag} matches package version {version}.")
            return 0
        files = package_release(
            version,
            tag=tag,
            run_smoke=not args.skip_self_check,
            require_overlay=args.require_overlay,
        )
        print("Release files are ready: " + ", ".join(str(path) for path in files))
        return 0
    except ReleaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
