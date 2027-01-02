"""只读 VRChat 的 Live 地图缓存：找到缓存文件，读出开演设置。

缓存是 UnityFS 文件，数据块用 AES-GCM 加密。开演设置只占其中几块，读的时候只解密这几块。
本模块不写任何文件。

世界版本更新后，用 VRChat 刚下载的缓存取得新的常量：

    python -m kanshasai_subtitle_renderer.live_cache <缓存文件>
"""

from __future__ import annotations

import base64
import bisect
import hashlib
import json
import lzma
import math
import os
import re
import struct
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import BinaryIO, Optional

try:
    from Crypto.Cipher import AES
except ImportError:  # pragma: no cover - 运行时再检查
    AES = None

try:
    import lz4.block
except ImportError:  # pragma: no cover - 运行时再检查
    lz4 = None


WORLD_ID = "wrld_b727d553-cd9f-406e-b88f-8191ff31a5be"
WORLD_PEPPER = "MKEf6MXxgp5zN4YZkSdoj3oVygj6rLDTLXk6BQHnpyCRdv6R7d8Hm4nGs6LwQ9Ce"
BUNDLE_KEY = hashlib.sha256(f"{WORLD_ID}-{WORLD_PEPPER}".encode("ascii")).digest()
EVENT_FORMAT = "%Y/%m/%d %H:%M:%S"
JST = timezone(timedelta(hours=9))

# 以下常量属于 v12 地图。偏移都从解密、解压后的数据开头算起。
# 各节点的名称、偏移、大小和标志。世界版本不同，节点大小就不同，靠它认出缓存是不是这个版本。
TARGET_NODE_LAYOUT = (
    ("BuildPlayer-Main.sharedAssets", 0, 1488300580, 4),
    ("BuildPlayer-Main", 1488300580, 103818336, 4),
    ("BuildPlayer-Main.resource", 1592118916, 233155744, 0),
)
# /Main/LiveSystem_Main 的 Udon 公共变量表：Base64 文本的偏移和长度。
EVENT_TABLE_OFFSET = 1591985088
EVENT_TABLE_LENGTH = 12340
# 官方场次（日本时间），即表里的 m_EventTimes，顺序与地图的场次编号一致。
OFFICIAL_EVENTS = (
    "2026/12/26 21:00:00",
    "2027/1/2 12:00:00",
    "2027/1/3 21:00:00",
    "2027/1/6 21:00:00",
    "2027/1/10 12:00:00",
    "2027/1/13 21:00:00",
    "2027/1/16 12:00:00",
    "2027/1/17 21:00:00",
)
# 各场次的文字（UTF-16）在 Base64 解码后的表里的位置。
EVENT_TEXT_POSITIONS = (8444, 8488, 8528, 8568, 8608, 8650, 8692, 8734)
# DebugLive 对象：启用状态那一个字节的偏移，为 1 时演出不在场次的时间开演。
DEBUG_ACTIVE_OFFSET = 1576443082
# DebugLive 的 Udon 公共变量表：Base64 文本的偏移和长度，以及 m_Time（演出从第几秒开始，float）在解码后的位置。
DEBUG_TABLE_OFFSET = 1591747664
DEBUG_TABLE_LENGTH = 1860
DEBUG_TIME_POSITION = 967


class ToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class InstalledShow:
    """缓存里的开演设置。时间都是 Unix 时间。

    ``mode`` 为 "official" 时，场次与 ``OFFICIAL_EVENTS`` 相同；为 "schedule" 时，第一场在 ``start`` 开演，与
    ``OFFICIAL_EVENTS`` 的第一场不同；为 "debug" 时，演出不在场次的时间开演，开始后从 ``pm_time`` 秒播放，开始
    的时刻只能从日志得知。``events`` 是全部场次的开演时间，顺序与地图的场次编号一致。

    ``replaced_at`` 是缓存文件最后写入的时间，由调用方在 ``mode`` 不是 "official" 时填写。VRChat 只下载马上要
    载入的地图，载入以后不会再写入这个文件，所以载入以后才写入的文件不是正在使用的那一份。
    """

    mode: str
    start: Optional[float]
    pm_time: Optional[float]
    events: tuple[float, ...] = ()
    replaced_at: Optional[float] = None


