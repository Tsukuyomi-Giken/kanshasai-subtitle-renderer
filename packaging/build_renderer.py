#!/usr/bin/env python3
"""用固定版本的 npm 包生成字幕渲染器，输出到 subtitle-renderer/。

直接下载 npm 包并核对 SHA-256，不运行 npm：不需要安装 Node.js，也不会执行包里的安装脚本。
"""

from __future__ import annotations

import argparse
import hashlib
import io
import shutil
import sys
import tarfile
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer.paths import RENDERER_DIR_NAME  # noqa: E402
from kanshasai_subtitle_renderer.specs import RENDERER_SPECS  # noqa: E402

NOTICE_DIR = PACKAGE_ROOT / "packaging" / RENDERER_DIR_NAME
OUTPUT_DIR = PACKAGE_ROOT / RENDERER_DIR_NAME
NOTICE_FILES = ("README.txt", "LICENSES.txt")
DOWNLOAD_TIMEOUT = 60
MAX_DOWNLOAD_BYTES = 16 * 1024 * 1024

Fetch = Callable[[str], bytes]


class RendererBuildError(RuntimeError):
    """用固定版本的来源生成不了渲染器。"""


@dataclass(frozen=True)
class SourcePackage:
    name: str
    version: str
    sha256: str

    @property
    def url(self) -> str:
        return f"https://registry.npmjs.org/{self.name}/-/{self.name}-{self.version}.tgz"


JASSUB = SourcePackage("jassub", "2.5.42", "51a64e258b1d1e126dae554f848255003b2f9607d0978f7ed5b95749270473c0")
ABSLINK = SourcePackage("abslink", "1.3.1", "736161c5c16bd5a074882cf6dfdc099510f4e7d1894b6c4804a69d16c1008572")
PACKAGES = (JASSUB, ABSLINK)

# 输出的文件名，以及它在哪个包的哪个位置。只列出绘制字幕要用的文件。
SOURCES: Mapping[str, tuple[SourcePackage, str]] = {
    "jassub.js": (JASSUB, "dist/jassub.js"),
    "default.woff2": (JASSUB, "dist/default.woff2"),
    "wasm/jassub-worker.js": (JASSUB, "dist/wasm/jassub-worker.js"),
    "wasm/jassub-worker.wasm": (JASSUB, "dist/wasm/jassub-worker.wasm"),
    "worker/color-conversions.js": (JASSUB, "dist/worker/color-conversions.js"),
    "worker/util.js": (JASSUB, "dist/worker/util.js"),
    "worker/worker.js": (JASSUB, "dist/worker/worker.js"),
    "worker/renderers/2d-renderer.js": (JASSUB, "dist/worker/renderers/2d-renderer.js"),
    "worker/renderers/canvas-base.js": (JASSUB, "dist/worker/renderers/canvas-base.js"),
    "worker/renderers/webgl-base.js": (JASSUB, "dist/worker/renderers/webgl-base.js"),
    "worker/renderers/webgl1-renderer.js": (JASSUB, "dist/worker/renderers/webgl1-renderer.js"),
    "worker/renderers/webgl2-renderer.js": (JASSUB, "dist/worker/renderers/webgl2-renderer.js"),
    "abslink/adapters/w3c.js": (ABSLINK, "adapters/w3c.js"),
    "abslink/src/abslink.js": (ABSLINK, "src/abslink.js"),
    "abslink/src/types.js": (ABSLINK, "src/types.js"),
}

