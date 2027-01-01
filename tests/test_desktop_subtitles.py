"""测试 VRChat 窗口上的字幕。进程、组件和时钟都是替身，不会启动任何程序。"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Optional
from unittest import mock

from kanshasai_subtitle_renderer import processes, steamvr_overlay
from kanshasai_subtitle_renderer.desktop_subtitles import create_desktop_subtitles, desktop_command
from kanshasai_subtitle_renderer.steamvr_overlay import (
    ALREADY_RUNNING_DELAY,
    CHECK_INTERVAL,
    RETRY_DELAYS,
    HelperFiles,
)

URL = "http://127.0.0.1:17842/"
HELPER = HelperFiles(
    Path("/tool/steamvr-overlay/helper.exe"), Path("/tool/steamvr-overlay/icon.png"), Path("/tool/steamvr-overlay/m")
)


class DesktopSubtitlesTest(unittest.TestCase):
    """模拟一台电脑，VRChat、SteamVR 和组件的进程只存在于测试里。"""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now = 1000.0
        self.vrchat: Optional[int] = 500
        self.steamvr: Optional[int] = None
        self.wanted = True
        # 启动过的所有组件的命令，以及其中还在运行的序号。
        self.commands: list[list[str]] = []
        self.running: set[int] = set()
        for patcher in (
            mock.patch.dict(os.environ),
            mock.patch.object(processes, "_running_processes", side_effect=self._snapshot),
            mock.patch.object(steamvr_overlay, "find_helper", return_value=HELPER),
            mock.patch.object(steamvr_overlay.subprocess, "Popen", side_effect=self._popen),
            mock.patch.object(steamvr_overlay.tempfile, "gettempdir", return_value=tmp.name),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop(steamvr_overlay.NO_OVERLAY_ENV, None)
        supervisor = create_desktop_subtitles(URL, wanted=lambda: self.wanted, clock=lambda: self.now)
        assert supervisor is not None
        self.supervisor = supervisor

    def _snapshot(self) -> list[tuple[int, str]]:
        programs = [(self.vrchat, "vrchat.exe"), (self.steamvr, "vrserver.exe")]
        found = [(process_id, name) for process_id, name in programs if process_id is not None]
        return [
            *found,
            *((9000 + number, "kanshasai-subtitle-renderer-steamvr-overlay.exe") for number in self.running),
        ]

    def _popen(self, command: list[str], **_options: object) -> mock.Mock:
        number = len(self.commands)
        self.running.add(number)
        self.commands.append(command)
        return mock.Mock(poll=lambda: None if number in self.running else 0)

    def _report(self, number: int, state: str) -> None:
        command = self.commands[number]
        path = Path(command[command.index("--status-file") + 1])
        path.write_text(json.dumps({"state": state}), encoding="utf-8")

    def _end(self, state: Optional[str] = None) -> None:
        """结束最后启动的组件。没有给状态时表示崩溃。"""
        number = len(self.commands) - 1
        if state is not None:
            self._report(number, state)
        self.running.remove(number)

    def _run_for(self, seconds: float) -> None:
        """像后台线程那样检查这么多秒。"""
        end = self.now + seconds
        while self.now < end:
            self.supervisor.check()
            self.now += CHECK_INTERVAL

    def test_command_line(self) -> None:
        command = [
            str(HELPER.exe),
            "--desktop",
            "--subtitles-url",
            f"{URL}subtitles",
            "--parent-pid",
            str(os.getpid()),
        ]
        self.assertEqual(desktop_command(HELPER, URL), command)
        self.supervisor.check()
        self.assertEqual(self.commands, [[*command, "--status-file", mock.ANY]])

    def test_missing_or_disabled_helper_means_no_subtitles(self) -> None:
        with mock.patch.object(steamvr_overlay, "find_helper", return_value=None):
            self.assertIsNone(create_desktop_subtitles(URL, wanted=lambda: True))
        with mock.patch.dict(os.environ, {"KANSHASAI_SUBTITLE_RENDERER_NO_OVERLAY": "1"}):
            self.assertIsNone(create_desktop_subtitles(URL, wanted=lambda: True))

    def test_helper_runs_once_while_vrchat_runs_without_steamvr(self) -> None:
        self.vrchat = None
        self._run_for(60)
        self.assertEqual(self.commands, [])
        self.vrchat, self.steamvr = 500, 800
        self._run_for(60)
        self.assertEqual(self.commands, [])
        self.steamvr = None
        self._run_for(CHECK_INTERVAL)
        self._report(0, "ready")
        self._run_for(3600)
        self.assertEqual(len(self.commands), 1)

    def test_helper_starts_soon_after_subtitles_are_wanted(self) -> None:
        self.wanted = False
        self._run_for(3600)
        self.assertEqual(self.commands, [])
        self.wanted = True
        self._run_for(CHECK_INTERVAL)
        self.assertEqual(len(self.commands), 1)
        self._report(0, "ready")
        # 关掉字幕后页面是空的，组件继续运行。
        self.wanted = False
        self._run_for(60)
        self.assertEqual(self.running, {0})
        # 组件出错后，有字幕可以显示时才再次启动。
        self._end("overlay_failed")
        self._run_for(3600)
        self.assertEqual(len(self.commands), 1)
        self.wanted = True
        self._run_for(CHECK_INTERVAL)
        self.assertEqual(len(self.commands), 2)

    def test_next_vrchat_session_starts_the_helper_again(self) -> None:
        self.supervisor.check()
        self._report(0, "ready")
        self._run_for(60)
        self.vrchat = None
        self._run_for(10)
        self._end("stopped")
        self._run_for(3600)
        self.assertEqual(len(self.commands), 1)
        self.vrchat = 600
        self._run_for(CHECK_INTERVAL)
        self.assertEqual(len(self.commands), 2)

    def test_helper_that_outlives_a_vrchat_restart_is_kept(self) -> None:
        self.supervisor.check()
        self._report(0, "ready")
        self.vrchat = 600
        self._run_for(60)
        self.assertEqual(len(self.commands), 1)
        self._end()
        self._run_for(CHECK_INTERVAL)
        self.assertEqual(len(self.commands), 2)

    def test_steamvr_takes_over_and_gives_back(self) -> None:
        self.supervisor.check()
        self._report(0, "ready")
        self._run_for(60)
        self.steamvr = 800
        self._end("stopped")
        self._run_for(3600)
        self.assertEqual(len(self.commands), 1)
        self.steamvr = None
        self._run_for(CHECK_INTERVAL)
        self.assertEqual(len(self.commands), 2)

    def test_steamvr_that_no_check_has_seen_does_not_end_the_subtitles(self) -> None:
        self.supervisor.check()
        self._report(0, "ready")
        self._run_for(60)
        self._end("stopped")
        self._run_for(RETRY_DELAYS[0] + CHECK_INTERVAL)
        self.assertEqual(len(self.commands), 2)

    def test_failures_are_retried_a_few_times_in_each_session(self) -> None:
        for state in ("webview2_unavailable", "overlay_failed", "stopped", None):
            with self.subTest(state=state):
                self.setUp()
                for attempt, delay in enumerate((*RETRY_DELAYS, 3600.0), start=1):
                    self.supervisor.check()
                    self.assertEqual(len(self.commands), attempt)
                    self._end(state)
                    self._run_for(delay - CHECK_INTERVAL)
                    self.assertEqual(len(self.commands), attempt)
                    self._run_for(CHECK_INTERVAL)
                self.assertEqual(len(self.commands), 1 + len(RETRY_DELAYS))
                self.vrchat = 600
                self._run_for(CHECK_INTERVAL)
                self.assertEqual(len(self.commands), 2 + len(RETRY_DELAYS))

    def test_refused_arguments_are_not_retried(self) -> None:
        self.supervisor.check()
        self._end("invalid_arguments")
        self._run_for(3600)
        self.assertEqual(len(self.commands), 1)

    def test_helper_of_another_console_is_waited_for(self) -> None:
        other = 100
        self.running.add(other)
        self.supervisor.check()
        self._end("already_running")
        self._run_for(3600)
        self.assertEqual(len(self.commands), 1)
        self.running.remove(other)
        self._run_for(ALREADY_RUNNING_DELAY + CHECK_INTERVAL)
        self.assertEqual(len(self.commands), 2)


if __name__ == "__main__":
    unittest.main()