@dataclass
class Block:
    uncompressed_size: int
    compressed_size: int
    flags: int
    raw_offset: int = 0
    data_offset: int = 0


@dataclass
class Node:
    offset: int
    size: int
    flags: int
    name: str


@dataclass
class Layout:
    flags: int
    blocks: list[Block]
    nodes: list[Node]
    raw_size: int
    raw_offsets: list[int]


def align16(value: int) -> int:
    return (value + 15) // 16 * 16


def _read_cstring(fh: BinaryIO) -> str:
    buf = bytearray()
    while True:
        ch = fh.read(1)
        if not ch:
            raise ToolError("UnityFS 字符串未结束。")
        if ch == b"\x00":
            return buf.decode("utf-8", "replace")
        buf += ch


def _read_exact(fh: BinaryIO, length: int, what: str) -> bytes:
    data = fh.read(length)
    if len(data) != length:
        raise ToolError(f"UnityFS {what}截断。")
    return data


def parse_layout(path: Path) -> Layout:
    try:
        file_size = path.stat().st_size
    except OSError as exc:
        raise ToolError(f"无法读取缓存文件：{path}（{exc}）") from exc
    try:
        fh = open(path, "rb")
    except OSError as exc:
        raise ToolError(f"无法打开缓存文件：{path}（{exc}）") from exc
    with fh:
        if fh.read(8) != b"UnityFS\x00":
            raise ToolError(f"不是 UnityFS 文件：{path}")
        _version = struct.unpack(">I", _read_exact(fh, 4, "版本字段"))[0]
        _unity_version = _read_cstring(fh)
        _unity_revision = _read_cstring(fh)
        size, info_size, info_usize, flags = struct.unpack(">QIII", _read_exact(fh, 20, "头部字段"))
        if size != file_size:
            raise ToolError(f"头部文件大小不符：{size} != {file_size}")
        data_start = align16(fh.tell())
        if data_start > file_size:
            raise ToolError("UnityFS 头部截断。")

        info_offset = file_size - info_size if flags & 0x80 else data_start
        if info_offset < data_start or info_offset + info_size > file_size:
            raise ToolError("UnityFS 块表位置异常。")
        fh.seek(info_offset)
        info_raw = _read_exact(fh, info_size, "块表")
        comp = flags & 0x3F
        if comp == 0:
            info = info_raw
        elif comp in (2, 3):
            if lz4 is None:
                raise ToolError("需要 lz4：请在仓库根目录运行 uv sync")
            try:
                info = lz4.block.decompress(info_raw, uncompressed_size=info_usize)
            except Exception as exc:
                raise ToolError(f"UnityFS 块表 LZ4 解压失败：{exc}") from exc
        elif comp == 1:
            try:
                info = lzma.decompress(info_raw)
            except Exception as exc:
                raise ToolError(f"UnityFS 块表 LZMA 解压失败：{exc}") from exc
        else:
            raise ToolError(f"不支持的 UnityFS 块表压缩类型：{comp}")
        if len(info) != info_usize:
            raise ToolError("UnityFS 块表解压长度不符。")

        if len(info) < 20:
            raise ToolError("UnityFS 块表过短。")
        offset = 16  # 跳过 uncompressedDataHash
        block_count = struct.unpack_from(">I", info, offset)[0]
        offset += 4
        blocks = []
        for _ in range(block_count):
            if offset + 10 > len(info):
                raise ToolError("UnityFS 块表记录截断。")
            usize, csize, bflags = struct.unpack_from(">IIH", info, offset)
            offset += 10
            blocks.append(Block(usize, csize, bflags))
        if offset + 4 > len(info):
            raise ToolError("UnityFS 节点表截断。")
        node_count = struct.unpack_from(">I", info, offset)[0]
        offset += 4
        nodes = []
        for _ in range(node_count):
            if offset + 20 > len(info):
                raise ToolError("UnityFS 节点记录截断。")
            n_offset, n_size, n_flags = struct.unpack_from(">QQI", info, offset)
            offset += 20
            end = info.find(b"\x00", offset)
            if end < 0:
                raise ToolError("UnityFS 节点名称截断。")
            name = info[offset:end].decode("utf-8", "replace")
            offset = end + 1
            nodes.append(Node(n_offset, n_size, n_flags, name))
        if offset != len(info):
            raise ToolError(f"UnityFS 块表尾部有 {len(info) - offset} 字节未解析。")

        raw_offset = 0
        data_offset = data_start
        raw_offsets = []
        for block in blocks:
            block.raw_offset = raw_offset
            block.data_offset = data_offset
            raw_offsets.append(raw_offset)
            raw_offset += block.uncompressed_size
            data_offset += block.compressed_size
        if info_offset != data_offset:
            raise ToolError("UnityFS 数据区与块表位置不一致。")

        return Layout(flags=flags, blocks=blocks, nodes=nodes, raw_size=raw_offset, raw_offsets=raw_offsets)


