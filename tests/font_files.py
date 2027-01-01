"""测试用的最小字体文件：只有 ``name`` 表，不能用来绘制。"""

import struct

WINDOWS_ENGLISH = (3, 1, 0x409)
WINDOWS_JAPANESE = (3, 1, 0x411)
MAC_ENGLISH = (1, 0, 0)


def name_record(text: str, kind: tuple[int, int, int] = WINDOWS_ENGLISH, name_id: int = 1) -> tuple:
    return (*kind, name_id, text.encode("mac-roman" if kind[0] == 1 else "utf-16-be"))


def font_bytes(*records: tuple, tag: bytes = b"\0\1\0\0", start: int = 0) -> bytes:
    """``start`` 是这个字体在 .ttc 里的位置，表的位置从整个文件的开头算起。"""
    entries, strings = b"", b""
    for platform, encoding, language, name_id, text in records:
        entries += struct.pack(">6H", platform, encoding, language, name_id, len(text), len(strings))
        strings += text
    table = struct.pack(">3H", 0, len(records), 6 + len(entries)) + entries + strings
    head = tag + struct.pack(">4H", 2, 0, 0, 0)
    offset = start + len(head) + 32
    head += struct.pack(">4s3L", b"cmap", 0, offset, 0) + struct.pack(">4s3L", b"name", 0, offset, len(table))
    return head + table


def collection_bytes(*families: str) -> bytes:
    fonts, offsets = b"", []
    first = 12 + 4 * len(families)
    for family in families:
        offsets.append(first + len(fonts))
        fonts += font_bytes(name_record(family), start=offsets[-1])
    return b"ttcf" + struct.pack(f">2L{len(offsets)}L", 0x10000, len(offsets), *offsets) + fonts
