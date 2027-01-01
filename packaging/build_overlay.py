#!/usr/bin/env python3
"""在 Windows 上构建可选的 SteamVR 组件，输出到 steamvr-overlay/dist。"""

from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Optional

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
OVERLAY_ROOT = PACKAGE_ROOT / "steamvr-overlay"
BUILD_DIR = OVERLAY_ROOT / "build"
DIST_DIR = OVERLAY_ROOT / "dist"
FAVICON_PATH = PACKAGE_ROOT / "kanshasai_subtitle_renderer" / "static" / "favicon.ico"
ICON_NAME = "icon.png"
ICON_SIZE = 256
# 组件文件夹的全部内容。kanshasai-subtitle-renderer.spec 和 package_release.py 也用这份清单。
OVERLAY_FILES = (
    "kanshasai-subtitle-renderer-steamvr-overlay.exe",
    "openvr_api.dll",
    "kanshasai-subtitles.vrmanifest",
    ICON_NAME,
    "LICENSES.txt",
)
CONFIGURATION = "Release"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class OverlayBuildError(RuntimeError):
    """组件构建失败，或缺少文件。"""


def _is_windows() -> bool:
    return os.name == "nt"


def missing_overlay_files(directory: Path) -> list[str]:
    """返回 ``directory`` 里缺少的或空的组件文件。"""
    paths = [directory / name for name in OVERLAY_FILES]
    return [path.name for path in paths if not path.is_file() or path.stat().st_size == 0]


def unexpected_overlay_entries(directory: Path) -> list[str]:
    """返回 ``directory`` 里不属于组件的文件和文件夹。"""
    return sorted(path.name for path in directory.iterdir() if path.name not in OVERLAY_FILES or not path.is_file())


def extract_png_icon(data: bytes) -> bytes:
    """从 ICO 文件里取出 256×256 的 PNG 图标。

    SteamVR 的图标直接取自网站图标，仓库里就不用再存一张同样的图。
    """
    (count,) = struct.unpack_from("<H", data, 4)
    for index in range(count):
        size, offset = struct.unpack_from("<II", data, 6 + 16 * index + 8)
        frame = data[offset : offset + size]
        if frame.startswith(PNG_SIGNATURE) and struct.unpack_from(">II", frame, 16) == (ICON_SIZE, ICON_SIZE):
            return frame
    raise OverlayBuildError(f"The icon file has no {ICON_SIZE}x{ICON_SIZE} PNG frame.")


def find_cmake() -> str:
    cmake = shutil.which("cmake")
    if cmake is None:
        raise OverlayBuildError(
            "CMake was not found. Install Visual Studio with the 'Desktop development with C++' workload, "
            "which includes CMake, and run this command in 'Developer PowerShell for VS'."
        )
    return cmake


def cmake_commands(cmake: str, source: Path, build: Path, dist: Path) -> list[list[str]]:
    """按顺序返回配置、编译和安装的命令。"""
    return [
        [cmake, "-S", str(source), "-B", str(build), "-A", "x64"],
        [cmake, "--build", str(build), "--config", CONFIGURATION, "--parallel"],
        [cmake, "--install", str(build), "--config", CONFIGURATION, "--prefix", str(dist)],
    ]


def _run(command: Sequence[str]) -> None:
    print("> " + subprocess.list2cmdline(command), flush=True)
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise OverlayBuildError(f"CMake failed with exit code {completed.returncode}; see the output above.")


def build_overlay(
    source: Path = OVERLAY_ROOT,
    build: Path = BUILD_DIR,
    dist: Path = DIST_DIR,
    favicon: Path = FAVICON_PATH,
) -> Path:
    if not _is_windows():
        raise OverlayBuildError(
            "The SteamVR overlay helper can only be built on Windows. "
            "Other systems can build and run its core tests with CMake; see docs/maintenance/steamvr-overlay.md."
        )
    commands = cmake_commands(find_cmake(), source, build, dist)
    # 先清空，免得上一次构建留下的文件混进发布包。
    if dist.exists():
        shutil.rmtree(dist)
    for command in commands:
        _run(command)
    (dist / ICON_NAME).write_bytes(extract_png_icon(favicon.read_bytes()))
    missing = missing_overlay_files(dist)
    if missing:
        raise OverlayBuildError(f"The overlay build is incomplete; missing in {dist}: " + ", ".join(missing))
    unexpected = unexpected_overlay_entries(dist)
    if unexpected:
        raise OverlayBuildError(f"The overlay build installed unexpected files in {dist}: " + ", ".join(unexpected))
    return dist


def main(argv: Optional[Sequence[str]] = None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    try:
        dist = build_overlay()
    except OverlayBuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"SteamVR overlay helper is ready: {dist}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