def decrypt_records(data: bytes, key: bytes) -> bytes:
    """解密并校验一个数据块里的全部记录，返回明文。"""
    if AES is None:
        raise ToolError("需要 pycryptodome：请在仓库根目录运行 uv sync")
    out = bytearray()
    cursor = 0
    size = len(data)
    while cursor < size:
        if cursor + 16 > size:
            raise ToolError("记录头不完整。")
        nonce = data[cursor : cursor + 12]
        length = struct.unpack_from("<I", data, cursor + 12)[0]
        if cursor + 32 + length > size:
            raise ToolError(f"记录长度异常：offset={cursor}, length={length}")
        ciphertext = data[cursor + 16 : cursor + 16 + length]
        tag = data[cursor + 16 + length : cursor + 32 + length]
        cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
        try:
            out.extend(cipher.decrypt_and_verify(ciphertext, tag))
        except ValueError as exc:
            raise ToolError("记录 AES-GCM 校验失败，密钥或记录损坏。") from exc
        cursor += 32 + length
    if cursor != size:
        raise ToolError("记录尾部残留字节。")
    return bytes(out)


def decompress_block(plain: bytes, block: Block) -> bytes:
    compression = block.flags & 0x3F
    if compression == 0:
        raw = plain
    elif compression in (2, 3):
        if lz4 is None:
            raise ToolError("需要 lz4：请在仓库根目录运行 uv sync")
        try:
            raw = lz4.block.decompress(plain, uncompressed_size=block.uncompressed_size)
        except Exception as exc:
            raise ToolError(f"UnityFS 块 LZ4 解压失败：{exc}") from exc
    elif compression == 1:
        try:
            raw = lzma.decompress(plain)
        except Exception as exc:
            raise ToolError(f"UnityFS 块 LZMA 解压失败：{exc}") from exc
    else:
        raise ToolError(f"不支持的 UnityFS 块压缩类型：{compression}")
    if len(raw) != block.uncompressed_size:
        raise ToolError("UnityFS 块解压长度不符。")
    return raw


def read_block_raw(layout: Layout, fh: BinaryIO, index: int, key: bytes) -> bytes:
    block = layout.blocks[index]
    fh.seek(block.data_offset)
    encrypted = fh.read(block.compressed_size)
    if len(encrypted) != block.compressed_size:
        raise ToolError("UnityFS 块数据截断。")
    return decompress_block(decrypt_records(encrypted, key), block)


def locate_raw_span(layout: Layout, raw_offset: int, length: int) -> list[tuple[int, int, int]]:
    """把解压后数据里的一段范围换成各数据块里的 (块号, 块内偏移, 长度)。"""
    if length < 0 or raw_offset < 0 or raw_offset + length > layout.raw_size:
        raise ToolError(f"原始数据范围越界：offset={raw_offset}, length={length}")
    if length == 0:
        return []
    index = bisect.bisect_right(layout.raw_offsets, raw_offset) - 1
    if index < 0:
        raise ToolError(f"raw 偏移超出范围：{raw_offset}")
    pieces = []
    remaining = length
    offset = raw_offset
    while remaining:
        if index >= len(layout.blocks):
            raise ToolError(f"raw 数据范围超出块表：offset={raw_offset}, length={length}")
        block = layout.blocks[index]
        local = offset - block.raw_offset
        if local < 0 or local >= block.uncompressed_size:
            raise ToolError(f"raw 数据范围超出块：offset={offset}, block={index}")
        take = min(remaining, block.uncompressed_size - local)
        if take <= 0:
            raise ToolError(f"raw 数据范围为空：offset={offset}, block={index}")
        pieces.append((index, local, take))
        offset += take
        remaining -= take
        index += 1
    return pieces


