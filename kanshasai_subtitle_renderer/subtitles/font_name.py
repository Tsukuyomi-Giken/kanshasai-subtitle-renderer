"""从字体文件里读取字体名称。渲染器按这个名称找字体，与文件名无关。

字体可能来自任何人，不要假设它的结构正确。
"""

from __future__ import annotations

import re
import struct
from collections.abc import Iterator
from typing import Optional

MAX_FAMILY_LENGTH = 200

# 名称要写进 ASS 的样式行：逗号和换行会变成别的内容，开头的 "@" 表示竖排。
_USABLE = re.compile(rf"(?!@)[^\x00-\x1f\x7f,]{{1,{MAX_FAMILY_LENGTH}}}")
_FAMILY = 1
_WINDOWS = 3
_WINDOWS_ENCODINGS = frozenset({0, 1, 10})  # 符号字体和 Unicode，文字都是 UTF-16BE。
_WINDOWS_ENGLISH = 0x409
_MAC = 1
_MAC_ROMAN = 0


def _name_table(data: bytes) -> bytes:
    # .ttc 开头是各个字体的位置，这里只读第一个。
    start = struct.unpack_from(">L", data, 12)[0] if data.startswith(b"ttcf") else 0
    (count,) = struct.unpack_from(">H", data, start + 4)
    for index in range(count):
        tag, _, offset, length = struct.unpack_from(">4s3L", data, start + 12 + index * 16)
        if tag == b"name":
            return data[offset : offset + length]
    return b""


def _families(table: bytes) -> Iterator[tuple[int, str]]:
    """逐个返回名称和它的先后：Windows 英文、Windows 其他语言、Mac。"""
    _, count, strings = struct.unpack_from(">3H", table)
    for index in range(count):
        platform, encoding, language, kind, length, offset = struct.unpack_from(">6H", table, 6 + index * 12)
        text = table[strings + offset : strings + offset + length]
        if kind != _FAMILY or len(text) != length:
            continue
        if platform == _WINDOWS and encoding in _WINDOWS_ENCODINGS:
            yield 0 if language == _WINDOWS_ENGLISH else 1, text.decode("utf-16-be", "replace")
        elif platform == _MAC and encoding == _MAC_ROMAN:
            yield 2, text.decode("mac-roman")


def font_family(data: bytes) -> Optional[str]:
    """返回 .ttf、.otf 或 .ttc 里第一个字体的名称。读不出来或不能使用时返回 None，.woff2 是压缩的，也返回 None。"""
    try:
        families = sorted(_families(_name_table(data)), key=lambda item: item[0])
    except struct.error:
        return None
    return next((name for _, name in families if _USABLE.fullmatch(name)), None)