# 浏览器只认相对路径的模块，所以改写导入路径。另外去掉三个用不到的导入，更新版本时不能加回来：
# rvfc-polyfill 使用 GPL-3.0，而且只对 <video> 有用；debug.js 只用来测量性能；
# lfa-ponyfill 会从 Google 下载字体，而工具不应该联网。
EDITS: Mapping[str, tuple[tuple[str, str], ...]] = {
    "jassub.js": (
        ("import 'rvfc-polyfill';\n", ""),
        ("from 'abslink';", "from './abslink/src/abslink.js';"),
        ("from 'abslink/w3c';", "from './abslink/adapters/w3c.js';"),
        ('import { Debug } from "./debug.js";\n', ""),
    ),
    "worker/worker.js": (
        ("from 'abslink';", "from '../abslink/src/abslink.js';"),
        ("from 'abslink/w3c';", "from '../abslink/adapters/w3c.js';"),
        ("import { queryRemoteFonts } from 'lfa-ponyfill';\n", ""),
    ),
    "worker/renderers/canvas-base.js": (("from '../color-conversions';", "from '../color-conversions.js';"),),
}


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
    try:
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT) as response:
            data = response.read(MAX_DOWNLOAD_BYTES + 1)
    except OSError as exc:
        raise RendererBuildError(f"Could not download {url}: {exc}") from exc
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise RendererBuildError(f"{url} is larger than expected.")
    return data


def read_package(package: SourcePackage, data: bytes, members: Sequence[str]) -> dict[str, bytes]:
    """核对包的 SHA-256，再取出需要的文件。"""
    actual = hashlib.sha256(data).hexdigest()
    if actual != package.sha256:
        raise RendererBuildError(f"{package.url} has SHA-256 {actual}, expected {package.sha256}.")
    result = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in members:
            try:
                stream = archive.extractfile(f"package/{member}")
            except KeyError:
                stream = None
            if stream is None:
                raise RendererBuildError(f"{package.name} {package.version} has no file {member}.")
            result[member] = stream.read()
    return result


def apply_edits(name: str, data: bytes) -> bytes:
    # 要改的文字必须正好出现一次。更新版本后对不上时停下，不生成改了一半的文件。
    for old, new in EDITS.get(name, ()):
        if data.count(old.encode()) != 1:
            raise RendererBuildError(f"{name} must contain {old.strip()!r} exactly once.")
        data = data.replace(old.encode(), new.encode())
    return data


def render_files(fetch: Fetch = download) -> dict[str, bytes]:
    """按文件名返回渲染器的文件。"""
    contents = {}
    for package in PACKAGES:
        members = [member for source, member in SOURCES.values() if source == package]
        contents[package] = read_package(package, fetch(package.url), members)
    return {name: apply_edits(name, contents[package][member]) for name, (package, member) in SOURCES.items()}


def file_specs(files: Mapping[str, bytes]) -> tuple[tuple[str, int, str], ...]:
    """返回每个文件的名称、大小和 SHA-256，按名称排序。"""
    return tuple((name, len(files[name]), hashlib.sha256(files[name]).hexdigest()) for name in sorted(files))


def notice_files() -> dict[str, bytes]:
    return {name: (NOTICE_DIR / name).read_bytes() for name in NOTICE_FILES}


def wrong_renderer_files(directory: Path) -> list[str]:
    """返回 ``directory`` 里缺少的、多出来的，或与核对过的内容不同的文件。"""
    expected = {name: digest for name, _size, digest in (*RENDERER_SPECS, *file_specs(notice_files()))}
    actual = {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.rglob("*")
        if path.is_file()
    }
    return sorted(name for name in expected.keys() | actual.keys() if expected.get(name) != actual.get(name))


def build_renderer(output: Path = OUTPUT_DIR, fetch: Fetch = download) -> Path:
    files = render_files(fetch)
    if file_specs(files) != RENDERER_SPECS:
        raise RendererBuildError(
            "The renderer files do not match RENDERER_SPECS in kanshasai_subtitle_renderer/specs.py. "
            "After changing a pinned version, run: python packaging/build_renderer.py --print-files"
        )
    if output.exists():
        shutil.rmtree(output)
    for name, data in {**files, **notice_files()}.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return output


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print-files", action="store_true", help="print the RENDERER_SPECS table and write nothing")
    args = parser.parse_args(argv)
    try:
        if args.print_files:
            for name, size, digest in file_specs(render_files()):
                print(f'    ("{name}", {size}, "{digest}"),')
            return 0
        output = build_renderer()
    except RendererBuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Subtitle renderer is ready: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