def event_text_to_local(text: str, local_tz: Optional[tzinfo] = None) -> str:
    """把缓存里的日本时间换成本机时区的时间。"""
    return datetime.strptime(text, EVENT_FORMAT).replace(tzinfo=JST).astimezone(local_tz).strftime(EVENT_FORMAT)


def _profile_dir() -> Path:
    return Path(os.environ.get("USERPROFILE") or str(Path.home()))


def vrchat_data_dir() -> Path:
    return _profile_dir() / "AppData" / "LocalLow" / "VRChat" / "VRChat"


def vrchat_config_path() -> Path:
    return vrchat_data_dir() / "config.json"


def read_config_cache_root(config_path: Optional[Path] = None) -> Optional[Path]:
    path = config_path if config_path is not None else vrchat_config_path()
    try:
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    raw = data.get("cache_directory")
    if not isinstance(raw, str) or not raw.strip():
        return None
    value = os.path.expandvars(os.path.expanduser(raw.strip()))
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = path.parent / candidate
    try:
        candidate = candidate.resolve()
    except OSError:
        return None
    if candidate.name.lower() == "cache-windowsplayer":
        root = candidate
        parent = candidate.parent
    else:
        root = candidate / "Cache-WindowsPlayer"
        parent = candidate
    if parent.is_dir():
        return root
    return None


def default_cache_root() -> Path:
    configured = read_config_cache_root()
    if configured is not None:
        return configured
    return vrchat_data_dir() / "Cache-WindowsPlayer"


def _is_target_layout(layout: Layout) -> bool:
    actual = [(node.name, node.offset, node.size, node.flags) for node in layout.nodes]
    if actual != list(TARGET_NODE_LAYOUT):
        return False
    return bool(layout.flags & 0x400)


