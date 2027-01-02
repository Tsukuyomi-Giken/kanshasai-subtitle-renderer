import json
import os
import struct
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from unittest import mock

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))
from kanshasai_subtitle_renderer import live_cache  # noqa: E402
from kanshasai_subtitle_renderer.live_cache import InstalledShow, ToolError  # noqa: E402
from tests.live_cache_files import (  # noqa: E402
    BLOCK_SIZE,
    EVENT_TABLE_OFFSET,
    OFFICIAL_TIMES,
    CacheTestCase,
    encrypt,
    scene,
    variable_table,
    write_cache,
)


class InstalledShowTest(CacheTestCase):
    def test_official_cache_gives_the_planned_shows(self) -> None:
        self.write_live()
        show = live_cache.read_installed_show(self.live)
        self.assertEqual(show, InstalledShow("official", None, None, OFFICIAL_TIMES))

    def test_schedule_gives_the_start_of_the_first_show(self) -> None:
        self.write_live(scene(first_event="2027/02/03 21:05:00"))
        show = live_cache.read_installed_show(self.live)
        start = datetime(2027, 2, 3, 12, 5, tzinfo=timezone.utc).timestamp()
        self.assertEqual(show, InstalledShow("schedule", start, None, (start, *OFFICIAL_TIMES[1:])))

    def test_debug_gives_the_start_position_but_no_start_time(self) -> None:
        self.write_live(scene(pm_time=217.7, active=b"\1"))
        show = live_cache.read_installed_show(self.live)
        self.assertEqual(show, InstalledShow("debug", None, 217.7, OFFICIAL_TIMES))

    def test_tables_may_cross_blocks(self) -> None:
        self.write_live(scene(pm_time=217.7, active=b"\1"), block_size=700)
        self.assertEqual(live_cache.read_installed_show(self.live).pm_time, 217.7)

    def test_only_the_needed_blocks_are_read(self) -> None:
        self.write_live(block_size=1000)
        with mock.patch.object(live_cache, "read_block_raw", wraps=live_cache.read_block_raw) as read:
            live_cache.read_installed_show(self.live)
        # 第 0 块有 DebugLive 的启用状态，变量表在第 3 到 15 块。
        self.assertEqual({call.args[2] for call in read.call_args_list}, {0, *range(3, 16)})

    def test_constants_from_a_downloaded_cache(self) -> None:
        self.write_live(block_size=1000)
        for name, value in live_cache.derive_constants(self.live).items():
            with self.subTest(name):
                self.assertEqual(value, getattr(live_cache, name))


class BadCacheTest(CacheTestCase):
    def assert_unreadable(self) -> None:
        with self.assertRaises((ToolError, ValueError)):
            live_cache.read_installed_show(self.live)

    def test_another_world_version(self) -> None:
        self.write_live(scene() + b"\0" * 16)
        self.assertFalse(live_cache.is_target_cache(self.live))
        self.assert_unreadable()

    def test_truncated_file(self) -> None:
        self.write_live()
        data = self.live.read_bytes()
        for size in (0, 8, 12, 50, 1000, len(data) - 1):
            with self.subTest(size=size):
                self.live.write_bytes(data[:size])
                self.assertFalse(live_cache.is_target_cache(self.live))
                self.assert_unreadable()

    def test_file_with_data_not_written_yet(self) -> None:
        self.write_live()
        data = self.live.read_bytes()
        self.live.write_bytes(data[:1000].ljust(len(data), b"\0"))
        self.assertFalse(live_cache.is_target_cache(self.live))
        self.assert_unreadable()
        # 块表已经写好、数据还没写完。
        self.live.write_bytes(data[:1000] + b"\0" * 60000 + data[61000:])
        self.assertTrue(live_cache.is_target_cache(self.live))
        self.assert_unreadable()

    def test_damaged_block(self) -> None:
        self.write_live()
        data = bytearray(self.live.read_bytes())
        data[2000] ^= 1
        self.live.write_bytes(data)
        self.assert_unreadable()

    def test_garbage(self) -> None:
        self.live.parent.mkdir(parents=True)
        for data in (b"cache", b"\0" * 5000, b"UnityFS\0" + b"\xff" * 5000):
            with self.subTest(data=data[:10]):
                self.live.write_bytes(data)
                self.assertFalse(live_cache.is_target_cache(self.live))
                self.assert_unreadable()

    def test_corrupt_compressed_block_table(self) -> None:
        info = b"not-lzma-data"
        prefix = b"UnityFS\0" + struct.pack(">I", 8) + b"5.x\0" + b"0\0"
        data_start = live_cache.align16(len(prefix) + 20)
        header = prefix + struct.pack(">QIII", data_start + len(info), len(info), 0, 0x80 | 1)
        self.live.parent.mkdir(parents=True)
        self.live.write_bytes(header.ljust(data_start, b"\0") + info)
        with self.assertRaises(ToolError):
            live_cache.parse_layout(self.live)

    def test_content_that_makes_no_sense(self) -> None:
        other_tables = bytearray(scene())
        other_tables[EVENT_TABLE_OFFSET : EVENT_TABLE_OFFSET + live_cache.EVENT_TABLE_LENGTH] = variable_table(
            live_cache.EVENT_TABLE_LENGTH, {}
        )
        for name, raw in (
            ("没有变量表", bytes(BLOCK_SIZE + 4)),
            ("表里没有场次", bytes(other_tables)),
            ("场次不是时间", scene(first_event="2027/13/03 21:05:00")),
            ("秒数不是数字", scene(pm_time=float("nan"), active=b"\1")),
            ("秒数是负数", scene(pm_time=-1, active=b"\1")),
        ):
            with self.subTest(name):
                self.write_live(raw)
                self.assert_unreadable()


