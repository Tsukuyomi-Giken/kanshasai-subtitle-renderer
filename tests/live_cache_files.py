"""测试共用的小型 Live 缓存：格式与真实缓存相同，只含开演设置。"""

import base64
import os
import struct
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from typing import Optional
from unittest import mock

from kanshasai_subtitle_renderer import live_cache

BLOCK_SIZE = 65536
# 测试缓存里各项数据的偏移，代替真实缓存的偏移。
ACTIVE_OFFSET = 50
DEBUG_TABLE_OFFSET = 100
EVENT_TABLE_OFFSET = 3000
# 全部官方场次，日本时间。
OFFICIAL_TIMES = tuple(
    datetime(year, month, day, hour, tzinfo=live_cache.JST).timestamp()
    for year, month, day, hour in (
        (2026, 12, 26, 21),
        (2027, 1, 2, 12),
        (2027, 1, 3, 21),
        (2027, 1, 6, 21),
        (2027, 1, 10, 12),
        (2027, 1, 13, 21),
        (2027, 1, 16, 12),
        (2027, 1, 17, 21),
    )
)


def encrypt(data: bytes, chunk_size: int = BLOCK_SIZE) -> bytes:
    """按缓存的记录格式加密：nonce、密文长度、密文、校验值。"""
    from Crypto.Cipher import AES

    out = b""
    for start in range(0, len(data), chunk_size):
        cipher = AES.new(live_cache.BUNDLE_KEY, AES.MODE_GCM, nonce=os.urandom(12))
        ciphertext, tag = cipher.encrypt_and_digest(data[start : start + chunk_size])
        out += cipher.nonce + struct.pack("<I", len(ciphertext)) + ciphertext + tag
    return out


def write_cache(path: Path, blocks: list[bytes]) -> None:
    """写一个加密的小型 UnityFS 缓存，全部数据块属于同一个节点。"""
    encrypted = [encrypt(block) for block in blocks]
    raw_size = sum(map(len, blocks))
    info = b"\0" * 16 + struct.pack(">I", len(blocks))
    info += b"".join(struct.pack(">IIH", len(raw), len(data), 0) for raw, data in zip(blocks, encrypted))
    info += struct.pack(">IQQI", 1, 0, raw_size, 4) + b"BuildPlayer-Main\0"
    prefix = b"UnityFS\0" + struct.pack(">I", 8) + b"5.x.x\0" + b"6000.0.67f1-DWR\0"
    data_start = live_cache.align16(len(prefix) + 20)
    size = data_start + sum(map(len, encrypted)) + len(info)
    header = prefix + struct.pack(">QIII", size, len(info), len(info), 0x480)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header.ljust(data_start, b"\0") + b"".join(encrypted) + info)


def _name(text: str) -> bytes:
    return struct.pack("<I", len(text)) + text.encode("utf-16-le")


def variable_table(length: int, parts: dict[int, bytes]) -> bytes:
    """在指定位置放好内容，返回 Base64 长度为 length 的变量表。"""
    table = bytearray(length // 4 * 3 - 2)
    for position, part in parts.items():
        table[position : position + len(part)] = part
    encoded = base64.b64encode(table)
    assert len(encoded) == length
    return encoded


def scene(first_event: str = live_cache.OFFICIAL_EVENTS[0], pm_time: float = 3222.0, active: bytes = b"\0") -> bytes:
    """解压后的场景数据，只含开演设置。"""
    texts = (first_event, *live_cache.OFFICIAL_EVENTS[1:])
    events = {position: text.encode("utf-16-le") for position, text in zip(live_cache.EVENT_TEXT_POSITIONS, texts)}
    value = "Value".encode("utf-16-le")
    time_position = live_cache.DEBUG_TIME_POSITION
    debug = {
        100: _name("m_Time"),
        time_position - len(value): value + struct.pack("<f", pm_time),
        1100: _name("m_LiveManager"),
    }
    raw = bytearray(BLOCK_SIZE + 4)
    for offset, data in (
        (ACTIVE_OFFSET - 18, struct.pack("<I", 9) + b"DebugLive"),
        (ACTIVE_OFFSET, active),
        (DEBUG_TABLE_OFFSET, variable_table(live_cache.DEBUG_TABLE_LENGTH, debug)),
        (EVENT_TABLE_OFFSET, variable_table(live_cache.EVENT_TABLE_LENGTH, {100: _name("m_EventTimes"), **events})),
    ):
        raw[offset : offset + len(data)] = data
    return bytes(raw)


class CacheTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.cache_root = self.root / "Cache-WindowsPlayer"
        self.live = self.cache_root / "world" / "version" / "__data"
        constants = mock.patch.multiple(
            live_cache,
            TARGET_NODE_LAYOUT=(("BuildPlayer-Main", 0, BLOCK_SIZE + 4, 4),),
            EVENT_TABLE_OFFSET=EVENT_TABLE_OFFSET,
            DEBUG_ACTIVE_OFFSET=ACTIVE_OFFSET,
            DEBUG_TABLE_OFFSET=DEBUG_TABLE_OFFSET,
        )
        constants.start()
        self.addCleanup(constants.stop)

    def write_live(self, raw: Optional[bytes] = None, block_size: int = BLOCK_SIZE) -> None:
        raw = scene() if raw is None else raw
        write_cache(self.live, [raw[start : start + block_size] for start in range(0, len(raw), block_size)])
