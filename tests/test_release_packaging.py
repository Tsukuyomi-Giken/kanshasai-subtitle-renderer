import contextlib
import hashlib
import importlib.util
import io
import json
import pathlib
import re
import runpy
import shutil
import struct
import sys
import tarfile
import tempfile
import types
import unittest
from collections.abc import Mapping, Sequence
from typing import Any
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
PACKAGING_ROOT = ROOT / "packaging"
sys.path.insert(0, str(PACKAGING_ROOT))
import build_overlay  # noqa: E402
import build_renderer  # noqa: E402
import embed_web  # noqa: E402
import package_release as release  # noqa: E402
import plugin_files  # noqa: E402

EMBED_STATIC_FILES = (
    "app.js",
    "ui-helpers.js",
    "style.css",
    "fonts/KaguyaPopSans-title.woff2",
    "fonts/OFL.txt",
)


def write_console_sources(package_root: pathlib.Path) -> pathlib.Path:
    source = package_root / "kanshasai_subtitle_renderer"
    (source / "templates").mkdir(parents=True)
    for name in embed_web.TEMPLATE_NAMES:
        (source / "templates" / name).write_text(f"<html>{name}</html>", encoding="utf-8")
    for name in EMBED_STATIC_FILES:
        path = source / "static" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"/* {name} */", encoding="utf-8")
    for locale in embed_web.CATALOG_LOCALES:
        path = source / "locale" / locale / "LC_MESSAGES" / "messages.mo"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(f"mo-{locale}".encode())
    (source / "static" / "favicon.ico").write_bytes(b"\x00\x00\x01\x00")
    return source


RENDERER_FILES = {"main.js": b"run();\n", "wasm/a.wasm": b"\0asm"}


def make_run_dir(root: pathlib.Path) -> pathlib.Path:
    run_dir = root / release.APP_NAME
    (run_dir / "_internal").mkdir(parents=True)
    (run_dir / release.EXECUTABLE_NAME).write_bytes(b"MZ")
    shutil.copy2(release.README_TXT_SOURCE, run_dir / release.README_TXT_NAME)
    shutil.copy2(release.LICENSE_SOURCE, run_dir / release.LICENSE_TXT_NAME)
    for name, data in {**RENDERER_FILES, **build_renderer.notice_files()}.items():
        path = run_dir / "subtitle-renderer" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (run_dir / "subtitles").mkdir()
    plugin_files.stage_plugin_files(run_dir, release.read_package_version())
    return run_dir


def write_overlay(directory: pathlib.Path) -> pathlib.Path:
    directory.mkdir(parents=True)
    for name in build_overlay.OVERLAY_FILES:
        (directory / name).write_bytes(name.encode())
    return directory


def png_frame(size: int) -> bytes:
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return build_overlay.PNG_SIGNATURE + struct.pack(">I", len(header)) + b"IHDR" + header


def ico_file(frames: Sequence[bytes]) -> bytes:
    offset = 6 + 16 * len(frames)
    entries = b""
    for frame in frames:
        entries += struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(frame), offset)
        offset += len(frame)
    return struct.pack("<HHH", 0, 1, len(frames)) + entries + b"".join(frames)


class VersionAndNames(unittest.TestCase):
    def test_version_files_agree(self) -> None:
        version = release.read_project_version(release.PACKAGE_ROOT)
        self.assertEqual(version, release.read_package_version(release.PACKAGE_ROOT))

    def test_release_artifacts_use_package_tag(self) -> None:
        self.assertEqual(release.release_tag("1.2.3"), "kanshasai-subtitle-renderer@1.2.3")
        self.assertEqual(release.main_archive_name("1.2.3"), "kanshasai-subtitle-renderer@1.2.3-windows-x64.7z")

    def test_sevenzip_uses_maximum_compression_and_is_available(self) -> None:
        self.assertIn("-mx=9", release.SEVENZIP_COMPRESSION_ARGS)
        self.assertIn("-mfb=273", release.SEVENZIP_COMPRESSION_ARGS)
        self.assertIn("-ms=on", release.SEVENZIP_COMPRESSION_ARGS)
        self.assertIn("-mmt=2", release.SEVENZIP_COMPRESSION_ARGS)
        self.assertTrue(pathlib.Path(release.find_7zip()).is_file())

    def test_tag_must_match_version(self) -> None:
        version = release.read_project_version(release.PACKAGE_ROOT)
        release.validate_release_tag(f"kanshasai-subtitle-renderer@{version}", version)
        for tag in (
            f"v{version}",
            f"kanshasai-subtitle-renderer@{version}.1",
            f"kanshasai-subtitle-renderer@{version}-windows-x64",
        ):
            with self.assertRaises(release.ReleaseError):
                release.validate_release_tag(tag, version)


class EmbeddedWebTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="kanshasai-subtitle-renderer-release-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def test_embedded_web_module_must_match_console_sources(self) -> None:
        package_root = self.root / "package"
        source = write_console_sources(package_root)
        extra = source / "static" / "extra"
        extra.mkdir()
        (extra / "data.bin").write_bytes(b"\x00\x01")
        (extra / "notes.json").write_text('{"ok": true}', encoding="utf-8")
        (source / "embedded_web.py").write_text(embed_web.render_module(package_root), encoding="utf-8")
        release.validate_embedded_web(package_root)
        namespace = runpy.run_path(str(source / "embedded_web.py"))
        expected_static = set(EMBED_STATIC_FILES) | {"extra/data.bin", "extra/notes.json"}
        self.assertEqual(set(namespace["STATIC_FILES"]), expected_static)
        self.assertEqual(set(namespace["STATIC_MIMETYPES"]), expected_static)
        self.assertNotIn("favicon.ico", namespace["STATIC_FILES"])
        self.assertEqual(namespace["STATIC_MIMETYPES"]["app.js"], "application/javascript")
        self.assertEqual(namespace["STATIC_MIMETYPES"]["style.css"], "text/css")
        self.assertEqual(namespace["STATIC_MIMETYPES"]["fonts/KaguyaPopSans-title.woff2"], "font/woff2")
        self.assertEqual(namespace["STATIC_MIMETYPES"]["fonts/OFL.txt"], "text/plain")
        self.assertEqual(namespace["STATIC_MIMETYPES"]["extra/data.bin"], "application/octet-stream")
        self.assertEqual(namespace["STATIC_MIMETYPES"]["extra/notes.json"], "application/json")
        (source / "templates" / "index.html").write_text("<html>changed</html>", encoding="utf-8")
        with self.assertRaisesRegex(release.ReleaseError, "out of date"):
            release.validate_embedded_web(package_root)
        (source / "templates" / "index.html").write_text("<html>index.html</html>", encoding="utf-8")
        release.validate_embedded_web(package_root)
        (source / "static" / "extra" / "added.js").write_text("/* added */", encoding="utf-8")
        with self.assertRaisesRegex(release.ReleaseError, "out of date"):
            release.validate_embedded_web(package_root)
        release.validate_embedded_web(release.PACKAGE_ROOT)

    def test_embed_web_check_detects_stale_static_files(self) -> None:
        package_root = self.root / "check-package"
        source = write_console_sources(package_root)
        output = source / "embedded_web.py"
        with (
            mock.patch.object(embed_web, "PACKAGE_ROOT", package_root),
            mock.patch.object(embed_web, "OUTPUT_PATH", output),
            mock.patch.object(sys, "argv", ["embed_web.py"]),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(embed_web.main(), 0)
            self.assertTrue(output.is_file())
            with mock.patch.object(sys, "argv", ["embed_web.py", "--check"]):
                self.assertEqual(embed_web.main(), 0)
                (source / "static" / "added.js").write_text("/* added */", encoding="utf-8")
                self.assertEqual(embed_web.main(), 1)
            with mock.patch.object(sys, "argv", ["embed_web.py"]):
                self.assertEqual(embed_web.main(), 0)
            self.assertEqual(embed_web.main(), 0)


class ArchiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="kanshasai-subtitle-renderer-release-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        specs = mock.patch.object(build_renderer, "RENDERER_SPECS", build_renderer.file_specs(RENDERER_FILES))
        specs.start()
        self.addCleanup(specs.stop)
        self.run_dir = make_run_dir(self.root)

    def test_main_archive_contains_exactly_the_runtime_files(self) -> None:
        archive = self.root / "main.7z"
        release.validate_dist(self.run_dir)
        release.create_main_archive(self.run_dir, archive)
        release.validate_main_archive(archive)
        entries = release._list_7zip_entries(archive)
        self.assertEqual(
            {entry.name for entry in entries if not entry.is_dir},
            {
                "kanshasai-subtitle-renderer/kanshasai-subtitle-renderer.exe",
                "kanshasai-subtitle-renderer/README.txt",
                "kanshasai-subtitle-renderer/LICENSE.txt",
                "kanshasai-subtitle-renderer/plugin.json",
                "kanshasai-subtitle-renderer/panel/panel.js",
                "kanshasai-subtitle-renderer/panel/panel.css",
                "kanshasai-subtitle-renderer/panel/messages.js",
                *(
                    f"kanshasai-subtitle-renderer/subtitle-renderer/{name}"
                    for name in (*RENDERER_FILES, *build_renderer.NOTICE_FILES)
                ),
            },
        )
        self.assertIn("kanshasai-subtitle-renderer/subtitles", {entry.name for entry in entries if entry.is_dir})

    def test_dist_validation_requires_the_program_files(self) -> None:
        shutil.rmtree(self.run_dir / "_internal")
        (self.run_dir / release.EXECUTABLE_NAME).unlink()
        with self.assertRaisesRegex(release.ReleaseError, "missing: kanshasai-subtitle-renderer.exe, _internal"):
            release.validate_dist(self.run_dir)

    def test_dist_validation_rejects_anything_else_at_the_top_level(self) -> None:
        for relative in ("README.md", "docs/README.md", "assets/extra.txt", "kanshasai-subtitle-renderer.config.json"):
            with self.subTest(relative=relative):
                path = self.run_dir / relative
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b"extra")
                top = self.run_dir / pathlib.PurePath(relative).parts[0]
                with self.assertRaisesRegex(release.ReleaseError, f"unexpected files or folders: {top.name}$"):
                    release.validate_dist(self.run_dir)
                if top.is_dir():
                    shutil.rmtree(top)
                else:
                    top.unlink()

    def test_dist_validation_accepts_absent_or_complete_overlay(self) -> None:
        release.validate_dist(self.run_dir)
        with self.assertRaisesRegex(release.ReleaseError, "build_overlay.py"):
            release.validate_dist(self.run_dir, require_overlay=True)
        write_overlay(self.run_dir / "steamvr-overlay")
        release.validate_dist(self.run_dir)
        release.validate_dist(self.run_dir, require_overlay=True)

    def test_dist_validation_requires_an_empty_subtitles_folder(self) -> None:
        folder = self.run_dir / "subtitles"
        (folder / "pack").mkdir()
        with self.assertRaisesRegex(release.ReleaseError, "empty subtitles folder"):
            release.validate_dist(self.run_dir)
        shutil.rmtree(folder)
        with self.assertRaisesRegex(release.ReleaseError, "empty subtitles folder"):
            release.validate_dist(self.run_dir)

    def test_dist_validation_requires_exactly_the_checked_renderer_files(self) -> None:
        folder = self.run_dir / "subtitle-renderer"
        for name in ("main.js", "LICENSES.txt", "extra.js"):
            with self.subTest(name=name):
                path = folder / name
                original = path.read_bytes() if path.exists() else None
                path.write_bytes(b"changed")
                with self.assertRaisesRegex(release.ReleaseError, f"extra files: {name}.*build_renderer.py"):
                    release.validate_dist(self.run_dir)
                path.unlink()
                if original is not None:
                    path.write_bytes(original)
        release.validate_dist(self.run_dir)
        shutil.rmtree(folder)
        with self.assertRaisesRegex(release.ReleaseError, "LICENSES.txt, README.txt, main.js, wasm/a.wasm"):
            release.validate_dist(self.run_dir)

    def test_dist_validation_requires_the_plugin_files_of_this_version(self) -> None:
        version = release.read_package_version()
        manifest = self.run_dir / "plugin.json"
        panel = self.run_dir / "panel"

        def add_extra_file() -> None:
            (panel / "extra").mkdir()
            (panel / "extra" / "notes.txt").write_bytes(b"extra")

        for name, change in (
            ("plugin.json", lambda: manifest.write_bytes(plugin_files.plugin_manifest(f"{version}-RC1"))),
            ("plugin.json", manifest.unlink),
            ("panel/panel.js", lambda: (panel / "panel.js").write_bytes(b"changed")),
            ("panel/messages.js", (panel / "messages.js").unlink),
            ("panel/extra, panel/extra/notes.txt", add_extra_file),
            ("panel/messages.js, panel/panel.css, panel/panel.js", lambda: shutil.rmtree(panel)),
        ):
            with self.subTest(name=name):
                change()
                with self.assertRaisesRegex(release.ReleaseError, f"plugin files.*extra: {name}\\. .*PyInstaller"):
                    release.validate_dist(self.run_dir)
                plugin_files.stage_plugin_files(self.run_dir, version)
                release.validate_dist(self.run_dir)

    def test_main_archive_validator_rejects_subtitles(self) -> None:
        (self.run_dir / "subtitles" / "show.ass").write_text("subtitles", encoding="utf-8")
        archive = self.root / "subtitles.7z"
        release._create_7zip_archive(archive, [release.APP_NAME], cwd=self.root)
        with self.assertRaisesRegex(release.ReleaseError, "empty subtitles folder"):
            release.validate_main_archive(archive)

    def test_dist_validation_rejects_incomplete_overlay(self) -> None:
        overlay = write_overlay(self.run_dir / "steamvr-overlay")
        (overlay / "openvr_api.dll").unlink()
        (overlay / "icon.png").write_bytes(b"")
        for require_overlay in (False, True):
            with (
                self.subTest(require_overlay=require_overlay),
                self.assertRaisesRegex(release.ReleaseError, r"incomplete.*openvr_api\.dll, icon\.png"),
            ):
                release.validate_dist(self.run_dir, require_overlay=require_overlay)

    def test_dist_validation_rejects_extra_overlay_entries(self) -> None:
        for relative in ("kanshasai-subtitle-renderer-steamvr-overlay.pdb", "WebView2Loader.dll", "nested/file.txt"):
            with self.subTest(relative=relative):
                overlay = write_overlay(self.run_dir / "steamvr-overlay")
                self.addCleanup(shutil.rmtree, overlay, ignore_errors=True)
                path = overlay / relative
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b"extra")
                with self.assertRaisesRegex(release.ReleaseError, relative.partition("/")[0]):
                    release.validate_dist(self.run_dir)
                shutil.rmtree(overlay)

    def test_main_archive_keeps_a_complete_overlay(self) -> None:
        write_overlay(self.run_dir / "steamvr-overlay")
        archive = self.root / "overlay.7z"
        release.create_main_archive(self.run_dir, archive)
        release.validate_main_archive(archive, require_overlay=True)
        names = {entry.name for entry in release._list_7zip_entries(archive) if not entry.is_dir}
        self.assertLessEqual(
            {f"kanshasai-subtitle-renderer/steamvr-overlay/{name}" for name in build_overlay.OVERLAY_FILES}, names
        )

    def test_main_archive_validator_rejects_files_outside_the_folder(self) -> None:
        tampered_root = self.root / "extra-top-level"
        shutil.copytree(self.run_dir, tampered_root / release.APP_NAME)
        (tampered_root / "extra.txt").write_text("extra", encoding="utf-8")
        archive = self.root / "extra.7z"
        release._create_7zip_archive(archive, [release.APP_NAME, "extra.txt"], cwd=tampered_root)
        with self.assertRaisesRegex(release.ReleaseError, "single top-level"):
            release.validate_main_archive(archive)

    def test_dist_validation_rejects_loose_web_assets(self) -> None:
        for relative in (
            "_internal/kanshasai_subtitle_renderer/templates/index.html",
            "_internal/kanshasai_subtitle_renderer/static/app.js",
            "_internal/kanshasai_subtitle_renderer/locale/ja/LC_MESSAGES/messages.mo",
        ):
            with self.subTest(relative=relative):
                run_dir = self.root / f"loose-{relative.replace('/', '-')}"
                shutil.copytree(self.run_dir, run_dir)
                path = run_dir / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("loose", encoding="utf-8")
                with self.assertRaisesRegex(release.ReleaseError, "embedded"):
                    release.validate_dist(run_dir)

    def test_dist_validation_requires_exact_release_readme(self) -> None:
        readme = self.run_dir / release.README_TXT_NAME
        readme.write_text("changed release readme\n", encoding="utf-8")
        with self.assertRaisesRegex(release.ReleaseError, "README.txt"):
            release.validate_dist(self.run_dir)
        readme.unlink()
        with self.assertRaisesRegex(release.ReleaseError, "README.txt"):
            release.validate_dist(self.run_dir)

    def test_dist_validation_requires_the_license(self) -> None:
        license_text = self.run_dir / release.LICENSE_TXT_NAME
        license_text.write_text("another license\n", encoding="utf-8")
        with self.assertRaisesRegex(release.ReleaseError, "LICENSE.txt"):
            release.validate_dist(self.run_dir)
        license_text.unlink()
        with self.assertRaisesRegex(release.ReleaseError, "LICENSE.txt"):
            release.validate_dist(self.run_dir)

    def test_checksum_uses_sha256sum_format(self) -> None:
        archive = self.root / "a.7z"
        archive.write_bytes(b"a")
        checksums = self.root / release.CHECKSUMS_NAME
        line = release.write_checksum_file(archive, checksums)
        self.assertEqual(line, f"{hashlib.sha256(b'a').hexdigest()}  a.7z")
        self.assertEqual(checksums.read_bytes(), line.encode() + b"\n")

    def test_clear_generated_archives_only_removes_release_files(self) -> None:
        output = self.root / "release"
        output.mkdir()
        for name in (
            "kanshasai-subtitle-renderer@1.0.0-windows-x64.7z",
            "kanshasai-subtitle-renderer@1.0.0-windows-x64.7z.tmp",
            "SHA256SUMS.txt",
            "keep.txt",
        ):
            (output / name).write_text("x", encoding="utf-8")
        release.clear_generated_archives(output)
        self.assertEqual(sorted(path.name for path in output.iterdir()), ["keep.txt"])


