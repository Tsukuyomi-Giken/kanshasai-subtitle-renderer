"""导入字幕：复制哪些文件，以及失败时不改动任何文件。"""

from __future__ import annotations

import itertools
import json
import os
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Optional
from unittest import mock

from kanshasai_subtitle_renderer.subtitles import importer, packs
from kanshasai_subtitle_renderer.subtitles.formats import SubtitleError
from kanshasai_subtitle_renderer.subtitles.importer import import_subtitles
from kanshasai_subtitle_renderer.subtitles.packs import MAX_FONTS, MAX_PACKS, PackLibrary

ASS = "[Script Info]\n[V4+ Styles]\nStyle: CN,Example\n[Events]\nDialogue: 0,0:00:01.00,0:00:02.00,CN,,0,0,0,,甲\n"
SRT = "1\n00:00:01,000 --> 00:00:02,000\n乙\n"


class ImportTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # macOS 的临时文件夹经过一个链接。
        self.base = Path(temp.name).resolve()
        self.source = self.base / "下载"
        self.source.mkdir()
        self.library = PackLibrary(self.base / "subtitles")

    def write(self, name: str, text: str = ASS) -> Path:
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def files(self, folder: Optional[Path] = None) -> dict[str, str]:
        """返回一个文件夹里的全部文件和内容。"""
        root = folder or self.library.root
        return {
            path.relative_to(root).as_posix(): path.read_bytes().decode("utf-8")
            for path in sorted(root.rglob("*"))
            if path.is_file()
        }

    def run_import(self, path: Path) -> list[str]:
        """导入，并确认原来的文件没有变，也没有留下临时文件夹。"""
        before = self.files(self.source)
        try:
            return import_subtitles(str(path), self.library)
        finally:
            self.assertEqual(self.files(self.source), before)
            if self.library.root.exists():
                self.assertEqual([name for name in os.listdir(self.library.root) if name.startswith(".")], [])

    @staticmethod
    def move(result: Callable[..., None] | PermissionError, *paths: Path) -> None:
        if isinstance(result, PermissionError):
            raise result
        result(*paths)

    def assert_refused(self, path: Path, reason: str = "") -> None:
        before = self.files()
        with self.assertRaisesRegex(SubtitleError, reason):
            self.run_import(path)
        self.assertEqual(self.files(), before)

    def test_a_file_is_copied_alone(self) -> None:
        self.write("title.ttf", "font")
        self.write("other.ass")
        self.assertEqual(self.run_import(self.write("live.srt", SRT)), ["live.srt"])
        self.assertEqual(self.files(), {"live.srt": SRT})

    def test_a_copied_path_has_quotes(self) -> None:
        path = self.write("live.ass")
        self.assertEqual(import_subtitles(f' "{path}" ', self.library), ["live.ass"])

    def test_a_folder_with_a_manifest_brings_only_the_files_it_names(self) -> None:
        manifest = json.dumps({"title": "示例", "file": "b.ass", "fonts": ["b.ttf"], "time_base": 5})
        for name, text in {
            "pack/subtitles.json": manifest,
            "pack/a.ass": ASS,
            "pack/b.ass": ASS,
            "pack/a.ttf": "a",
            "pack/b.ttf": "b",
        }.items():
            self.write(name, text)
        self.assertEqual(self.run_import(self.source / "pack"), ["pack"])
        self.assertEqual(self.files(), {"pack/subtitles.json": manifest, "pack/b.ass": ASS, "pack/b.ttf": "b"})
        self.assertEqual(self.library.entries(["pack"])[0].time_base, 5)

    def test_a_folder_with_one_subtitle_file_brings_its_fonts(self) -> None:
        fonts = {f"pack/title{suffix}": suffix for suffix in (".ttf", ".otf", ".ttc", ".woff2")}
        for name, text in {**fonts, "pack/live.ass": ASS}.items():
            self.write(name, text)
        for name in ("pack/readme.txt", "pack/run.exe", "pack/._live.ass", "pack/more/extra.ass", "pack/more/x.ttf"):
            self.write(name, "x")
        self.assertEqual(self.run_import(self.source / "pack"), ["pack"])
        self.assertEqual(self.files(), {**fonts, "pack/live.ass": ASS})

    def test_a_folder_with_several_subtitle_files_brings_each_one_without_fonts(self) -> None:
        self.write("b.srt", SRT)
        self.write("a.ass")
        self.write("title.ttf", "font")
        self.write("more/c.ass")
        self.assertEqual(self.run_import(self.source), ["a.ass", "b.srt"])
        self.assertEqual(self.files(), {"a.ass": ASS, "b.srt": SRT})

    def test_unusable_files_are_left_out_and_reported(self) -> None:
        self.write("a.ass", "text")
        self.write("b.ass")
        with self.assertLogs(importer.logger, "WARNING") as logs:
            self.assertEqual(self.run_import(self.source), ["b.ass"])
        self.assertEqual(len(logs.output), 1)
        self.assertIn("a.ass", logs.output[0])
        self.assertIn("[Script Info]", logs.output[0])
        self.assertEqual(self.files(), {"b.ass": ASS})

    def test_the_same_name_is_replaced_and_nothing_else_is_touched(self) -> None:
        self.run_import(self.write("live.ass"))
        self.run_import(self.write("other.ass"))
        changed = ASS + "; changed\n"
        self.run_import(self.write("live.ass", changed))
        self.assertEqual(self.files(), {"live.ass": changed, "other.ass": ASS})
        self.write("pack/live.ass")
        self.write("pack/old.ttf", "font")
        self.run_import(self.source / "pack")
        (self.source / "pack" / "old.ttf").unlink()
        self.run_import(self.source / "pack")
        self.assertEqual(self.files(), {"live.ass": changed, "other.ass": ASS, "pack/live.ass": ASS})

    def test_a_subtitle_that_cannot_be_used_does_not_replace_the_old_one(self) -> None:
        self.run_import(self.write("live.ass"))
        with self.assertLogs(importer.logger, "WARNING"):
            self.assert_refused(self.write("live.ass", "text"))

    def test_places_that_cannot_be_imported(self) -> None:
        self.run_import(self.write("live.ass"))
        (self.source / "empty").mkdir()
        self.write("bad/live.ass")
        self.write("bad/subtitles.json", "{")
        self.write("fonts/live.ass")
        for index in range(MAX_FONTS + 1):
            self.write(f"fonts/{index}.ttf", "font")
        self.write("unsafe/subtitles.json", json.dumps({"title": "x", "file": "../live.ass"}))
        for path in (
            self.source / "missing.ass",
            self.source / "empty",
            self.source / "bad",
            self.source / "fonts",
            self.source / "unsafe",
            self.write("note.txt", "x"),
            self.write(".hidden.ass"),
            Path("live.ass"),
            Path("a\0b"),
        ):
            with self.subTest(path=path):
                self.assert_refused(path)

    def test_files_over_the_limit_are_refused(self) -> None:
        self.run_import(self.write("old.ass"))
        with mock.patch.object(packs, "MAX_TRACK_BYTES", 10):
            self.assert_refused(self.write("live.ass"))
        with mock.patch.object(packs, "MAX_FONT_BYTES", 3):
            self.write("pack/live.ass")
            self.write("pack/a.ttf", "font")
            self.assert_refused(self.source / "pack")

    def test_links_are_refused(self) -> None:
        self.run_import(self.write("old.ass"))
        target = self.write("real/live.ass")
        self.write("pack/live.ass")
        links = {"live.ass": target, "folder": target.parent, "pack/a.ttf": self.write("a.ttf", "font")}
        for name, to in links.items():
            try:
                (self.source / name).symlink_to(to, target_is_directory=to.is_dir())
            except (OSError, NotImplementedError):
                self.skipTest("symbolic links are not available")
        for path in (self.source / "live.ass", self.source / "folder", self.source / "pack"):
            with self.subTest(path=path):
                self.assert_refused(path)

    def test_the_number_of_subtitles_stays_within_the_limit(self) -> None:
        for index in range(MAX_PACKS):
            self.write(f"many/{index:03}.ass")
        self.run_import(self.source / "many")
        self.run_import(self.source / "many" / "000.ass")
        self.assert_refused(self.write("one.ass"), "太多")
        self.write("many/more.ass")
        self.assert_refused(self.source / "many", "太多")

    def test_subtitles_that_are_already_in_the_folder_stay_as_they_are(self) -> None:
        root = self.library.root
        (root / "a" / "a").mkdir(parents=True)
        for path in (root / "a" / "live.ass", root / "a" / "a" / "live.ass", root / "b.ass"):
            path.write_text(ASS, encoding="utf-8")
        before = self.files()
        for path, name in ((root / "b.ass", "b.ass"), (root / "a", "a"), (root / "a" / "a", "a")):
            self.assertEqual(self.run_import(path), [name])
            self.assertEqual(self.files(), before)
        self.assert_refused(root)

    def test_a_folder_that_contains_the_subtitles_folder(self) -> None:
        self.run_import(self.write("live.ass"))
        (self.base / "top.ass").write_bytes(ASS.encode("utf-8"))
        self.assertEqual(import_subtitles(str(self.base), self.library), [self.base.name])
        self.assertEqual(self.files(), {"live.ass": ASS, f"{self.base.name}/top.ass": ASS})

    def test_a_failed_move_puts_everything_back(self) -> None:
        for name in ("a.ass", "b.ass"):
            self.run_import(self.write(name))
            self.write(name, ASS + "; changed\n")
        self.write("c.ass")
        real = os.rename
        # 每个同名字幕移动两次，新的移动一次，共 5 次。
        for failing in range(5):
            # 第一次失败后，移回去的都成功。
            moves = itertools.chain(
                itertools.repeat(real, failing), [PermissionError(13, "denied")], itertools.repeat(real)
            )
            with (
                self.subTest(failing=failing),
                mock.patch.object(importer.os, "rename", lambda *paths, moves=moves: self.move(next(moves), *paths)),
            ):
                self.assert_refused(self.source, "权限不足")

    def test_subtitles_that_could_not_be_put_back_are_kept(self) -> None:
        self.run_import(self.write("live.ass"))
        self.write("live.ass", ASS + "; changed\n")
        real = os.rename
        moves = iter(range(100))

        def rename(source: Path, target: Path) -> None:
            if next(moves) > 0:
                raise PermissionError(13, "denied")
            real(source, target)

        with mock.patch.object(importer.os, "rename", rename), self.assertRaises(SubtitleError):
            import_subtitles(str(self.source / "live.ass"), self.library)
        self.assertEqual(list(self.files().values()), [ASS])

    def test_a_full_disk_leaves_nothing_behind(self) -> None:
        self.run_import(self.write("old.ass"))
        with mock.patch.object(Path, "write_bytes", side_effect=OSError(28, "No space left on device")):
            self.assert_refused(self.source / "old.ass", "磁盘空间不足")


if __name__ == "__main__":
    unittest.main()
