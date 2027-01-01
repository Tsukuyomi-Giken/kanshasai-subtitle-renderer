import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional, cast
from unittest import mock

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer.specs import BROADCAST_SHOW_START_SECONDS, LIVE_EVENT_DURATION_SECONDS  # noqa: E402
from kanshasai_subtitle_renderer.subtitles import formats, packs  # noqa: E402
from kanshasai_subtitle_renderer.subtitles.formats import FORMATS, AssTrack, SubtitleError, inspect_ass  # noqa: E402
from kanshasai_subtitle_renderer.subtitles.packs import PackLibrary, detect_time_base, load_pack  # noqa: E402
from tests.font_files import font_bytes, name_record  # noqa: E402

SCRIPT = """[Script Info]
[V4+ Styles]
Style: CN,Example
Style: JP,Example
Style: Title,Example
[Events]
Dialogue: 0,0:00:01.00,0:00:02.00,CN,,0,0,0,,甲
Dialogue: 0,0:00:01.00,0:00:02.00,JP,,0,0,0,,乙
Dialogue: 0,0:00:01.00,0:00:02.00,Title,,0,0,0,,丙
"""
MANIFEST = {"title": "示例字幕", "language": "zh-CN", "file": "show.ass"}


def script_at(*seconds: int) -> str:
    """返回一份 ASS 字幕，在每个指定的秒数各有一条。"""
    times = [f"{second // 3600}:{second // 60 % 60:02}:{second % 60:02}.50" for second in seconds]
    return SCRIPT + "".join(f"Dialogue: 0,{time},{time},CN,,0,0,0,,字\n" for time in times)


class PlainTextFormat:
    """代表以后增加的字幕格式。"""

    name = "plain"
    suffixes = (".plain",)
    has_styles = True

    def to_ass(self, data: bytes) -> AssTrack:
        text = data.decode("utf-8").strip()
        return inspect_ass(SCRIPT.replace("甲", text).encode("utf-8"))


class PackTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "subtitles"

    def write_pack(self, name: str = "pack", script: str = SCRIPT, **changes: Any) -> Path:
        folder = self.root / name
        folder.mkdir(parents=True)
        (folder / "show.ass").write_bytes(script.encode("utf-8"))
        self.write_manifest(folder, {**MANIFEST, **changes})
        return folder

    def write_files(self, folder: Path, *names: str) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        for name in names:
            # Windows 写文本时会把换行改成 \r\n，而这里要逐字节比较。
            (folder / name).write_bytes(SCRIPT.encode("utf-8"))
        return folder

    @staticmethod
    def write_manifest(folder: Path, manifest: object) -> None:
        (folder / packs.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")

    def assert_rejected(self, folder: Path, message: str = "") -> None:
        with self.assertRaisesRegex(SubtitleError, message):
            load_pack(folder)

    def try_link(self, link: Path, target: Path) -> None:
        try:
            link.symlink_to(target, target_is_directory=target.is_dir())
        except (OSError, NotImplementedError):
            self.skipTest("symbolic links are not available")


class ManifestTest(PackTestCase):
    def test_minimal_pack_uses_defaults(self) -> None:
        pack = load_pack(self.write_pack())
        self.assertEqual(
            (pack.id, pack.title, pack.language, pack.file.name), ("pack", "示例字幕", "zh-CN", "show.ass")
        )
        self.assertEqual((pack.author, pack.license, pack.fonts, pack.time_base), (None, None, (), None))
        self.assertEqual((pack.format.name, pack.languages), ("ass", ("zh-CN",)))

    def test_all_fields_are_read(self) -> None:
        folder = self.write_pack(
            author="某人",
            license="CC BY 4.0",
            format="ass",
            fonts=["Example.TTF", "b.woff2"],
            styles={"zh-CN": ["CN"], "ja": ["JP"]},
            time_base=1792.36,
        )
        (folder / "Example.TTF").write_bytes(b"font")
        (folder / "b.woff2").write_bytes(b"other")
        pack = load_pack(folder)
        self.assertEqual((pack.author, pack.license, pack.time_base), ("某人", "CC BY 4.0", 1792.36))
        self.assertEqual([(font.name, font.size) for font in pack.fonts], [("Example.TTF", 4), ("b.woff2", 5)])
        self.assertEqual(pack.languages, ("zh-CN", "ja"))

    def test_language_may_be_unknown_unless_styles_need_it(self) -> None:
        folder = self.write_pack()
        for value in (None, " "):
            with self.subTest(value=value):
                self.write_manifest(folder, {**MANIFEST, "language": value})
                pack = load_pack(folder)
                self.assertEqual((pack.language, pack.languages), (None, ()))
        self.write_manifest(folder, {**MANIFEST, "language": None, "styles": {"ja": ["JP"]}})
        self.assert_rejected(folder, "要写 language")

    def test_blank_license_is_shown_as_missing(self) -> None:
        self.assertIsNone(load_pack(self.write_pack(license="  ")).license)

    def test_invalid_fields_are_rejected(self) -> None:
        folder = self.write_pack()
        invalid: list[dict[str, Any]] = [
            {"title": None},
            {"title": " "},
            {"title": 1},
            {"title": "x" * 201},
            {"title": "a\nb"},
            {"title": "\ud800"},
            {"language": 1},
            {"language": "中文"},
            {"language": "zh_CN"},
            {"language": "zh-CN\n"},
            {"author": []},
            {"license": {}},
            {"file": None},
            {"file": ["show.ass"]},
            {"file": "show.txt"},
            {"file": "missing.ass"},
            {"format": "srt"},
            {"fonts": "a.ttf"},
            {"fonts": [1]},
            {"fonts": ["show.ass"]},
            {"fonts": ["missing.ttf"]},
            {"fonts": ["a.ttf"] * (packs.MAX_FONTS + 1)},
            {"styles": ["CN"]},
            {"styles": {}},
            {"styles": {"ja": ["JP"]}},
            {"styles": {"zh-CN": []}},
            {"styles": {"zh-CN": "CN"}},
            {"styles": {"zh-CN": [1]}},
            {"styles": {"zh-CN": ["CN"], "??": ["JP"]}},
            {"time_base": "1792.36"},
            {"time_base": True},
            {"time_base": float("nan")},
            {"time_base": float("inf")},
            {"time_base": 10**400},
            {"timebase": 1792.36},
        ]
        for changes in invalid:
            with self.subTest(changes=repr(changes)[:60]):
                self.write_manifest(folder, {**MANIFEST, **changes})
                self.assert_rejected(folder)

    def test_unreadable_manifests_are_rejected(self) -> None:
        folder = self.write_pack()
        path = folder / packs.MANIFEST_NAME
        for data in (b"", b"{", b"[]", b"null", b"\xff\xfe{}", b"[" * 60000):
            with self.subTest(data=data[:4]):
                path.write_bytes(data)
                self.assert_rejected(folder, "subtitles.json")
        path.write_bytes(b" " * (packs.MAX_MANIFEST_BYTES + 1))
        self.assert_rejected(folder, "太大")
        path.unlink()
        path.mkdir()
        self.assert_rejected(folder, "subtitles.json 不是普通文件")

    def test_manifest_with_other_capital_letters_is_not_ignored(self) -> None:
        folder = self.write_pack()
        (folder / packs.MANIFEST_NAME).rename(folder / "Subtitles.JSON")
        self.assert_rejected(folder, "找不到 subtitles.json")

    def test_manifest_may_start_with_a_bom(self) -> None:
        folder = self.write_pack()
        (folder / packs.MANIFEST_NAME).write_text(json.dumps(MANIFEST), encoding="utf-8-sig")
        self.assertEqual(load_pack(folder).title, "示例字幕")


class AutomaticPackTest(PackTestCase):
    def test_subtitle_file_is_a_pack(self) -> None:
        self.write_files(self.root, "感谢祭 v1.2.ASS", "title.ttf")
        pack = load_pack(self.root / "感谢祭 v1.2.ASS")
        self.assertEqual((pack.id, pack.title, pack.file.name), ("感谢祭 v1.2.ASS", "感谢祭 v1.2", "感谢祭 v1.2.ASS"))
        self.assertEqual((pack.folder, pack.format.name, pack.time_base), (self.root, "ass", None))
        self.assertEqual((pack.author, pack.license, pack.language), (None, None, None))
        self.assertEqual((pack.fonts, pack.styles, pack.languages), ((), {}, ()))

    def test_folder_with_one_subtitle_file_is_a_pack(self) -> None:
        folder = self.write_files(
            self.root / "示例", "Show.ASS", "b.TTF", "A.otf", "readme.txt", "._Show.ass", "._b.ttf"
        )
        pack = load_pack(folder)
        self.assertEqual((pack.id, pack.title, pack.file.name), ("示例", "示例", "Show.ASS"))
        self.assertEqual([font.name for font in pack.fonts], ["A.otf", "b.TTF"])
        self.assertEqual((pack.languages, pack.time_base), ((), None))

    def test_folder_needs_exactly_one_subtitle_file(self) -> None:
        self.assert_rejected(self.write_files(self.root / "empty"), "没有字幕文件")
        self.assert_rejected(self.write_files(self.root / "fonts", "a.ttf"), "没有字幕文件")
        self.assert_rejected(self.write_files(self.root / "two", "a.ass", "b.ass"), "多个字幕文件.*subtitles.json")

    def test_fonts_of_a_folder_keep_the_limits(self) -> None:
        folder = self.write_files(self.root / "pack", "show.ass", "a.ttf", "b.ttf")
        with mock.patch.object(packs, "MAX_FONTS", 1):
            self.assert_rejected(folder, "字体太多，最多 1 个")
        with mock.patch.object(packs, "MAX_FONT_BYTES", 10):
            self.assert_rejected(folder, "a.ttf 太大")

    def test_unsafe_names_on_disk_are_rejected(self) -> None:
        for name in ("aux.ass", " show.ass"):
            with self.subTest(name=name):
                try:
                    folder = self.write_files(self.root / f"with {name}", name)
                    self.write_files(self.root, name)
                except OSError:
                    self.skipTest("the system does not allow this name")
                self.assert_rejected(self.root / name, "请改名")
                self.assert_rejected(folder, "请改名")

    def test_a_file_that_becomes_a_link_after_the_check_is_not_read(self) -> None:
        outside = self.write_files(Path(self.temp.name), "outside.ass") / "outside.ass"
        folder = self.write_files(self.root, "show.ass")
        checked = os.lstat(folder / "show.ass")
        (folder / "show.ass").unlink()
        self.try_link(folder / "show.ass", outside)
        with (
            mock.patch.object(packs.os, "lstat", return_value=checked),
            self.assertRaisesRegex(SubtitleError, "不是普通文件"),
        ):
            packs._read_file(folder, "show.ass", 1000)

    def test_file_size_limit(self) -> None:
        self.write_files(self.root, "show.ass")
        with mock.patch.object(packs, "MAX_TRACK_BYTES", 10):
            self.assert_rejected(self.root / "show.ass", "show.ass 太大")

    def test_links_are_rejected(self) -> None:
        outside = self.write_files(Path(self.temp.name), "outside.ass") / "outside.ass"
        folder = self.write_files(self.root / "pack")
        for link in (self.root / "link.ass", folder / "link.ass"):
            self.try_link(link, outside)
        self.assert_rejected(self.root / "link.ass", "链接")
        self.assert_rejected(folder, "不是普通文件")


class TimeBaseTest(unittest.TestCase):
    def test_the_window_with_more_seconds_wins(self) -> None:
        show = range(0, int(LIVE_EVENT_DURATION_SECONDS), 10)
        broadcast = [second + 1792 for second in show]
        self.assertEqual(detect_time_base(show), 0.0)
        self.assertEqual(detect_time_base(broadcast), BROADCAST_SHOW_START_SECONDS)
        # 开头的制作信息和开演前的几条字幕不影响判断。
        self.assertEqual(detect_time_base([0, 1, 1750, *broadcast]), BROADCAST_SHOW_START_SECONDS)

    def test_the_first_songs_of_the_broadcast_are_recognized(self) -> None:
        first_songs = range(2010, 3300)
        for seconds in (first_songs, [0, *first_songs], [0, 1, 1750, *first_songs]):
            with self.subTest(start=seconds[0]):
                self.assertEqual(detect_time_base(seconds), BROADCAST_SHOW_START_SECONDS)

    def test_talk_before_the_broadcast_show_does_not_count(self) -> None:
        for before, during in ((3, 4), (3, 5), (2, 6)):
            seconds = [*range(0, 1790, before), *range(1795, 5130, during)]
            with self.subTest(before=before, during=during):
                self.assertEqual(detect_time_base(seconds), BROADCAST_SHOW_START_SECONDS)

    def test_the_first_songs_of_the_show_are_recognized(self) -> None:
        for seconds in ((5, 10), range(218, 900)):
            with self.subTest(seconds=seconds):
                self.assertEqual(detect_time_base(seconds), 0.0)


class PackBoundaryTest(PackTestCase):
    def test_unsafe_file_names(self) -> None:
        for name in (
            "",
            ".",
            "..",
            "../a.ass",
            "sub/a.ass",
            "sub\\a.ass",
            "/etc/a.ass",
            "C:\\a.ass",
            "C:a.ass",
            "\\\\server\\share\\a.ass",
            "a.ass:stream",
            "a.ass::$DATA",
            "a.ass ",
            " a.ass",
            "a.ass.",
            "NUL.ass",
            "con",
            "Com1.x.ass",
            "lpt¹.ass",
            "aux .ass",
            "CONIN$",
            "a?.ass",
            "a\0.ass",
            "a\n.ass",
            "\udcff.ass",
            "x" * 201,
        ):
            with self.subTest(name=name[:20]):
                self.assertFalse(packs.is_safe_name(name))
        for name in ("show.ass", "字幕 1.ass", "console.ass", "com10.ass", "a..b.ass", "SHOW~1.ASS"):
            with self.subTest(name=name):
                self.assertTrue(packs.is_safe_name(name))

    def test_manifest_cannot_name_files_outside_the_pack(self) -> None:
        folder = self.write_pack()
        self.write_pack("other")
        outside = Path(self.temp.name) / "outside.ass"
        outside.write_text(SCRIPT, encoding="utf-8")
        for name in ("../other/show.ass", "..\\other\\show.ass", str(outside), "show.ass::$DATA", "NUL.ass"):
            with self.subTest(name=name):
                self.write_manifest(folder, {**MANIFEST, "file": name})
                self.assert_rejected(folder, "不能带文件夹")

    def test_file_name_must_match_the_name_on_disk(self) -> None:
        folder = self.write_pack(file="Show.ass")
        self.assert_rejected(folder, "大小写要完全一致")

    def test_links_and_folders_are_not_files(self) -> None:
        folder = self.write_pack(file="link.ass")
        outside = Path(self.temp.name) / "outside.ass"
        outside.write_text(SCRIPT, encoding="utf-8")
        (folder / "link.ass").mkdir()
        self.assert_rejected(folder, "不是普通文件")
        (folder / "link.ass").rmdir()
        self.try_link(folder / "link.ass", outside)
        self.assert_rejected(folder, "不是普通文件")

    def test_linked_pack_folder_is_reported(self) -> None:
        real = Path(self.temp.name) / "real"
        self.write_pack().rename(real)
        self.try_link(self.root / "linked", real)
        library = PackLibrary(self.root)
        entries = library.entries(library.names())
        self.assertEqual([(entry.id, entry.pack) for entry in entries], [("linked", None)])
        self.assertIn("链接", entries[0].error or "")

    def test_junction_is_a_link_and_a_cloud_placeholder_is_not(self) -> None:
        def info(tag: int) -> os.stat_result:
            return cast(os.stat_result, SimpleNamespace(st_mode=stat.S_IFDIR | 0o777, st_reparse_tag=tag))

        self.assertTrue(packs.is_link(info(0xA0000003)))
        self.assertFalse(packs.is_link(info(0x9000001A)))
        self.assertFalse(packs.is_link(info(0)))

    @unittest.skipUnless(sys.platform == "win32", "junctions exist only on Windows")
    def test_real_junction_is_rejected(self) -> None:
        import _winapi

        real = Path(self.temp.name) / "real"
        self.write_pack().rename(real)
        cast(Any, _winapi).CreateJunction(str(real), str(self.root / "linked"))
        library = PackLibrary(self.root)
        self.assertEqual(library.names(), ["linked"])
        self.assert_rejected(self.root / "linked", "链接")

    def test_size_limits(self) -> None:
        folder = self.write_pack(fonts=["a.ttf"])
        (folder / "a.ttf").write_bytes(b"x" * 11)
        with mock.patch.object(packs, "MAX_FONT_BYTES", 10):
            self.assert_rejected(folder, "a.ttf 太大")
        with mock.patch.object(packs, "MAX_TRACK_BYTES", 10):
            self.assert_rejected(folder, "show.ass 太大")
        with self.assertRaisesRegex(SubtitleError, "太大"):
            packs._read_file(folder, "a.ttf", 10)


class PackLibraryTest(PackTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.library = PackLibrary(self.root)

    def entry(self, name: str) -> packs.PackEntry:
        return self.library.entries([name])[0]

    def test_no_folder_and_empty_folder_mean_no_packs(self) -> None:
        self.assertEqual(self.library.names(), [])
        self.write_files(self.root, "readme.txt", "show.sub", "title.ttf", packs.MANIFEST_NAME, ".hidden.ass")
        (self.root / ".hidden").mkdir()
        self.assertEqual(self.library.names(), [])
        for name in ("pack", "readme.txt", ".hidden.ass"):
            with self.subTest(name=name), self.assertRaises(SubtitleError) as caught:
                self.library.pack(name)
            self.assertEqual(caught.exception.status, 404)

    def test_files_and_folders_are_listed_together(self) -> None:
        self.write_pack("b")
        self.write_files(self.root, "C.ass", "a.ASS")
        self.assertEqual(self.library.names(), ["a.ASS", "b", "C.ass"])
        entries = self.library.entries(self.library.names())
        self.assertEqual([entry.id for entry in entries if entry.info is not None], ["a.ASS", "b", "C.ass"])
        self.assertEqual(self.library.track(self.library.pack("C.ass")), SCRIPT.encode("utf-8"))

    def test_only_names_on_disk_are_found(self) -> None:
        self.write_files(self.root / "pack", "inner.ass")
        self.write_files(self.root, "show.ass")
        outside = self.write_files(Path(self.temp.name), "outside.ass") / "outside.ass"
        for name in (
            "Show.ass",
            "../outside.ass",
            "..\\outside.ass",
            str(outside),
            "pack/inner.ass",
            "show.ass::$DATA",
        ):
            with self.subTest(name=name), self.assertRaises(SubtitleError) as caught:
                self.library.pack(name)
            self.assertEqual(caught.exception.status, 404)

    def test_time_base_is_detected_unless_the_manifest_gives_it(self) -> None:
        broadcast = script_at(2000, 4000, 5000)
        self.write_pack("a-detected", script=broadcast)
        self.write_pack("b-given", script=broadcast, time_base=0)
        self.write_pack("c-show", script=script_at(100, 2000))
        (self.root / "d.ass").write_text(broadcast, encoding="utf-8")
        (self.root / "e.ass").write_text("", encoding="utf-8")
        for _ in range(2):
            entries = self.library.entries(self.library.names())
            self.assertEqual(
                [entry.time_base for entry in entries if entry.error is None],
                [BROADCAST_SHOW_START_SECONDS, 0.0, 0.0, BROADCAST_SHOW_START_SECONDS],
            )

    def test_broken_packs_do_not_hide_the_others(self) -> None:
        self.write_pack("b-good")
        self.write_pack("a-no-events", script="[Script Info]\n")
        self.write_pack("c-surrogate", **{"\udc80": 1})
        self.write_pack("d-unknown-style", styles={"zh-CN": ["Missing"]})
        (self.root / "e-empty").mkdir()
        entries = self.library.entries(self.library.names())
        self.assertEqual(
            [entry.id for entry in entries], ["a-no-events", "b-good", "c-surrogate", "d-unknown-style", "e-empty"]
        )
        self.assertEqual([entry.id for entry in entries if entry.error is None], ["b-good"])
        json.dumps([entry.error for entry in entries], ensure_ascii=False).encode("utf-8")

    def test_unexpected_errors_stay_inside_one_pack(self) -> None:
        self.write_pack("a")
        self.write_pack("b")
        real = packs.load_pack

        def fail_first(folder: Path, formats: Any) -> packs.Pack:
            if folder.name == "a":
                raise PermissionError(13, "Permission denied", str(folder))
            return real(folder, formats)

        with mock.patch.object(packs, "load_pack", fail_first):
            first, second = self.library.entries(["a", "b"])
        self.assertEqual(first.error, "无法读取字幕包：权限不足。")
        self.assertIsNone(second.error)

    def test_track_is_parsed_once_until_the_file_changes(self) -> None:
        folder = self.write_pack()
        with mock.patch.object(FORMATS[0], "to_ass", wraps=FORMATS[0].to_ass) as to_ass:
            for _ in range(3):
                self.assertIsNone(self.entry("pack").error)
                self.assertEqual(self.library.track(self.library.pack("pack")), SCRIPT.encode("utf-8"))
            self.assertEqual(to_ass.call_count, 1)
            (folder / "show.ass").write_bytes((SCRIPT + "; 改动\n").encode("utf-8"))
            self.assertIn("改动".encode(), self.library.track(self.library.pack("pack")))
            self.assertEqual(to_ass.call_count, 2)

    def test_known_file_is_not_read_again(self) -> None:
        self.write_files(self.root, "show.ass")
        first = self.entry("show.ass")
        self.assertIsNone(first.error)
        with mock.patch.object(packs, "_read_file", side_effect=AssertionError):
            self.assertEqual(self.entry("show.ass"), first)

    def test_broken_track_is_parsed_once_but_read_errors_are_retried(self) -> None:
        self.write_pack("broken", script="[Script Info]\n")
        with mock.patch.object(FORMATS[0], "to_ass", wraps=FORMATS[0].to_ass) as to_ass:
            self.assertEqual(self.entry("broken"), self.entry("broken"))
            self.assertEqual(to_ass.call_count, 1)
        self.write_pack("busy")
        real = packs._read_file

        def busy(folder: Path, name: str, limit: int) -> bytes:
            if name.endswith(".ass"):
                raise SubtitleError("文件被占用")
            return real(folder, name, limit)

        with mock.patch.object(packs, "_read_file", busy):
            self.assertEqual(self.entry("busy").error, "文件被占用")
        self.assertIsNone(self.entry("busy").error)

    def test_known_packs_do_not_wait_for_a_file_that_is_being_read(self) -> None:
        self.write_pack("known")
        self.write_pack("slow", styles={"zh-CN": ["CN"], "ja": ["JP"]})
        known = self.entry("known")

        def answers(function: Any) -> Any:
            """返回替换用的函数：执行 ``function`` 之前，先从另一个线程询问已经读过的字幕。"""

            def run(*args: Any) -> Any:
                thread = threading.Thread(target=lambda: found.append(self.entry("known")), daemon=True)
                thread.start()
                # 正常时马上结束。只有询问被挡住时才会等满这个时间。
                thread.join(10)
                return function(*args)

            return run

        for name, target, action in (
            ("parse", mock.patch.object(FORMATS[0], "to_ass", answers(FORMATS[0].to_ass)), lambda: self.entry("slow")),
            (
                "filter",
                mock.patch.object(packs, "without_styles", answers(packs.without_styles)),
                lambda: self.library.track(self.library.pack("slow"), "ja"),
            ),
        ):
            found: list[packs.PackEntry] = []
            with self.subTest(name=name), target:
                action()
                self.assertEqual(found, [known])

    def test_a_file_with_too_many_lines_is_listed_with_the_reason(self) -> None:
        self.write_files(self.root, "a.ass", "b.ass")
        with mock.patch.object(formats, "MAX_LINES", 5):
            entry = self.entry("a.ass")
        self.assertIsNone(entry.pack)
        self.assertIn("行数太多", entry.error or "")
        self.assertIsNone(self.entry("b.ass").error)

    def test_few_tracks_stay_in_memory(self) -> None:
        for name in ("a", "b", "c"):
            self.write_pack(name)
        self.library.entries(["a", "b", "c"])
        self.assertEqual([key[0] for key in self.library._tracks], ["b", "c"])

    def test_language_filter_keeps_shared_styles(self) -> None:
        self.write_pack(styles={"zh-CN": ["CN"], "ja": ["JP"]})
        pack = self.library.pack("pack")

        def shown(language: Optional[str]) -> str:
            text = self.library.track(pack, language).decode("utf-8")
            return "".join(character for character in "甲乙丙" if character in text)

        for _ in range(2):
            self.assertEqual((shown(None), shown("zh-CN"), shown("ja")), ("甲乙丙", "甲丙", "乙丙"))
        with self.assertRaises(SubtitleError) as caught:
            self.library.track(pack, "en")
        self.assertEqual(caught.exception.status, 404)

    def test_language_filter_follows_the_manifest(self) -> None:
        folder = self.write_pack(styles={"zh-CN": ["CN", "Title"], "ja": ["JP"]})
        self.assertNotIn("丙".encode(), self.library.track(self.library.pack("pack"), "ja"))
        self.write_manifest(folder, {**MANIFEST, "styles": {"zh-CN": ["CN", "Title"], "ja": ["JP", "Title"]}})
        self.assertIn("丙".encode(), self.library.track(self.library.pack("pack"), "ja"))

    def test_pack_without_filter_accepts_its_own_language(self) -> None:
        self.write_pack()
        self.assertEqual(self.library.track(self.library.pack("pack"), "zh-CN"), SCRIPT.encode("utf-8"))

    def test_srt_and_vtt_follow_the_same_rules_as_ass(self) -> None:
        def cues(first: int) -> str:
            times = [
                f"{second // 3600:02}:{second // 60 % 60:02}:{second % 60:02}"
                for second in range(first, first + 90, 30)
            ]
            return "".join(f"{time}.000 --> {time}.900\n字\n\n" for time in times)

        self.root.mkdir()
        (self.root / "show.srt").write_text(cues(5), encoding="utf-8")
        (self.root / "video.vtt").write_text("WEBVTT\n\n" + cues(2000), encoding="utf-8")
        (self.root / "wrong.vtt").write_text(cues(5), encoding="utf-8")
        for name, manifest in (
            ("folder", None),
            ("manifest", {"format": "srt", "time_base": 7, "styles": {"ja": ["Default"]}}),
        ):
            folder = self.root / name
            folder.mkdir()
            (folder / "live.srt").write_text(cues(5), encoding="utf-8")
            if manifest is not None:
                self.write_manifest(folder, {"title": "x", "language": "ja", "file": "live.srt", **manifest})
        entries = {entry.id: entry for entry in self.library.entries(self.library.names())}
        self.assertEqual(
            {name: entry.time_base for name, entry in entries.items() if entry.pack},
            {"show.srt": 0.0, "video.vtt": BROADCAST_SHOW_START_SECONDS, "folder": 0.0, "manifest": 7.0},
        )
        self.assertIn("WEBVTT", entries["wrong.vtt"].error or "")

    def test_the_first_font_draws_a_format_without_styles(self) -> None:
        def track(name: str) -> str:
            return self.library.track(self.library.pack(name)).decode("utf-8")

        cue = "00:00:01.000 --> 00:00:02.000\n一,sans-serif,二\n"
        for name, text in (("live.srt", cue), ("live.vtt", "WEBVTT\n\n" + cue), ("live.ass", SCRIPT)):
            folder = self.root / name.replace(".", "-")
            folder.mkdir(parents=True)
            (folder / name).write_text(text, encoding="utf-8")
            original = track(folder.name)
            (folder / "b.ttf").write_bytes(font_bytes(name_record("Second")))
            (folder / "a.woff2").write_bytes(b"wOF2")
            with self.subTest(name=name):
                self.assertEqual(track(folder.name), original)
                # 换了字体、没换字幕文件，也要用新的名称。
                (folder / "a.ttf").write_bytes(font_bytes(name_record("見本 Font")))
                styled = original.replace("Style: Default,sans-serif,", "Style: Default,見本 Font,")
                self.assertEqual(track(folder.name), styled)
                self.assertEqual(styled != original, name != "live.ass")

    def test_ssa_styles_can_be_filtered(self) -> None:
        folder = self.root / "pack"
        folder.mkdir(parents=True)
        (folder / "live.ssa").write_bytes(SCRIPT.replace("[V4+ Styles]", "[V4 Styles]").encode("utf-8"))
        styles = {"zh-CN": ["CN"], "ja": ["JP"]}
        self.write_manifest(folder, {**MANIFEST, "file": "live.ssa", "styles": styles})
        track = self.library.track(self.library.pack("pack"), "ja").decode("utf-8")
        self.assertEqual(("甲" in track, "乙" in track, "丙" in track), (False, True, True))

    def test_font_is_read_by_index(self) -> None:
        folder = self.write_pack(fonts=["a.otf"])
        (folder / "a.otf").write_bytes(b"font")
        pack = self.library.pack("pack")
        self.assertEqual(self.library.font(pack, 0), (b"font", "font/otf"))
        with self.assertRaises(SubtitleError):
            self.library.font(pack, 1)

    def test_a_new_format_needs_only_its_adapter(self) -> None:
        folder = self.write_pack(file="show.plain")
        (folder / "show.plain").write_text("一行字", encoding="utf-8")
        self.assertIn("不支持", self.entry("pack").error or "")
        library = PackLibrary(self.root, (*FORMATS, PlainTextFormat()))
        entry = library.entries(["pack"])[0]
        assert entry.pack is not None and entry.info is not None
        self.assertEqual((entry.pack.format.name, entry.info.event_count), ("plain", 3))
        self.assertIn("一行字".encode(), library.track(entry.pack))


if __name__ == "__main__":
    unittest.main()
