"""Tests for the Windows folder and file picker wrapper."""

from __future__ import annotations

import base64
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from kanshasai_subtitle_renderer import folder_picker


class PickFolderTest(unittest.TestCase):
    def test_returns_selected_folder_with_pwsh_modern_dialog(self) -> None:
        def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            env = kwargs["env"]
            assert isinstance(env, dict)
            self.assertEqual(args[0], r"C:\Program Files\PowerShell\7\pwsh.exe")
            self.assertEqual(env["KANSHASAI_SUBTITLE_RENDERER_PICK_INITIAL"], r"D:\VRChatCache")
            self.assertIn("选择 VRChat 缓存文件夹", env["KANSHASAI_SUBTITLE_RENDERER_PICK_TITLE"])
            self.assertIn("Cache-WindowsPlayer", env["KANSHASAI_SUBTITLE_RENDERER_PICK_TITLE"])
            self.assertIn("-STA", args)
            script = args[-1]
            self.assertIn("FolderBrowserDialog", script)
            self.assertIn("AutoUpgradeEnabled = $true", script)
            self.assertIn("UseDescriptionForTitle = $true", script)
            steps = [script.index(step) for step in ("$owner.Show()", "$owner.TopMost = $true", "ShowDialog($owner)")]
            self.assertEqual(steps, sorted(steps))
            encoded = base64.b64encode(rb"D:\VRChatCache\Cache-WindowsPlayer").decode("ascii")
            return subprocess.CompletedProcess(args, 0, encoded + "\r\n", "")

        with (
            mock.patch.object(folder_picker.os, "name", "nt"),
            mock.patch.object(folder_picker, "_find_pwsh", return_value=r"C:\Program Files\PowerShell\7\pwsh.exe"),
            mock.patch.object(subprocess, "run", side_effect=fake_run),
        ):
            self.assertEqual(
                folder_picker.pick_folder(r"D:\VRChatCache"),
                r"D:\VRChatCache\Cache-WindowsPlayer",
            )

    def test_falls_back_to_windows_powershell_file_dialog(self) -> None:
        def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            env = kwargs["env"]
            assert isinstance(env, dict)
            self.assertEqual(args[0], "powershell.exe")
            self.assertIn("选择 VRChat 缓存文件夹", env["KANSHASAI_SUBTITLE_RENDERER_PICK_TITLE"])
            script = args[-1]
            self.assertIn("OpenFileDialog", script)
            self.assertIn("选择此文件夹", script)
            steps = [script.index(step) for step in ("$owner.Show()", "$owner.TopMost = $true", "ShowDialog($owner)")]
            self.assertEqual(steps, sorted(steps))
            self.assertIn("$env:KANSHASAI_SUBTITLE_RENDERER_PICK_TITLE", script)
            encoded = base64.b64encode(rb"D:\VRChatCache\Cache-WindowsPlayer").decode("ascii")
            return subprocess.CompletedProcess(args, 0, encoded + "\r\n", "")

        with (
            mock.patch.object(folder_picker.os, "name", "nt"),
            mock.patch.object(folder_picker, "_find_pwsh", return_value=None),
            mock.patch.object(subprocess, "run", side_effect=fake_run),
        ):
            self.assertEqual(
                folder_picker.pick_folder(r"D:\VRChatCache"),
                r"D:\VRChatCache\Cache-WindowsPlayer",
            )

    def test_returns_none_when_cancelled(self) -> None:
        with (
            mock.patch.object(folder_picker.os, "name", "nt"),
            mock.patch.object(folder_picker, "_find_pwsh", return_value=None),
            mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")),
        ):
            self.assertIsNone(folder_picker.pick_folder())

    def test_raises_when_powershell_fails(self) -> None:
        with (
            mock.patch.object(folder_picker.os, "name", "nt"),
            mock.patch.object(folder_picker, "_find_pwsh", return_value=None),
            mock.patch.object(
                subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 1, "", "boom"),
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "无法打开选择窗口：boom"):
                folder_picker.pick_folder()

    def test_raises_on_non_windows(self) -> None:
        with mock.patch.object(folder_picker.os, "name", "posix"):
            with self.assertRaisesRegex(RuntimeError, "只支持 Windows"):
                folder_picker.pick_folder()


class PickFilesTest(unittest.TestCase):
    def test_returns_every_selected_file(self) -> None:
        def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            env = kwargs["env"]
            assert isinstance(env, dict)
            self.assertEqual(args[0], "powershell.exe")
            self.assertEqual(env["KANSHASAI_SUBTITLE_RENDERER_PICK_TITLE"], "选择字幕文件")
            self.assertEqual(env["KANSHASAI_SUBTITLE_RENDERER_PICK_FILTER"], "字幕文件|*.ass;*.srt")
            self.assertEqual(env["KANSHASAI_SUBTITLE_RENDERER_PICK_INITIAL"], "D:\\字幕")
            script = args[-1]
            self.assertIn("OpenFileDialog", script)
            self.assertIn("Multiselect = $true", script)
            self.assertIn("$dialog.FileNames", script)
            self.assertIn("$env:KANSHASAI_SUBTITLE_RENDERER_PICK_FILTER", script)
            steps = [script.index(step) for step in ("$owner.Show()", "$owner.TopMost = $true", "ShowDialog($owner)")]
            self.assertEqual(steps, sorted(steps))
            # 只有选文件夹时才允许不存在的文件名。
            self.assertNotIn("CheckFileExists = $false", script)
            encoded = base64.b64encode("D:\\字幕\\live.ass\nD:\\字幕\\title.ttf".encode()).decode("ascii")
            return subprocess.CompletedProcess(args, 0, encoded, "")

        with (
            mock.patch.object(folder_picker.os, "name", "nt"),
            mock.patch.object(folder_picker, "_find_pwsh", return_value=None),
            mock.patch.object(subprocess, "run", side_effect=fake_run),
        ):
            selected = folder_picker.pick_files("选择字幕文件", "字幕文件|*.ass;*.srt", "D:\\字幕")
        self.assertEqual(selected, ["D:\\字幕\\live.ass", "D:\\字幕\\title.ttf"])

    def test_returns_nothing_when_cancelled(self) -> None:
        with (
            mock.patch.object(folder_picker.os, "name", "nt"),
            mock.patch.object(folder_picker, "_find_pwsh", return_value=None),
            mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")),
        ):
            self.assertEqual(folder_picker.pick_files("标题", "字幕文件|*.ass"), [])

    def test_raises_on_non_windows(self) -> None:
        with mock.patch.object(folder_picker.os, "name", "posix"):
            with self.assertRaisesRegex(RuntimeError, "只支持 Windows"):
                folder_picker.pick_files("标题", "字幕文件|*.ass")


class OpenFolderTest(unittest.TestCase):
    def test_opens_the_folder_on_windows(self) -> None:
        folder = Path("D:/工具/subtitles")
        with (
            mock.patch.object(folder_picker.sys, "platform", "win32"),
            mock.patch.object(folder_picker.os, "startfile", create=True) as startfile,
        ):
            folder_picker.open_folder(folder)
        startfile.assert_called_once_with(folder)

    def test_raises_on_non_windows(self) -> None:
        with mock.patch.object(folder_picker.sys, "platform", "linux"):
            with self.assertRaisesRegex(RuntimeError, "Windows"):
                folder_picker.open_folder(Path("/tmp/subtitles"))


if __name__ == "__main__":
    unittest.main()
