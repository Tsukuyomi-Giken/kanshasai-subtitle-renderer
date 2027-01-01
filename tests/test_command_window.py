import sys
import unittest
from unittest import mock

from kanshasai_subtitle_renderer import command_window


class CommandWindowTest(unittest.TestCase):
    def test_command_window_is_minimized_without_focus(self) -> None:
        for window in (0x1_0000_0010, None):
            kernel32 = mock.Mock(GetConsoleWindow=mock.Mock(return_value=window))
            user32 = mock.Mock()
            libraries = {"kernel32": kernel32, "user32": user32}
            with (
                self.subTest(window=window),
                mock.patch.object(sys, "platform", "win32"),
                mock.patch.object(command_window, "_load_dll", side_effect=libraries.__getitem__),
            ):
                command_window.minimize_command_window()
                # 7 是 SW_SHOWMINNOACTIVE：最小化，不抢焦点。
                self.assertEqual(user32.ShowWindow.call_args_list, [mock.call(window, 7)] if window else [])


if __name__ == "__main__":
    unittest.main()
