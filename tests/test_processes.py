"""Tests for VRChat process detection."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
import unittest
from types import SimpleNamespace
from typing import Optional
from unittest import mock

from kanshasai_subtitle_renderer import processes


class VrchatRunningTest(unittest.TestCase):
    def test_detects_vrchat_case_insensitively(self) -> None:
        with mock.patch.object(processes, "_running_executables", return_value={"explorer.exe", "vrchat.exe"}):
            self.assertTrue(processes.vrchat_running())

    def test_ignores_similar_process_names(self) -> None:
        with (
            mock.patch.object(
                processes,
                "_running_executables",
                return_value={"vrchat_launcher.exe", "notvrchat.exe"},
            ),
            mock.patch.object(processes, "_vrchat_window_exists", return_value=False),
        ):
            self.assertFalse(processes.vrchat_running())

    def test_does_not_depend_on_tasklist_subprocess(self) -> None:
        with (
            mock.patch.object(processes, "_running_executables", return_value={"vrchat.exe"}),
            mock.patch.object(subprocess, "run", side_effect=OSError("tasklist unavailable")),
        ):
            self.assertTrue(processes.vrchat_running())

    def test_snapshot_failure_counts_as_not_running_when_no_window(self) -> None:
        with (
            mock.patch.object(processes, "_running_executables", side_effect=OSError("snapshot failed")),
            mock.patch.object(processes, "_vrchat_window_exists", return_value=False),
        ):
            self.assertFalse(processes.vrchat_running())

    def test_snapshot_failure_still_uses_window_fallback(self) -> None:
        with (
            mock.patch.object(processes, "_running_executables", side_effect=OSError("snapshot failed")),
            mock.patch.object(processes, "_vrchat_window_exists", return_value=True),
        ):
            self.assertTrue(processes.vrchat_running())

    def test_window_fallback_detects_low_integrity_view(self) -> None:
        with (
            mock.patch.object(processes, "_running_executables", return_value=set()),
            mock.patch.object(processes, "_vrchat_window_exists", return_value=True),
        ):
            self.assertTrue(processes.vrchat_running())

    def test_window_check_failure_counts_as_not_running(self) -> None:
        with (
            mock.patch.object(processes, "_running_executables", return_value=set()),
            mock.patch.object(processes, "_vrchat_window_exists", side_effect=OSError("window check failed")),
        ):
            self.assertFalse(processes.vrchat_running())

    def test_non_windows_never_reports_running(self) -> None:
        with mock.patch.object(processes.os, "name", "posix"):
            self.assertFalse(processes.vrchat_running())

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_windows_process_snapshot_is_not_empty(self) -> None:
        self.assertTrue(processes._running_executables())
        self.assertIn(os.getpid(), {process_id for process_id, _name in processes._running_processes()})

    def test_steamvr_running_needs_steamvr_itself(self) -> None:
        cases: tuple[tuple[set[str], bool], ...] = (
            ({"explorer.exe", "vrserver.exe"}, True),
            ({"vrmonitor.exe", "oculusdash.exe", "steam.exe"}, False),
            (set(), False),
        )
        for names, expected in cases:
            with self.subTest(names=names):
                with mock.patch.object(processes, "_running_processes", return_value=[(1, name) for name in names]):
                    self.assertEqual(processes.steamvr_running(), expected)

    def test_overlay_running_detects_the_helper(self) -> None:
        for names, expected in (
            ({"kanshasai-subtitle-renderer-steamvr-overlay.exe"}, True),
            ({"kanshasai-subtitle-renderer.exe", "vrserver.exe"}, False),
        ):
            with self.subTest(names=names):
                with mock.patch.object(processes, "_running_processes", return_value=[(1, name) for name in names]):
                    self.assertEqual(processes.overlay_running(), expected)

    def test_process_ids_come_from_the_snapshot(self) -> None:
        snapshot = [
            (4, "system"),
            (812, "vrserver.exe"),
            (90, "kanshasai-subtitle-renderer-steamvr-overlay.exe"),
            (700, "vrserver.exe"),
        ]
        with mock.patch.object(processes, "_running_processes", return_value=snapshot):
            self.assertEqual(processes.process_ids("vrserver.exe"), {700, 812})
            self.assertEqual(processes.process_ids("vrmonitor.exe"), frozenset())
            self.assertEqual(processes.steamvr_process_id(), 700)
            self.assertTrue(processes.steamvr_running())
            self.assertTrue(processes.overlay_running())
        with mock.patch.object(processes, "_running_processes", return_value=[]):
            self.assertIsNone(processes.steamvr_process_id())

    def test_desktop_vrchat_is_vrchat_without_steamvr(self) -> None:
        vrchat, other_vrchat = (500, "vrchat.exe"), (400, "vrchat.exe")
        cases: tuple[tuple[list[tuple[int, str]], Optional[int]], ...] = (
            ([(4, "system"), vrchat], 500),
            ([vrchat, other_vrchat], 400),
            ([vrchat, (812, "vrserver.exe")], None),
            ([(812, "vrserver.exe")], None),
            # 只剩 SteamVR 的附属程序或其他 VR 平台时，它们不显示字幕，所以仍由桌面显示。
            ([vrchat, (7, "vrmonitor.exe"), (8, "oculusdash.exe")], 500),
            ([(9, "vrchat_launcher.exe")], None),
            ([], None),
        )
        for snapshot, expected in cases:
            with self.subTest(snapshot=snapshot):
                with mock.patch.object(processes, "_running_processes", return_value=snapshot) as read:
                    self.assertEqual(processes.desktop_vrchat_process_id(), expected)
                read.assert_called_once_with()

    def test_failed_snapshot_counts_as_nothing_running(self) -> None:
        with mock.patch.object(processes, "_running_processes", side_effect=OSError("snapshot failed")):
            self.assertFalse(processes.steamvr_running())
            self.assertFalse(processes.overlay_running())
            self.assertIsNone(processes.steamvr_process_id())
            self.assertIsNone(processes.desktop_vrchat_process_id())


class VRChatStartTest(unittest.TestCase):
    def test_start_time(self) -> None:
        def start_time(process_id: int) -> float:
            if process_id == 1:
                raise OSError
            return 1000.0 + process_id

        for ids, window, expected in (
            ((), False, None),
            ((), True, 0.0),
            ((4, 8), False, 1004.0),
            ((1, 4), False, 0.0),
        ):
            with (
                self.subTest(ids=ids, window=window),
                mock.patch.multiple(
                    processes,
                    process_ids=lambda name, ids=ids: frozenset(ids),
                    vrchat_running=lambda window=window: window,
                    _process_start_time=start_time,
                ),
            ):
                self.assertEqual(processes.vrchat_started_at(), expected)

    def test_vrchat_is_visible_only_on_real_windows(self) -> None:
        for name, ntdll, expected in (
            ("posix", SimpleNamespace(), False),
            ("nt", SimpleNamespace(), True),
            ("nt", SimpleNamespace(wine_get_version=None), False),
        ):
            with (
                self.subTest(name=name, ntdll=ntdll),
                mock.patch.object(processes, "os", SimpleNamespace(name=name)),
                mock.patch.object(ctypes, "WinDLL", return_value=ntdll, create=True),
            ):
                self.assertIs(processes.sees_vrchat(), expected)

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_windows_tells_when_this_process_started(self) -> None:
        started = processes._process_start_time(os.getpid())
        self.assertTrue(time.time() - 3600 < started <= time.time())


class WaitForExitTest(unittest.TestCase):
    def test_tells_whether_a_process_has_ended(self) -> None:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            self.assertIs(processes.wait_for_exit(child.pid, 0), False)
        finally:
            child.kill()
            child.wait()
        self.assertIs(processes.wait_for_exit(child.pid, 5), True)


if __name__ == "__main__":
    unittest.main()