@unittest.skipUnless(importlib.util.find_spec("flask"), "Flask is not installed")
class PluginFilesTests(unittest.TestCase):
    """其他程序靠 plugin.json 和 panel/ 把本工具当作插件加载。"""

    def test_manifest_names_the_program_the_element_and_its_files(self) -> None:
        manifest = json.loads(plugin_files.plugin_manifest("1.2.3"))
        self.assertEqual(
            manifest,
            {
                "api": 1,
                "id": "kanshasai-subtitle-renderer",
                "name": "Kanshasai Subtitle Renderer",
                "version": "1.2.3",
                "process": {
                    "command": [
                        "kanshasai-subtitle-renderer.exe",
                        "--parent-pid",
                        "{host_pid}",
                        "--status-file",
                        "{status_file}",
                        "--no-browser",
                    ]
                },
                "panel": {
                    "title": {
                        "zh-CN": "字幕",
                        "zh-TW": "字幕",
                        "ja": "字幕",
                        "en": "Subtitles",
                        "ko": "자막",
                        "vi": "Phụ đề",
                    },
                    "element": "kanshasai-subtitle-renderer-panel",
                    "module": "panel/panel.js",
                    "style": "panel/panel.css",
                },
            },
        )
        # 程序靠这个回答让对方认出自己，元素的名字也写在组件里。
        webapp = (ROOT / "kanshasai_subtitle_renderer" / "webapp.py").read_text(encoding="utf-8")
        self.assertIn(f'HEALTH_BODY = b"{manifest["id"]}\\n"', webapp)
        for option in manifest["process"]["command"][1::2]:
            self.assertIn(f'"{option}"', webapp)
        panel = plugin_files.PANEL_SOURCE / "panel.js"
        self.assertIn(f'const TAG = "{manifest["panel"]["element"]}";', panel.read_text(encoding="utf-8"))

    def test_the_package_gets_the_same_element_files_the_console_serves(self) -> None:
        files = plugin_files.plugin_files("1.2.3")
        self.assertEqual(set(files), {"plugin.json", "panel/panel.js", "panel/panel.css", "panel/messages.js"})
        namespace = runpy.run_path(str(ROOT / "kanshasai_subtitle_renderer" / "embedded_web.py"))
        for name in ("panel/panel.js", "panel/panel.css", "panel/messages.js"):
            with self.subTest(name=name):
                self.assertEqual(files[name].decode("utf-8"), namespace["STATIC_FILES"][name])
        # 样式表的每条规则都以元素的标签名开头，放进别的页面时不影响那个页面。
        rules = re.sub(r"/\*.*?\*/", "", files["panel/panel.css"].decode("utf-8"), flags=re.S)
        selectors = [selector.strip() for rule in re.findall(r"([^{}]+)\{", rules) for selector in rule.split(",")]
        self.assertTrue(selectors)
        for selector in selectors:
            self.assertRegex(selector, r"^kanshasai-subtitle-renderer-panel(\s|$)")
        # 页面的安全策略不允许内联样式和拼出来的标记。
        self.assertNotRegex(files["panel/panel.js"].decode("utf-8"), r"innerHTML|\.style\b|setAttribute\(\"style\"")


