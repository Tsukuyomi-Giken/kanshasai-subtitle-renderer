import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Optional
from unittest import mock

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer.subtitles import system_font  # noqa: E402
from kanshasai_subtitle_renderer.subtitles.system_font import SystemFont, find_system_font  # noqa: E402

INSTALLED = {
    "Segoe UI Bold (TrueType)": "segoeuib.ttf",
    "Segoe UI (TrueType)": "segoeui.ttf",
    "Microsoft YaHei Bold & Microsoft YaHei UI Bold (TrueType)": "msyhbd.ttc",
    "Microsoft YaHei & Microsoft YaHei UI (TrueType)": "msyh.ttc",
    "Yu Gothic Bold & Yu Gothic UI Semibold & Yu Gothic UI Bold (TrueType)": "YuGothB.ttc",
    "Yu Gothic Medium & Yu Gothic UI Regular (TrueType)": "YuGothM.ttc",
    "Yu Gothic Light & Yu Gothic UI Light (TrueType)": "YuGothL.ttc",
    "Yu Gothic Regular & Yu Gothic UI Semilight (TrueType)": "YuGothR.ttc",
    "Microsoft JhengHei Light & Microsoft JhengHei UI Light (TrueType)": "msjhl.ttc",
    "Microsoft JhengHei & Microsoft JhengHei UI (TrueType)": "msjh.ttc",
    "Meiryo Bold & Meiryo Bold Italic & Meiryo UI Bold & Meiryo UI Bold Italic (TrueType)": "meiryob.ttc",
    "Meiryo & Meiryo Italic & Meiryo UI & Meiryo UI Italic (TrueType)": "meiryo.ttc",
    "Malgun Gothic SemiLight (TrueType)": "malgunsl.ttf",
    "Malgun Gothic (TrueType)": "malgun.ttf",
    "MS Sans Serif 8,10,12,14,18,24": "sserife.fon",
    "Missing (TrueType)": "missing.ttf",
}


class SystemFontTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.windows = Path(temp.name)
        self.fonts = self.windows / "Fonts"
        self.fonts.mkdir()
        for file_name in INSTALLED.values():
            if file_name != "missing.ttf":
                (self.fonts / file_name).write_bytes(b"font")

    def find(self, name: str, installed: Optional[dict[str, str]] = None) -> Optional[SystemFont]:
        with (
            mock.patch.dict(os.environ, {"SystemRoot": str(self.windows)}),
            mock.patch.object(system_font, "_message_font_name", return_value=name),
            mock.patch.object(system_font, "_installed_fonts", return_value=installed or INSTALLED),
        ):
            return find_system_font()

    def test_the_regular_file_of_a_cjk_message_font_is_found(self) -> None:
        for name, file_name in (
            ("Microsoft YaHei", "msyh.ttc"),
            ("Microsoft YaHei UI", "msyh.ttc"),
            ("Microsoft JhengHei", "msjh.ttc"),
            ("Microsoft JhengHei UI", "msjh.ttc"),
            ("Yu Gothic", "YuGothR.ttc"),
            ("yu gothic ui", "YuGothM.ttc"),
            ("Meiryo", "meiryo.ttc"),
            ("Meiryo UI", "meiryo.ttc"),
            ("Malgun Gothic", "malgun.ttf"),
        ):
            with self.subTest(name=name):
                self.assertEqual(self.find(name), SystemFont(name, self.fonts / file_name))

    def test_other_message_fonts_give_way_to_a_font_with_chinese_and_japanese(self) -> None:
        yahei = SystemFont("Microsoft YaHei", self.fonts / "msyh.ttc")
        self.assertEqual(self.find("Segoe UI"), yahei)
        without_yahei = {title: name for title, name in INSTALLED.items() if "YaHei" not in title}
        self.assertEqual(self.find("Segoe UI", without_yahei), SystemFont("Segoe UI", self.fonts / "segoeui.ttf"))
        without_yu = {title: name for title, name in INSTALLED.items() if "Yu Gothic" not in title}
        self.assertEqual(self.find("Yu Gothic UI", without_yu), yahei)
        (self.fonts / "msyh.ttc").unlink()
        self.assertEqual(self.find("Segoe UI"), SystemFont("Segoe UI", self.fonts / "segoeui.ttf"))

    def test_a_full_path_in_the_list_is_used_as_it_is(self) -> None:
        path = self.windows / "own.otf"
        path.write_bytes(b"font")
        self.assertEqual(self.find("Own", {"Own (OpenType)": str(path)}), SystemFont("Own", path))

    def test_no_usable_file_means_no_system_font(self) -> None:
        installed = {title: name for title, name in INSTALLED.items() if "YaHei" not in title}
        for name in ("Unknown", "Missing", "MS Sans Serif 8,10,12,14,18,24"):
            with self.subTest(name=name):
                self.assertIsNone(self.find(name, installed))

    def test_failed_windows_calls_mean_no_system_font(self) -> None:
        for function in ("_message_font_name", "_installed_fonts"):
            with (
                self.subTest(function=function),
                mock.patch.object(system_font, "_message_font_name", return_value="Segoe UI"),
                mock.patch.object(system_font, function, side_effect=OSError("failed")),
            ):
                self.assertIsNone(find_system_font())

    @unittest.skipIf(os.name == "nt", "other systems only")
    def test_other_systems_have_no_system_font(self) -> None:
        self.assertIsNone(find_system_font())

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_windows_has_a_system_font(self) -> None:
        self.assertIsNotNone(find_system_font())


if __name__ == "__main__":
    unittest.main()
