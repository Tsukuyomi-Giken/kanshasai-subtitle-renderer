import unittest
from unittest import mock

from kanshasai_subtitle_renderer import elevation


class IsAdminTest(unittest.TestCase):
    def test_windows_answers_whether_the_program_is_elevated(self) -> None:
        library = mock.Mock()
        with (
            mock.patch.object(elevation.os, "name", "nt"),
            mock.patch.object(elevation, "_load_dll", return_value=library),
        ):
            for answer in (1, 0):
                library.IsUserAnAdmin.return_value = answer
                self.assertIs(elevation.is_admin(), bool(answer))

    def test_other_systems_have_no_administrator(self) -> None:
        with mock.patch.object(elevation.os, "name", "posix"):
            self.assertFalse(elevation.is_admin())


if __name__ == "__main__":
    unittest.main()