class ServerCheckTests(unittest.TestCase):
    """用源码启动真实的控制台，代替只能在 Windows 上运行的 exe。"""

    def setUp(self) -> None:
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="kanshasai-subtitle-renderer-server-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        shutil.copytree(ROOT / "kanshasai_subtitle_renderer", self.root / "kanshasai_subtitle_renderer")

    def check(self, *arguments: str) -> None:
        with mock.patch("builtins.print"):
            release.check_server([sys.executable, *arguments], self.root)

    def test_server_check_needs_a_running_console_with_its_renderer(self) -> None:
        with self.assertRaisesRegex(release.ReleaseError, "/api/subtitles.*'renderer': 'missing'"):
            self.check("-m", "kanshasai_subtitle_renderer")
        with self.assertRaisesRegex(release.ReleaseError, "stopped during startup with exit code 3"):
            self.check("-c", "raise SystemExit(3)")

    def test_server_check_accepts_a_complete_console(self) -> None:
        specs = self.root / "kanshasai_subtitle_renderer" / "specs.py"
        with open(specs, "a", encoding="utf-8") as stream:
            stream.write(f"RENDERER_SPECS = {build_renderer.file_specs(RENDERER_FILES)!r}\n")
        for name, data in RENDERER_FILES.items():
            path = self.root / "subtitle-renderer" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.check("-m", "kanshasai_subtitle_renderer")