def is_target_cache(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        layout = parse_layout(path)
    except Exception:
        return False
    return _is_target_layout(layout)


def find_live_cache(cache_data: Optional[Path] = None, cache_root: Optional[Path] = None) -> Path:
    if cache_data is not None:
        path = cache_data.expanduser().resolve()
        if not path.is_file():
            raise ToolError("找不到指定的缓存文件。\n请确认 VRChat 缓存位置后重试。")
        if not is_target_cache(path):
            raise ToolError("指定的缓存文件不是感谢祭 Live 地图缓存。\n请确认 VRChat 缓存位置后重试。")
        return path

    root = cache_root.expanduser() if cache_root is not None else default_cache_root()
    if not root.is_dir():
        raise ToolError("找不到 VRChat 缓存目录。\n请确认 VRChat 的缓存位置，或在控制台填写“VRChat 缓存位置”。")
    matches = []
    for candidate in sorted(root.glob("*/*/__data")):
        if is_target_cache(candidate):
            matches.append(candidate.resolve())
    if not matches:
        raise ToolError("没有找到感谢祭 Live 地图缓存。\n请先在 VRChat 进入一次感谢祭 Live 地图，再重新检查。")
    if len(matches) > 1:
        raise ToolError(
            "找到多个感谢祭 Live 地图缓存，无法确定使用哪一个。\n请在控制台填写“VRChat 缓存位置”，或只保留一份缓存。"
        )
    return matches[0]


def _read_raw(layout: Layout, fh: BinaryIO, offset: int, length: int) -> bytes:
    """读出解压后数据里的一段，只解密它所在的数据块。"""
    return b"".join(
        read_block_raw(layout, fh, index, BUNDLE_KEY)[local : local + take]
        for index, local, take in locate_raw_span(layout, offset, length)
    )


def read_installed_show(path: Path) -> InstalledShow:
    """从缓存文件里读出开演设置。不是这个版本的 Live 缓存，或内容读不通时抛出 ToolError 或 ValueError。"""
    layout = parse_layout(path)
    if not _is_target_layout(layout):
        raise ToolError("不是可识别的感谢祭缓存。")
    pm_time = None
    with open(path, "rb") as fh:
        table = base64.b64decode(_read_raw(layout, fh, EVENT_TABLE_OFFSET, EVENT_TABLE_LENGTH), validate=True)
        if _read_raw(layout, fh, DEBUG_ACTIVE_OFFSET, 1) == b"\x01":
            debug_table = base64.b64decode(_read_raw(layout, fh, DEBUG_TABLE_OFFSET, DEBUG_TABLE_LENGTH), validate=True)
            pm_time = round(struct.unpack_from("<f", debug_table, DEBUG_TIME_POSITION)[0], 3)
            if not math.isfinite(pm_time) or pm_time < 0:
                raise ToolError("不是可识别的感谢祭缓存。")

    # 按 OFFICIAL_EVENTS 的位置和长度取出场次。位置对不上时，取出的文字不是时间，strptime 会抛出 ValueError。
    texts = [
        table[position : position + 2 * len(official)].decode("utf-16-le")
        for official, position in zip(OFFICIAL_EVENTS, EVENT_TEXT_POSITIONS)
    ]
    events = tuple(datetime.strptime(text, EVENT_FORMAT).replace(tzinfo=JST).timestamp() for text in texts)
    if pm_time is not None:
        return InstalledShow("debug", None, pm_time, events)
    if texts[0] != OFFICIAL_EVENTS[0]:
        return InstalledShow("schedule", events[0], None, events)
    return InstalledShow("official", None, None, events)


def derive_constants(path: Path) -> dict[str, object]:
    """从 VRChat 下载的缓存里找出本模块开头的各项常量。要解密整个场景节点，只供更新世界版本时使用。"""
    layout = parse_layout(path)
    scene = next((node for node in layout.nodes if node.name == "BuildPlayer-Main"), None)
    if scene is None:
        raise ToolError("不是可识别的感谢祭缓存。")
    with open(path, "rb") as fh:
        raw = _read_raw(layout, fh, scene.offset, scene.size)

    def find_table(*names: str) -> tuple[int, int, bytes]:
        """找出唯一一个含有全部变量名的公共变量表，返回偏移、Base64 长度和解码后的内容。"""
        # 变量名前有 4 字节长度，连同长度一起比较，m_Time 就不会匹配到 m_TimeCore。
        keys = [struct.pack("<I", len(name)) + name.encode("utf-16-le") for name in names]
        found = []
        for match in re.finditer(rb"[A-Za-z0-9+/]{1000,}={0,2}", raw):
            if len(match[0]) % 4 == 0:
                table = base64.b64decode(match[0])
                if all(key in table for key in keys):
                    found.append((scene.offset + match.start(), len(match[0]), table))
        if len(found) != 1:
            raise ToolError(f"应该只有一个变量表含有 {names}，实际有 {len(found)} 个。")
        return found[0]

    event_offset, event_length, event_table = find_table("m_EventTimes")
    debug_offset, debug_length, debug_table = find_table("m_Time", "m_LiveManager")
    texts = list(re.finditer(rb"(?:\d\x00){4}/\x00(?:[\d/: ]\x00)+", event_table))
    time_value = re.search("m_Time".encode("utf-16-le") + b".*?" + "Value".encode("utf-16-le"), debug_table, re.DOTALL)
    # GameObject 的名称之后依次是补齐到 4 字节的空位、2 字节的 tag 和 1 字节的启用状态。
    names = list(re.finditer(rb"\x09\x00{3}DebugLive\x00{3}", raw))
    if time_value is None or len(names) != 1:
        raise ToolError("找不到 DebugLive。")
    return {
        "TARGET_NODE_LAYOUT": tuple((node.name, node.offset, node.size, node.flags) for node in layout.nodes),
        "EVENT_TABLE_OFFSET": event_offset,
        "EVENT_TABLE_LENGTH": event_length,
        "OFFICIAL_EVENTS": tuple(match[0].decode("utf-16-le") for match in texts),
        "EVENT_TEXT_POSITIONS": tuple(match.start() for match in texts),
        "DEBUG_ACTIVE_OFFSET": scene.offset + names[0].end() + 2,
        "DEBUG_TABLE_OFFSET": debug_offset,
        "DEBUG_TABLE_LENGTH": debug_length,
        "DEBUG_TIME_POSITION": time_value.end(),
    }


if __name__ == "__main__":
    for constant, value in derive_constants(Path(sys.argv[1])).items():
        print(f"{constant} = {value!r}")
