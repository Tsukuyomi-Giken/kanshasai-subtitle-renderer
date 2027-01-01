import struct
import sys
import unittest
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer.subtitles.font_name import MAX_FAMILY_LENGTH, font_family  # noqa: E402
from tests.font_files import (  # noqa: E402
    MAC_ENGLISH,
    WINDOWS_ENGLISH,
    WINDOWS_JAPANESE,
    collection_bytes,
    font_bytes,
    name_record,
)


class FontFamilyTest(unittest.TestCase):
    def test_the_windows_english_name_comes_first(self) -> None:
        full_name = name_record("Example Bold", name_id=4)
        mac = name_record("Caf\u00e9", MAC_ENGLISH)
        japanese = name_record("見本　明朝", WINDOWS_JAPANESE)
        english = name_record("Example", WINDOWS_ENGLISH)
        for records, family in (
            ((full_name, mac, japanese, english), "Example"),
            ((full_name, mac, japanese), "見本　明朝"),
            ((full_name, mac), "Caf\u00e9"),
            ((full_name,), None),
        ):
            with self.subTest(family=family):
                self.assertEqual(font_family(font_bytes(*records)), family)

    def test_every_file_type_that_is_not_compressed_is_read(self) -> None:
        self.assertEqual(font_family(font_bytes(name_record("Example"), tag=b"OTTO")), "Example")
        self.assertEqual(font_family(collection_bytes("First", "Second")), "First")
        self.assertIsNone(font_family(font_bytes(name_record("Example"), tag=b"wOF2")[:12] + bytes(64)))

    def test_names_that_would_change_the_script_are_not_used(self) -> None:
        for name in ("a,b", "a\nDialogue: 0", "a\r[Events]", "a\0", "@a", "", "a" * (MAX_FAMILY_LENGTH + 1)):
            with self.subTest(name=name[:10]):
                self.assertIsNone(font_family(font_bytes(name_record(name))))
                japanese = name_record("Other", WINDOWS_JAPANESE)
                self.assertEqual(font_family(font_bytes(name_record(name), japanese)), "Other")

    def test_damaged_files_have_no_name(self) -> None:
        whole = font_bytes(name_record("Example"))
        for length in range(len(whole)):
            self.assertIsNone(font_family(whole[:length]), length)
        self.assertIsNone(font_family(b"ttcf" + struct.pack(">3L", 0x10000, 1, 0xFFFFFFFF)))
        self.assertIsNone(font_family(whole[:4] + b"\xff\xff" + b"\xff" * 200))


if __name__ == "__main__":
    unittest.main()
