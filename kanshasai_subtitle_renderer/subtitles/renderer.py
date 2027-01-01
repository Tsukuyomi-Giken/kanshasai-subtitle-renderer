"""字幕渲染器：``subtitle-renderer/`` 里的 JASSUB 文件，使用前先核对。

选用 JASSUB，是因为它用 libass 绘制，能显示 ASS 的定位、特效和卡拉 OK；浏览器自带的字幕功能做不到。
"""

from __future__ import annotations

import hashlib
import threading
from pathlib import Path, PurePosixPath
from typing import Optional

from ..specs import RENDERER_SPECS
from .formats import SubtitleError

READY = "ready"
MISSING = "missing"
DAMAGED = "damaged"
RENDERER_TYPES = {".js": "text/javascript; charset=utf-8", ".wasm": "application/wasm", ".woff2": "font/woff2"}


class RendererFiles:
    """这些文件是会在页面里运行的脚本，所以内容必须与 ``RENDERER_SPECS`` 一致。核对后只用内存里的内容。"""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._lock = threading.Lock()
        self._files: Optional[dict[str, bytes]] = None

    def state(self) -> str:
        if self._load() is not None:
            return READY
        return DAMAGED if self.root.is_dir() else MISSING

    def read(self, name: str) -> tuple[bytes, str]:
        files = self._load()
        if files is None or name not in files:
            raise SubtitleError("找不到字幕渲染器文件。", 404)
        return files[name], RENDERER_TYPES[PurePosixPath(name).suffix]

    def _load(self) -> Optional[dict[str, bytes]]:
        with self._lock:
            if self._files is None:
                self._files = self._read_all()
            return self._files

    def _read_all(self) -> Optional[dict[str, bytes]]:
        files = {}
        for name, size, digest in RENDERER_SPECS:
            try:
                with open(self.root / name, "rb") as stream:
                    data = stream.read(size + 1)
            except OSError:
                return None
            if hashlib.sha256(data).hexdigest() != digest:
                return None
            files[name] = data
        return files