class FindLiveCacheTest(CacheTestCase):
    def test_finds_the_live_cache_among_other_worlds(self) -> None:
        self.write_live()
        write_cache(self.cache_root / "other" / "version" / "__data", [b"other world"])
        self.assertEqual(live_cache.find_live_cache(cache_root=self.cache_root), self.live)
        self.assertEqual(live_cache.find_live_cache(cache_data=self.live), self.live)

    def test_uses_the_vrchat_config(self) -> None:
        self.write_live()
        with mock.patch.dict(os.environ, {"USERPROFILE": str(self.root)}):
            config = live_cache.vrchat_config_path()
            config.parent.mkdir(parents=True)
            self.assertEqual(live_cache.default_cache_root(), config.parent / "Cache-WindowsPlayer")
            config.write_text(json.dumps({"cache_directory": str(self.root)}), encoding="utf-8")
            self.assertEqual(live_cache.default_cache_root(), self.cache_root)
            self.assertEqual(live_cache.find_live_cache(), self.live)

    def test_read_config_cache_root_variants(self) -> None:
        config = self.root / "config.json"
        self.assertIsNone(live_cache.read_config_cache_root(config))
        self.cache_root.mkdir()
        (self.root / "relative").mkdir()
        for value, expected in (
            (str(self.root), self.cache_root),
            (str(self.cache_root), self.cache_root),
            ("relative", self.root / "relative" / "Cache-WindowsPlayer"),
            ("", None),
            (123, None),
            (str(self.root / "missing"), None),
        ):
            with self.subTest(value=value):
                config.write_text(json.dumps({"cache_directory": value}), encoding="utf-8")
                self.assertEqual(live_cache.read_config_cache_root(config), expected)
        config.write_text("{bad json", encoding="utf-8")
        self.assertIsNone(live_cache.read_config_cache_root(config))

    def test_error_messages(self) -> None:
        def message(cache_data: Optional[Path] = None, cache_root: Optional[Path] = None) -> str:
            with self.assertRaises(ToolError) as caught:
                live_cache.find_live_cache(cache_data=cache_data, cache_root=cache_root)
            return str(caught.exception)

        self.assertEqual(message(cache_data=self.live), "找不到指定的缓存文件。\n请确认 VRChat 缓存位置后重试。")
        self.assertEqual(
            message(cache_root=self.cache_root),
            "找不到 VRChat 缓存目录。\n请确认 VRChat 的缓存位置，或在控制台填写“VRChat 缓存位置”。",
        )
        write_cache(self.live, [b"other world"])
        self.assertEqual(
            message(cache_data=self.live),
            "指定的缓存文件不是感谢祭 Live 地图缓存。\n请确认 VRChat 缓存位置后重试。",
        )
        self.assertEqual(
            message(cache_root=self.cache_root),
            "没有找到感谢祭 Live 地图缓存。\n请先在 VRChat 进入一次感谢祭 Live 地图，再重新检查。",
        )
        self.write_live()
        write_cache(self.cache_root / "world" / "second" / "__data", [scene()])
        self.assertEqual(
            message(cache_root=self.cache_root),
            "找到多个感谢祭 Live 地图缓存，无法确定使用哪一个。\n请在控制台填写“VRChat 缓存位置”，或只保留一份缓存。",
        )


class HelpersTest(unittest.TestCase):
    def test_records_may_be_split_and_are_verified(self) -> None:
        data = bytes(range(256)) * 600
        records = bytearray(encrypt(data))
        self.assertEqual(live_cache.decrypt_records(bytes(records), live_cache.BUNDLE_KEY), data)
        records[-1] ^= 1
        with self.assertRaises(ToolError):
            live_cache.decrypt_records(bytes(records), live_cache.BUNDLE_KEY)

    def test_locate_raw_span_crosses_block_boundary(self) -> None:
        blocks = [live_cache.Block(10, 10, 0, raw_offset=0), live_cache.Block(10, 10, 0, raw_offset=10)]
        layout = live_cache.Layout(flags=0, blocks=blocks, nodes=[], raw_size=20, raw_offsets=[0, 10])
        self.assertEqual(live_cache.locate_raw_span(layout, 8, 5), [(0, 8, 2), (1, 0, 3)])
        with self.assertRaises(ToolError):
            live_cache.locate_raw_span(layout, 18, 5)

    def test_event_text_to_local(self) -> None:
        china = timezone(timedelta(hours=8))
        self.assertEqual(live_cache.event_text_to_local("2027/1/2 12:00:00", china), "2027/01/02 11:00:00")


if __name__ == "__main__":
    unittest.main()