def npm_package(files: Mapping[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(f"package/{name}")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class SubtitleRendererTests(unittest.TestCase):
    """用虚构的包生成一个很小的渲染器，不联网下载。"""

    def setUp(self) -> None:
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="kanshasai-subtitle-renderer-jassub-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.output = self.root / "subtitle-renderer"
        self.use_package({"dist/main.js": b"import 'other';\nrun();\n", "dist/a.wasm": b"\0asm", "extra.js": b"unused"})
        self.patch(build_renderer, "EDITS", {"main.js": (("import 'other';\n", ""),)})
        self.patch(build_renderer, "RENDERER_SPECS", build_renderer.file_specs(RENDERER_FILES))

    def patch(self, target: object, name: str, value: object) -> None:
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def use_package(self, files: Mapping[str, bytes]) -> None:
        self.package = npm_package(files)
        source = build_renderer.SourcePackage("example", "1.0.0", hashlib.sha256(self.package).hexdigest())
        self.patch(build_renderer, "PACKAGES", (source,))
        self.patch(
            build_renderer, "SOURCES", {"main.js": (source, "dist/main.js"), "wasm/a.wasm": (source, "dist/a.wasm")}
        )

    def build(self) -> pathlib.Path:
        return build_renderer.build_renderer(self.output, lambda url: self.package)

    def test_build_replaces_the_folder_with_the_checked_files_and_notices(self) -> None:
        self.output.mkdir()
        (self.output / "old.js").write_bytes(b"old")
        self.assertEqual(self.build(), self.output)
        files = {
            path.relative_to(self.output).as_posix(): path.read_bytes()
            for path in self.output.rglob("*")
            if path.is_file()
        }
        self.assertEqual(files, {**RENDERER_FILES, **build_renderer.notice_files()})
        self.assertEqual(build_renderer.wrong_renderer_files(self.output), [])

    def test_build_stops_when_a_download_or_a_file_is_not_the_checked_one(self) -> None:
        good = self.package
        self.package = good + b"changed"
        with self.assertRaisesRegex(build_renderer.RendererBuildError, "has SHA-256"):
            self.build()
        for files, message in (
            ({"dist/main.js": b"import 'other';\nrun();\n"}, "has no file dist/a.wasm"),
            ({"dist/main.js": b"run();\n", "dist/a.wasm": b"\0asm"}, "exactly once"),
            ({"dist/main.js": b"import 'other';\nstop();\n", "dist/a.wasm": b"\0asm"}, "RENDERER_SPECS"),
        ):
            with self.subTest(message=message):
                self.use_package(files)
                with self.assertRaisesRegex(build_renderer.RendererBuildError, message):
                    self.build()
        self.assertFalse(self.output.exists())

    def test_download_errors_are_reported(self) -> None:
        with (
            mock.patch.object(build_renderer.urllib.request, "urlopen", side_effect=OSError("offline")),
            self.assertRaisesRegex(build_renderer.RendererBuildError, "offline"),
        ):
            build_renderer.download("https://registry.npmjs.org/example")


class SubtitleRendererPinTests(unittest.TestCase):
    def test_the_checked_files_are_the_built_ones(self) -> None:
        names = [name for name, _size, _digest in build_renderer.RENDERER_SPECS]
        self.assertEqual(names, sorted(build_renderer.SOURCES))
        self.assertLessEqual(set(build_renderer.EDITS), set(names))

    def test_licenses_name_every_shipped_package_and_no_gpl_only_part(self) -> None:
        text = build_renderer.notice_files()["LICENSES.txt"].decode("utf-8").lower()
        for package in build_renderer.PACKAGES:
            self.assertIn(f"{package.name} {package.version}", text)
        for token in (
            "gnu lesser general public license",
            "sil open font license",
            "based in part of the work of the freetype team.",
            "copyright © 2005-2020 rich felker",
            "copyright 2000 computing research labs",
        ):
            self.assertIn(token, text)
        removed = [old for edits in build_renderer.EDITS.values() for old, new in edits if not new]
        self.assertTrue(any("rvfc-polyfill" in line for line in removed))


class OverlayBuildTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="kanshasai-subtitle-renderer-overlay-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.source = self.root / "steamvr-overlay"
        self.source.mkdir()
        self.dist = self.source / "dist"
        self.favicon = self.root / "favicon.ico"
        self.favicon.write_bytes(ico_file([png_frame(64), png_frame(256)]))

    def build(self, *, install: Sequence[str], returncode: int = 0) -> mock.Mock:
        def run(command: Sequence[str], **_kwargs: Any) -> types.SimpleNamespace:
            if "--install" in command and returncode == 0:
                self.dist.mkdir(exist_ok=True)
                for name in install:
                    (self.dist / name).write_bytes(b"built")
            return types.SimpleNamespace(returncode=returncode)

        with (
            mock.patch.object(build_overlay, "_is_windows", return_value=True),
            mock.patch.object(build_overlay.shutil, "which", return_value="cmake"),
            mock.patch.object(build_overlay.subprocess, "run", side_effect=run) as runner,
            mock.patch("builtins.print"),
        ):
            build_overlay.build_overlay(self.source, self.source / "build", self.dist, self.favicon)
        return runner

    def test_repository_favicon_contains_the_overlay_icon(self) -> None:
        icon = build_overlay.extract_png_icon(build_overlay.FAVICON_PATH.read_bytes())
        self.assertTrue(icon.startswith(build_overlay.PNG_SIGNATURE))
        self.assertEqual(struct.unpack_from(">II", icon, 16), (256, 256))
        self.assertTrue(icon.endswith(b"IEND\xaeB`\x82"))

    def test_icon_extraction_selects_the_256_pixel_png_frame(self) -> None:
        bitmap = struct.pack("<III", 40, 256, 512) + b"\x00" * 40
        frames = [bitmap, png_frame(64), png_frame(256)]
        self.assertEqual(build_overlay.extract_png_icon(ico_file(frames)), png_frame(256))
        with self.assertRaisesRegex(build_overlay.OverlayBuildError, "no 256x256 PNG frame"):
            build_overlay.extract_png_icon(ico_file([bitmap, png_frame(64)]))

    def test_build_configures_builds_and_installs_a_clean_folder(self) -> None:
        self.dist.mkdir()
        (self.dist / "stale.dll").write_bytes(b"stale")
        installed = [name for name in build_overlay.OVERLAY_FILES if name != "icon.png"]
        runner = self.build(install=installed)
        steps = [call.args[0] for call in runner.call_args_list]
        self.assertEqual(steps, build_overlay.cmake_commands("cmake", self.source, self.source / "build", self.dist))
        self.assertEqual([step[1] for step in steps], ["-S", "--build", "--install"])
        self.assertEqual({path.name for path in self.dist.iterdir()}, set(build_overlay.OVERLAY_FILES))
        self.assertEqual((self.dist / "icon.png").read_bytes(), png_frame(256))

    def test_build_reports_cmake_failures_and_wrong_output(self) -> None:
        with self.assertRaisesRegex(build_overlay.OverlayBuildError, "exit code 1"):
            self.build(install=[], returncode=1)
        with self.assertRaisesRegex(build_overlay.OverlayBuildError, "missing.*openvr_api.dll"):
            self.build(install=["kanshasai-subtitle-renderer-steamvr-overlay.exe"])
        with self.assertRaisesRegex(build_overlay.OverlayBuildError, "unexpected.*extra.lib"):
            self.build(install=[*build_overlay.OVERLAY_FILES, "extra.lib"])

    def test_build_explains_missing_cmake_and_other_systems(self) -> None:
        with (
            mock.patch.object(build_overlay, "_is_windows", return_value=True),
            mock.patch.object(build_overlay.shutil, "which", return_value=None),
            self.assertRaisesRegex(build_overlay.OverlayBuildError, "CMake was not found"),
        ):
            build_overlay.build_overlay(self.source, self.source / "build", self.dist, self.favicon)
        with (
            mock.patch.object(build_overlay, "_is_windows", return_value=False),
            self.assertRaisesRegex(build_overlay.OverlayBuildError, "Windows.*docs/maintenance/steamvr-overlay.md"),
        ):
            build_overlay.build_overlay(self.source, self.source / "build", self.dist, self.favicon)


class SpecOverlayTests(unittest.TestCase):
    """用替身代替 PyInstaller 的类，运行 spec 文件。"""

    def setUp(self) -> None:
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="kanshasai-subtitle-renderer-spec-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.package = self.root / "package"
        (self.package / "packaging").mkdir(parents=True)
        for name in ("kanshasai-subtitle-renderer.spec", "README.txt"):
            shutil.copy2(PACKAGING_ROOT / name, self.package / "packaging" / name)
        shutil.copy2(release.LICENSE_SOURCE, self.package / "LICENSE")
        (self.package / "kanshasai_subtitle_renderer" / "static").mkdir(parents=True)
        (self.package / "kanshasai_subtitle_renderer" / "static" / "favicon.ico").write_bytes(b"icon")
        (self.package / "kanshasai_subtitle_renderer" / "__init__.py").write_text('__version__ = "7.8.9-RC1"\n')
        (self.package / "subtitle-renderer").mkdir()
        (self.package / "subtitle-renderer" / "main.js").write_bytes(b"run();")
        self.overlay_dist = self.package / "steamvr-overlay" / "dist"
        self.run_dir = self.root / "dist" / release.APP_NAME

    def run_spec(self) -> None:
        def collect(*_args: Any, **_kwargs: Any) -> None:
            self.run_dir.mkdir(parents=True, exist_ok=True)
            (self.run_dir / release.EXECUTABLE_NAME).write_bytes(b"MZ")

        names: dict[str, Any] = {
            "SPECPATH": str(self.package / "packaging"),
            "DISTPATH": str(self.root / "dist"),
            "Analysis": mock.Mock(),
            "PYZ": mock.Mock(),
            "EXE": mock.Mock(),
            "COLLECT": collect,
        }
        spec = self.package / "packaging" / "kanshasai-subtitle-renderer.spec"
        with mock.patch.object(sys, "path", list(sys.path)):
            exec(compile(spec.read_text(encoding="utf-8"), str(spec), "exec"), names)

    def test_spec_builds_without_the_overlay(self) -> None:
        (self.run_dir / "steamvr-overlay").mkdir(parents=True)
        (self.run_dir / "steamvr-overlay" / "stale.dll").write_bytes(b"stale")
        self.run_spec()
        self.assertFalse((self.run_dir / "steamvr-overlay").exists())

    def test_spec_copies_a_complete_overlay(self) -> None:
        write_overlay(self.overlay_dist)
        self.run_spec()
        release.validate_overlay(self.run_dir, required=True)
        for name in build_overlay.OVERLAY_FILES:
            self.assertEqual((self.run_dir / "steamvr-overlay" / name).read_bytes(), name.encode())
        self.assertEqual(
            {path.name for path in self.run_dir.iterdir()},
            {
                release.EXECUTABLE_NAME,
                release.README_TXT_NAME,
                release.LICENSE_TXT_NAME,
                "steamvr-overlay",
                "subtitle-renderer",
                "subtitles",
                "plugin.json",
                "panel",
            },
        )
        self.assertTrue((self.run_dir / "subtitle-renderer" / "main.js").is_file())
        self.assertEqual(list((self.run_dir / "subtitles").iterdir()), [])

    def test_spec_adds_the_plugin_files_with_the_version_being_built(self) -> None:
        (self.run_dir / "panel").mkdir(parents=True)
        (self.run_dir / "panel" / "stale.js").write_bytes(b"stale")
        self.run_spec()
        self.assertEqual(plugin_files.wrong_plugin_files(self.run_dir, "7.8.9-RC1"), [])
        self.assertEqual(json.loads((self.run_dir / "plugin.json").read_text(encoding="utf-8"))["version"], "7.8.9-RC1")

    def test_spec_stops_when_the_overlay_is_incomplete(self) -> None:
        write_overlay(self.overlay_dist)
        (self.overlay_dist / "LICENSES.txt").unlink()
        (self.overlay_dist / "openvr_api.dll").unlink()
        with self.assertRaisesRegex(SystemExit, r"incomplete.*openvr_api\.dll, LICENSES\.txt"):
            self.run_spec()
        self.assertFalse(self.run_dir.exists())


@unittest.skipUnless(importlib.util.find_spec("flask"), "Flask is not installed")
class SelfCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="kanshasai-subtitle-renderer-self-check-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def self_check(self) -> list[dict[str, Any]]:
        entrypoint = runpy.run_path(str(PACKAGING_ROOT / "entrypoint.py"))
        output = io.StringIO()
        with (
            mock.patch.object(sys, "path", [str(release.PACKAGE_ROOT), *sys.path]),
            mock.patch.object(sys, "executable", str(self.root / release.EXECUTABLE_NAME)),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            entrypoint["_self_check"]()
        summary, _end = json.JSONDecoder().raw_decode(output.getvalue())
        return summary["checks"]

    def overlay_check(self) -> dict[str, Any]:
        return next(check for check in self.self_check() if "SteamVR overlay" in check["name"])

    def test_self_check_renders_the_pages(self) -> None:
        rendered = [check["ok"] for check in self.self_check() if check["name"].startswith("Flask renders")]
        self.assertEqual(rendered, [True, True, True])

    def test_self_check_reports_the_overlay_folder(self) -> None:
        check = self.overlay_check()
        self.assertTrue(check["ok"])
        self.assertEqual(check["detail"], {"present": False, "missing": []})

        overlay = write_overlay(self.root / "steamvr-overlay")
        check = self.overlay_check()
        self.assertTrue(check["ok"])
        self.assertEqual(check["detail"], {"present": True, "missing": []})

        for name in build_overlay.OVERLAY_FILES:
            with self.subTest(name=name):
                (overlay / name).unlink()
                check = self.overlay_check()
                self.assertFalse(check["ok"])
                self.assertEqual(check["detail"], {"present": True, "missing": [name]})
                (overlay / name).write_bytes(b"restored")


class RepositoryContractTests(unittest.TestCase):
    def test_spec_embeds_web_assets_and_runtime_dependencies(self) -> None:
        text = (PACKAGING_ROOT / "kanshasai-subtitle-renderer.spec").read_text(encoding="utf-8")
        for token in (
            "embedded_web.py",
            "datas=[]",
            "must be embedded in the exe",
            "Crypto.Cipher.AES",
            'Crypto.Cipher._mode_gcm"',
            "lz4.block",
            'contents_directory="_internal"',
            "ICON_PATH",
            "favicon.ico",
            "icon=str(ICON_PATH)",
            "missing application icon",
            "RELEASE_README",
            "README.txt",
            "missing release README",
            "missing subtitle renderer",
            "shutil.copytree(RENDERER_DIR, RUN_DIR / RENDERER_DIR.name)",
            "stage_plugin_files(RUN_DIR, read_package_version(PACKAGE_ROOT))",
            '(RUN_DIR / "subtitles").mkdir()',
            "shutil.copy2(RELEASE_README, RUN_DIR / RELEASE_README.name)",
            'shutil.copy2(LICENSE_FILE, RUN_DIR / "LICENSE.txt")',
            "optimize=2",
            "Crypto/PublicKey",
            "Crypto/Math",
            "Crypto/Protocol",
            '"_raw_aes.pyd"',
            '"_raw_ctr.pyd"',
            '"_raw_ecb.pyd"',
            '"_ghash_portable.pyd"',
            '"_ssl.pyd"',
            '"libssl-3-x64.dll"',
        ):
            self.assertIn(token, text)
        self.assertNotIn("kanshasai_subtitle_renderer/templates", text)
        self.assertNotIn("kanshasai_subtitle_renderer/static", text)

    def test_entrypoint_self_check_uses_flask_test_client(self) -> None:
        text = (PACKAGING_ROOT / "entrypoint.py").read_text(encoding="utf-8")
        self.assertIn('"--self-check"', text)
        self.assertIn("test_client()", text)
        self.assertIn("create_app()", text)
        self.assertIn("embedded_web.STATIC_FILES", text)
        self.assertIn("favicon.ico", text)
        self.assertIn("FAVICON_ICO", text)
        self.assertIn("README.txt", text)
        self.assertIn("embedded gettext catalogs load", text)
        self.assertIn("i18n.messages_for", text)
        self.assertIn("templates, static files and catalogs are embedded", text)
        self.assertNotIn("get_source", text)
        self.assertNotIn("app.run(", text)
        self.assertNotIn("webbrowser", text)

    def test_release_workflow_contract(self) -> None:
        path = ROOT / ".github" / "workflows" / "release.yml"
        self.assertTrue(path.is_file(), f"missing {path}")
        text = path.read_text(encoding="utf-8")
        for token in (
            "name: Release Kanshasai Subtitle Renderer",
            "workflow_dispatch:",
            "runs-on: ubuntu-latest",
            "runs-on: windows-latest",
            "ref: main",
            "python scripts/release_changesets.py current",
            'git ls-remote --tags origin "refs/tags/$TAG"',
            'git tag "$TAG"',
            'git push origin "refs/tags/$TAG"',
            "needs: prepare",
            "ref: ${{ needs.prepare.outputs.tag }}",
            "RELEASE_TAG: ${{ needs.prepare.outputs.tag }}",
            "lfs: false",
            "uv sync --locked",
            "uv run python packaging/build_renderer.py",
            "uv run pyinstaller",
            "uv run python packaging/package_release.py",
            "uv run python packaging/build_overlay.py",
            'package --require-overlay --tag "$RELEASE_TAG"',
            "contents: write",
            "actions/checkout@v7",
            "actions/setup-python@v7",
            "astral-sh/setup-uv@v10.4.2",
            "actions/upload-artifact@v7",
            "Ensure 7-Zip is available",
            "compression-level: 0",
            "$RELEASE_TAG-windows-x64.7z",
            "python-version: '3.12'",
            "version: '0.13.9'",
            "gh release view",
            "gh release create",
            "gh release upload",
            'python scripts/release_changesets.py notes --version "$VERSION"',
            "--notes-file",
            "--generate-notes",
            "--prerelease",
            "--prerelease=false",
        ):
            self.assertIn(token, text)
        self.assertNotIn("push:", text)
        self.assertNotIn("workflow_call:", text)
        # main 受保护，工作流只推送 tag。
        self.assertNotIn("git commit", text)
        self.assertNotIn("HEAD:refs/heads/main", text)
        self.assertGreaterEqual(text.count("contents: write"), 2)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("--force", text)

    def test_release_workflow_builds_the_overlay_before_packaging(self) -> None:
        text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        steps = ("packaging/build_overlay.py", "uv run pyinstaller", "--require-overlay")
        positions = [text.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))

    def test_overlay_workflow_contract(self) -> None:
        text = (ROOT / ".github" / "workflows" / "kanshasai-subtitle-renderer-overlay.yml").read_text(encoding="utf-8")
        for path in (
            "steamvr-overlay/**",
            "packaging/build_overlay.py",
            ".github/workflows/kanshasai-subtitle-renderer-overlay.yml",
        ):
            self.assertEqual(text.count(f"      - '{path}'\n"), 2, path)
        for token in (
            "runs-on: windows-latest",
            "runs-on: ubuntu-latest",
            "python packaging/build_overlay.py",
            "path: steamvr-overlay/dist/*",
            "if-no-files-found: error",
            "contents: read",
            "lfs: false",
        ):
            self.assertIn(token, text)
        self.assertEqual(text.count("timeout-minutes:"), text.count("runs-on:"))
        self.assertEqual(text.count("ctest --test-dir steamvr-overlay/build"), 2)
        self.assertNotIn("contents: write", text)
        self.assertNotIn("secrets.", text)
        # 缓存的文件夹和键值要对应 CMake 下载的文件。
        dependencies = "steamvr-overlay/third_party/dependencies.cmake"
        self.assertIn(f"hashFiles('{dependencies}')", text)
        self.assertIn("${CMAKE_CURRENT_BINARY_DIR}/third_party/", (ROOT / dependencies).read_text(encoding="utf-8"))

    def test_the_overlay_can_be_required_from_the_command_line(self) -> None:
        for flags, overlay in (([], False), (["--require-overlay"], True)):
            with (
                self.subTest(flags=flags),
                mock.patch.object(release, "package_release", return_value=[]) as package,
                mock.patch("builtins.print"),
            ):
                self.assertEqual(release.main(["package", *flags]), 0)
                self.assertEqual(package.call_args.kwargs["require_overlay"], overlay)

    def test_ci_runs_every_check(self) -> None:
        text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        for token in (
            "Ensure 7-Zip is available",
            "uv sync --locked",
            "packaging/translations.py --check",
            "packaging/embed_web.py --check",
            "packaging/build_renderer.py",
            "ruff format --check .",
            "ruff check .",
            "ty check",
            "node --test tests/frontend.test.js tests/subtitles.test.js",
        ):
            self.assertIn(token, text)
        self.assertEqual(text.count("unittest discover -s tests"), text.count("runs-on:"))

    def test_workflows_use_current_action_versions(self) -> None:
        expected = {
            "actions/cache": "v6",
            "actions/checkout": "v7",
            "actions/setup-python": "v7",
            "actions/upload-artifact": "v7",
            "lycheeverse/lychee-action": "v2",
            "astral-sh/setup-uv": "v10.4.2",
        }
        seen = set()
        for workflow in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            for line in workflow.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped.startswith("- uses: "):
                    reference = stripped.removeprefix("- uses: ").strip()
                elif stripped.startswith("uses: "):
                    reference = stripped.removeprefix("uses: ").strip()
                else:
                    continue
                action, _, version = reference.partition("@")
                with self.subTest(workflow=workflow.name, action=action):
                    self.assertIn(action, expected)
                    self.assertEqual(version, expected[action])
                seen.add(action)
        self.assertEqual(seen, set(expected))


if __name__ == "__main__":
    unittest.main()
