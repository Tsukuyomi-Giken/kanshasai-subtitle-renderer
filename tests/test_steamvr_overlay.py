"""测试 SteamVR 组件的启动和看护。"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Optional, cast
from unittest import mock

from kanshasai_subtitle_renderer import processes, steamvr_overlay, webapp
from kanshasai_subtitle_renderer.steamvr_overlay import (
    ALREADY_RUNNING_DELAY,
    AUTOLAUNCH_RETRY_DELAY,
    AUTOLAUNCH_TIMEOUT,
    CHECK_INTERVAL,
    RETRY_DELAYS,
    AutolaunchSetting,
    HelperFiles,
    HelperRun,
    HelperStatus,
    OverlaySupervisor,
)

URL = "http://127.0.0.1:17842/"


def report(state: str = "ready", **values: object) -> str:
    return json.dumps({"state": state, "code": 0, "detail": "", **values}) + "\n"


def create_helper(root: Path, folder: str = "steamvr-overlay") -> Path:
    """用空文件代替组件的文件，返回所在的文件夹。"""
    target = root / folder
    target.mkdir(parents=True)
    for name in (
        "kanshasai-subtitle-renderer-steamvr-overlay.exe",
        "openvr_api.dll",
        "kanshasai-subtitles.vrmanifest",
        "icon.png",
    ):
        (target / name).write_bytes(b"")
    return target


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeRun:
    """组件进程的替身，由测试决定它是否在运行、报告什么。"""

    def __init__(self, state: Optional[str] = None, *, alive: bool = True) -> None:
        self.is_alive = alive
        self.answer = HelperStatus(state) if state is not None else None
        self.ended = False
        self.closed = False

    def alive(self) -> bool:
        return self.is_alive

    def status(self) -> Optional[HelperStatus]:
        return self.answer

    def end(self) -> None:
        self.ended = True

    def close(self) -> None:
        self.closed = True

    def exit(self, state: Optional[str]) -> None:
        self.is_alive = False
        self.answer = HelperStatus(state) if state is not None else None


class HelperFilesTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for patcher in (
            mock.patch.object(steamvr_overlay, "_is_windows", return_value=True),
            mock.patch.object(steamvr_overlay, "is_admin", return_value=False),
            mock.patch.object(steamvr_overlay, "PROJECT_ROOT", self.root),
            mock.patch.dict(os.environ),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop(steamvr_overlay.NO_OVERLAY_ENV, None)

    def test_release_package_and_source_checkout_use_their_own_folder(self) -> None:
        for frozen, folder in ((True, "steamvr-overlay"), (False, "steamvr-overlay/dist")):
            with self.subTest(frozen=frozen), mock.patch.object(steamvr_overlay.sys, "frozen", frozen, create=True):
                self.assertEqual(steamvr_overlay.helper_folder(), self.root / folder)

    def test_missing_or_incomplete_folder_means_no_helper(self) -> None:
        with mock.patch.object(steamvr_overlay.sys, "frozen", True, create=True):
            self.assertIsNone(steamvr_overlay.find_helper())
            folder = create_helper(self.root)
            helper = steamvr_overlay.find_helper()
            self.assertEqual(
                helper,
                HelperFiles(
                    folder / "kanshasai-subtitle-renderer-steamvr-overlay.exe",
                    folder / "icon.png",
                    folder / "kanshasai-subtitles.vrmanifest",
                ),
            )
            for name in (
                "kanshasai-subtitle-renderer-steamvr-overlay.exe",
                "openvr_api.dll",
                "kanshasai-subtitles.vrmanifest",
                "icon.png",
            ):
                with self.subTest(missing=name):
                    (folder / name).unlink()
                    self.assertIsNone(steamvr_overlay.find_helper())
                    (folder / name).write_bytes(b"")

    def test_environment_variable_turns_off_the_panel_but_not_the_autostart_setting(self) -> None:
        with mock.patch.object(steamvr_overlay.sys, "frozen", True, create=True):
            create_helper(self.root)
            with mock.patch.dict(os.environ, {"KANSHASAI_SUBTITLE_RENDERER_NO_OVERLAY": "1"}):
                self.assertIsNone(steamvr_overlay.create_supervisor(URL))
                self.assertIsNone(steamvr_overlay.create_headset_subtitles(URL, wanted=lambda: True))
                # 仍然要找得到组件，否则关不掉“随 SteamVR 自动启动‘感谢祭字幕渲染器！’”。
                self.assertIsNotNone(steamvr_overlay.find_helper())

    def test_other_systems_have_no_helper(self) -> None:
        with mock.patch.object(steamvr_overlay.sys, "frozen", True, create=True):
            create_helper(self.root)
            self.assertIsNotNone(steamvr_overlay.find_helper())
            with mock.patch.object(steamvr_overlay, "_is_windows", return_value=False):
                self.assertIsNone(steamvr_overlay.find_helper())
                self.assertIsNone(steamvr_overlay.create_supervisor(URL))
                self.assertIsNone(steamvr_overlay.create_headset_subtitles(URL, wanted=lambda: True))

    def test_console_with_administrator_rights_has_no_helper(self) -> None:
        with mock.patch.object(steamvr_overlay.sys, "frozen", True, create=True):
            create_helper(self.root)
            with mock.patch.object(steamvr_overlay, "is_admin", return_value=True):
                self.assertIsNone(steamvr_overlay.find_helper())

    def test_command_lines(self) -> None:
        helper = HelperFiles(
            Path("/tool/steamvr-overlay/helper.exe"),
            Path("/tool/steamvr-overlay/icon.png"),
            Path("/tool/steamvr-overlay/m"),
        )
        self.assertEqual(
            steamvr_overlay.run_command(helper, URL),
            [
                str(helper.exe),
                "--url",
                URL,
                "--icon",
                str(helper.icon),
                "--parent-pid",
                str(os.getpid()),
            ],
        )
        self.assertEqual(
            steamvr_overlay.run_command(helper, URL, subtitles=True)[-2:],
            ["--subtitles-url", f"{URL}subtitles"],
        )
        # 没有 --url 和 --icon，组件就不在 SteamVR 底部栏显示图标和面板。
        self.assertEqual(
            steamvr_overlay.headset_command(helper, URL),
            [str(helper.exe), "--subtitles-url", f"{URL}subtitles", "--parent-pid", str(os.getpid())],
        )
        self.assertEqual(
            steamvr_overlay.autolaunch_command(helper, "query"),
            [str(helper.exe), "--autolaunch", "query", "--manifest", str(helper.manifest)],
        )


class StatusFileTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "status.json"

    def test_complete_reports_are_read(self) -> None:
        self.path.write_text(report("ready", detail="fine"), encoding="utf-8")
        self.assertEqual(steamvr_overlay.read_status(self.path), HelperStatus("ready", "fine"))
        self.path.write_text('{"state": "overlay_failed", "detail": 1}', encoding="utf-8")
        self.assertEqual(steamvr_overlay.read_status(self.path), HelperStatus("overlay_failed", ""))

    def test_anything_else_counts_as_no_answer_yet(self) -> None:
        self.assertIsNone(steamvr_overlay.read_status(self.path))
        self.assertIsNone(steamvr_overlay.read_status(self.path.parent))
        contents = (
            b"",
            b"\x00\x00\x00",
            b"\xff\xfe{",
            report().encode()[:-20],
            b"[]",
            b"null",
            b'"ready"',
            b"{}",
            b'{"state": null}',
            b'{"state": ["ready"]}',
            b'{"state": "something_new"}',
            b"[" * 200_000,
        )
        for content in contents:
            with self.subTest(content=content[:40]):
                self.path.write_bytes(content)
                self.assertIsNone(steamvr_overlay.read_status(self.path))


class StartHelperTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = Path(tmp.name)
        patchers = {
            "popen": mock.patch.object(steamvr_overlay.subprocess, "Popen"),
            "running": mock.patch.object(steamvr_overlay, "overlay_running", return_value=False),
            "temp": mock.patch.object(steamvr_overlay.tempfile, "gettempdir", return_value=tmp.name),
        }
        self.mocks: dict[str, Any] = {}
        for name, patcher in patchers.items():
            self.mocks[name] = patcher.start()
            self.addCleanup(patcher.stop)

    def _folders(self) -> list[Path]:
        return sorted(self.temp.iterdir())

    def test_normal_start_uses_a_fresh_status_folder_for_every_run(self) -> None:
        process = self.mocks["popen"].return_value
        process.poll.return_value = None
        runs = [steamvr_overlay.start_helper(["helper.exe", "--url", URL]) for _ in range(2)]
        self.assertEqual(len(self._folders()), 2)
        commands = [call.args[0] for call in self.mocks["popen"].call_args_list]
        for command in commands:
            self.assertEqual(command[:4], ["helper.exe", "--url", URL, "--status-file"])
            self.assertIn(Path(command[4]).parent, self._folders())
            self.assertTrue(Path(command[4]).is_absolute())
        self.assertNotEqual(commands[0], commands[1])
        run = runs[0]
        self.assertTrue(run.alive())
        self.assertIsNone(run.status())
        Path(commands[0][4]).write_text(report("stopped"), encoding="utf-8")
        self.assertEqual(run.status(), HelperStatus("stopped"))
        run.end()
        process.kill.assert_called_once_with()
        process.poll.return_value = 0
        self.assertFalse(run.alive())
        for item in runs:
            item.close()
            item.close()
        self.assertEqual(self._folders(), [])

    def test_exit_code_tells_that_the_arguments_were_refused(self) -> None:
        process = self.mocks["popen"].return_value
        run = steamvr_overlay.start_helper(["helper.exe"])
        for exit_code, state in ((None, None), (0, None), (12, None), (2, "invalid_arguments")):
            with self.subTest(exit_code=exit_code):
                process.poll.return_value = exit_code
                status = run.status()
                self.assertEqual(status.state if status is not None else None, state)
        run.close()

    def test_failed_starts_raise_and_leave_no_folder(self) -> None:
        self.mocks["popen"].side_effect = FileNotFoundError("missing")
        with self.assertRaises(OSError):
            steamvr_overlay.start_helper(["helper.exe"])
        self.assertEqual(self._folders(), [])

    def test_folders_left_by_a_closed_command_window_are_removed_at_the_next_start(self) -> None:
        left = self.temp / "kanshasai-subtitle-renderer-overlay-0123"
        left.mkdir()
        (left / "status.json").write_text(report(), encoding="utf-8")
        other = self.temp / "something-else"
        other.mkdir()
        helper = HelperFiles(Path("helper.exe"), Path("icon.png"), Path("m.vrmanifest"))
        with mock.patch.object(steamvr_overlay, "find_helper", return_value=helper):
            self.mocks["running"].return_value = True
            self.assertIsNotNone(steamvr_overlay.create_supervisor(URL))
            self.assertEqual(self._folders(), [left, other])
            self.mocks["running"].return_value = False
            self.assertIsNotNone(steamvr_overlay.create_supervisor(URL))
            self.assertEqual(self._folders(), [other])
        self.mocks["popen"].assert_not_called()

    def test_headset_subtitles_start_without_a_panel_once_there_are_subtitles(self) -> None:
        helper = HelperFiles(Path("helper.exe"), Path("icon.png"), Path("m.vrmanifest"))
        wanted = False
        with (
            mock.patch.object(steamvr_overlay, "find_helper", return_value=helper),
            mock.patch.object(processes, "_running_processes", return_value=[(800, "vrserver.exe")]),
        ):
            supervisor = steamvr_overlay.create_headset_subtitles(URL, wanted=lambda: wanted)
            assert supervisor is not None
            supervisor.check()
            self.mocks["popen"].assert_not_called()
            wanted = True
            supervisor.check()
        command = steamvr_overlay.headset_command(helper, URL)
        self.assertEqual(
            [call.args[0] for call in self.mocks["popen"].call_args_list], [[*command, "--status-file", mock.ANY]]
        )
        supervisor.stop()
        self.assertEqual(self._folders(), [])


class SupervisorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.session: Optional[int] = 100
        self.other_overlay = False
        self.start_error: Optional[OSError] = None
        self.next_run = FakeRun()
        self.runs: list[FakeRun] = []
        self.supervisor = OverlaySupervisor(
            self._start,
            session=lambda: self.session,
            other_overlay=lambda: self.other_overlay,
            clock=self.clock,
        )

    def _start(self) -> HelperRun:
        if self.start_error is not None:
            raise self.start_error
        run, self.next_run = self.next_run, FakeRun()
        self.runs.append(run)
        return cast(HelperRun, run)

    def _check_for(self, seconds: float) -> None:
        """像后台线程那样检查这么多秒。"""
        end = self.clock.now + seconds
        while self.clock.now < end:
            self.supervisor.check()
            self.clock.advance(CHECK_INTERVAL)

    def test_helper_starts_only_when_steamvr_appears(self) -> None:
        self.session = None
        self._check_for(600)
        self.assertEqual(self.runs, [])
        self.session = 100
        self.supervisor.check()
        self.assertEqual(len(self.runs), 1)
        self.runs[0].answer = HelperStatus("ready")
        self._check_for(600)
        self.assertEqual(len(self.runs), 1)
        self.assertFalse(self.runs[0].closed)

    def test_helper_that_never_answers_is_left_alone(self) -> None:
        self._check_for(600)
        self.assertEqual(len(self.runs), 1)
        self.assertFalse(self.runs[0].ended)

    def test_after_a_normal_stop_the_helper_waits_for_the_next_steamvr_session(self) -> None:
        self.supervisor.check()
        self.runs[0].answer = HelperStatus("ready")
        self.supervisor.check()
        self.runs[0].exit("stopped")
        self._check_for(600)
        self.assertEqual(len(self.runs), 1)
        self.assertTrue(self.runs[0].closed)
        self.session = None
        self._check_for(20)
        self.assertEqual(len(self.runs), 1)
        self.session = 200
        self.supervisor.check()
        self.assertEqual(len(self.runs), 2)

    def test_steamvr_restart_between_two_checks_is_noticed(self) -> None:
        self.supervisor.check()
        self.runs[0].answer = HelperStatus("ready")
        self.supervisor.check()
        self.runs[0].exit("stopped")
        self.session = 200
        self.supervisor.check()
        self.assertEqual(len(self.runs), 2)

    def test_old_helper_ends_before_a_new_one_starts(self) -> None:
        self.supervisor.check()
        self.runs[0].answer = HelperStatus("ready")
        self.session = 200
        self._check_for(20)
        self.assertEqual(len(self.runs), 1)
        self.runs[0].exit("stopped")
        self.supervisor.check()
        self.assertEqual(len(self.runs), 2)

    def test_failures_are_retried_three_times_with_growing_delays(self) -> None:
        self.assertEqual(len(RETRY_DELAYS), 3)
        self.assertEqual(sorted(set(RETRY_DELAYS)), list(RETRY_DELAYS))
        for state in ("webview2_unavailable", "openvr_unavailable", "overlay_failed", None):
            with self.subTest(state=state):
                self.setUp()
                self.supervisor.check()
                for index, delay in enumerate(RETRY_DELAYS, start=1):
                    self.runs[-1].exit(state)
                    self.supervisor.check()
                    self.assertTrue(self.runs[-1].closed)
                    self.clock.advance(delay - 0.1)
                    self.supervisor.check()
                    self.assertEqual(len(self.runs), index)
                    self.clock.advance(0.1)
                    self.supervisor.check()
                    self.assertEqual(len(self.runs), index + 1)
                self.runs[-1].exit(state)
                self._check_for(3600)
                self.assertEqual(len(self.runs), 4)
                # SteamVR 重新启动后，重新计算重试次数。
                self.session = 200
                self.supervisor.check()
                self.runs[-1].exit(state)
                self._check_for(sum(RETRY_DELAYS) + 60)
                self.assertGreater(len(self.runs), 5)

    def test_long_healthy_run_forgives_earlier_failures(self) -> None:
        for _ in range(2 * len(RETRY_DELAYS)):
            self._check_for(RETRY_DELAYS[0] + CHECK_INTERVAL)
            run = self.runs[-1]
            run.answer = HelperStatus("ready")
            self._check_for(steamvr_overlay.HEALTHY_RUN)
            run.exit(None)
        self._check_for(RETRY_DELAYS[0] + CHECK_INTERVAL)
        self.assertEqual(len(self.runs), 2 * len(RETRY_DELAYS) + 1)

    def test_crash_after_ready_counts_as_a_failure(self) -> None:
        self.supervisor.check()
        self.runs[0].answer = HelperStatus("ready")
        self.supervisor.check()
        self.runs[0].is_alive = False
        self.supervisor.check()
        self.clock.advance(RETRY_DELAYS[0])
        self.supervisor.check()
        self.assertEqual(len(self.runs), 2)

    def test_helper_that_cannot_be_started_is_a_failure(self) -> None:
        self.start_error = FileNotFoundError("missing")
        self.supervisor.check()
        self.start_error = None
        self.supervisor.check()
        self.assertEqual(self.runs, [])
        self.clock.advance(RETRY_DELAYS[0])
        self.supervisor.check()
        self.assertEqual(len(self.runs), 1)

    def test_wrong_arguments_are_not_retried(self) -> None:
        self.supervisor.check()
        self.runs[0].exit("invalid_arguments")
        self._check_for(3600)
        self.assertEqual(len(self.runs), 1)

    def test_taken_dashboard_tab_is_checked_again_after_thirty_seconds(self) -> None:
        self.other_overlay = True
        self.supervisor.check()
        self.runs[0].exit("already_running")
        self.supervisor.check()
        # 别的控制台的组件还在，所以不再启动。
        self._check_for(600)
        self.assertEqual(len(self.runs), 1)
        self.other_overlay = False
        self._check_for(ALREADY_RUNNING_DELAY + CHECK_INTERVAL)
        self.assertEqual(len(self.runs), 2)

    def test_taken_tab_does_not_use_up_the_retries(self) -> None:
        self.supervisor.check()
        for count in range(1, 8):
            self.runs[-1].exit("already_running")
            self.supervisor.check()
            self.clock.advance(ALREADY_RUNNING_DELAY - 0.1)
            self.supervisor.check()
            self.assertEqual(len(self.runs), count)
            self.clock.advance(0.1)
            self.supervisor.check()
            self.assertEqual(len(self.runs), count + 1)

    def test_thread_waits_for_the_server_and_survives_errors(self) -> None:
        waits: list[float] = []

        def wait(seconds: float) -> bool:
            waits.append(seconds)
            return len(waits) > 3

        supervisor = OverlaySupervisor(self._start, session=mock.Mock(side_effect=RuntimeError("snapshot failed")))
        with mock.patch.object(supervisor._stopping, "wait", wait):
            supervisor.start()
            assert supervisor._thread is not None
            self.assertTrue(supervisor._thread.daemon)
            supervisor._thread.join(timeout=5)
        self.assertFalse(supervisor._thread.is_alive())
        self.assertEqual(waits, [steamvr_overlay.SERVER_START_DELAY, *[CHECK_INTERVAL] * 3])

    def test_stop_ends_the_thread_and_removes_the_folder_but_not_the_helper(self) -> None:
        self.supervisor.check()
        self.supervisor.start()
        self.supervisor.stop()
        assert self.supervisor._thread is not None
        self.assertFalse(self.supervisor._thread.is_alive())
        self.assertTrue(self.runs[0].closed)
        self.assertFalse(self.runs[0].ended)


class StartUpTest(unittest.TestCase):
    """启动控制台时会打开什么。服务器、窗口和组件都是替身。"""

    def setUp(self) -> None:
        self.app = mock.MagicMock()
        self.supervisor = mock.Mock(spec=OverlaySupervisor)
        self.headset = mock.Mock(spec=OverlaySupervisor)
        self.desktop: Optional[mock.Mock] = None
        self.console_running = False
        self.parent_gone = False
        self.background: list[tuple[Any, ...]] = []
        self.timers: list[tuple[float, Any]] = []
        self.output: list[str] = []

    def _timer(self, delay: float, function: Any, args: Sequence[object] = ()) -> mock.Mock:
        timer = mock.Mock()
        timer.start.side_effect = lambda: self.timers.append((delay, lambda: function(*args)))
        return timer

    def _main(
        self, *argv: str, env: Optional[dict[str, str]] = None, supervisor: bool = True
    ) -> list[tuple[object, ...]]:
        """运行 main() 直到结束，返回打开页面的调用。"""
        with (
            mock.patch.dict(os.environ, env or {}),
            mock.patch.object(webapp, "_can_bind", return_value=not self.console_running),
            mock.patch.object(webapp, "_existing_console", return_value=self.console_running),
            mock.patch.object(webapp, "minimize_command_window") as self.minimize,
            mock.patch.object(webapp, "_pause_before_close") as self.pause,
            mock.patch.object(webapp, "ConsoleService") as self.service,
            mock.patch.object(webapp, "create_app", return_value=self.app) as self.create_app,
            mock.patch.object(webapp, "wait_for_exit", side_effect=lambda *_: self.parent_gone),
            mock.patch.object(webapp, "_in_background", side_effect=lambda *call: self.background.append(call)),
            mock.patch.object(
                webapp, "create_supervisor", return_value=self.supervisor if supervisor else None
            ) as self.create,
            mock.patch.object(webapp, "create_headset_subtitles", return_value=self.headset) as self.create_headset,
            mock.patch.object(webapp, "create_desktop_subtitles", return_value=self.desktop) as self.create_desktop,
            mock.patch.object(webapp.threading, "Timer", side_effect=self._timer),
            mock.patch.object(webapp.webbrowser, "open") as open_mock,
            mock.patch("builtins.print", side_effect=lambda *args: self.output.append(" ".join(map(str, args)))),
        ):
            for name in ("KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER", "KANSHASAI_SUBTITLE_RENDERER_NO_OVERLAY"):
                if name not in (env or {}):
                    os.environ.pop(name, None)
            self.assertEqual(webapp.main(argv), 0)
            # 实际运行时，页面由定时器线程打开，主线程运行服务器。
            for _delay, run in self.timers:
                run()
            return [call.args for call in open_mock.call_args_list]

    def test_start_by_hand_opens_the_desktop_page_and_the_overlay(self) -> None:
        for supervisor in (True, False):
            with self.subTest(supervisor=supervisor):
                self.setUp()
                self.assertEqual(self._main(supervisor=supervisor), [(URL,)])
                self.assertEqual(self.supervisor.start.call_count, supervisor)
                self.create_headset.assert_not_called()
                self.assertEqual([delay for delay, _ in self.timers], [steamvr_overlay.SERVER_START_DELAY])
                self.minimize.assert_not_called()

    def test_subtitles_are_started_with_the_console(self) -> None:
        self.desktop = mock.Mock(spec=OverlaySupervisor)
        self._main()
        self.desktop.start.assert_called_once_with()
        self.desktop.stop.assert_called_once_with()
        self.assertEqual(self.create_desktop.call_args.args, (URL,))
        for state in ("ready", "missing"):
            with (
                self.subTest(state=state),
                mock.patch.object(webapp.SubtitleState, "renderer", mock.Mock(state=lambda state=state: state)),
                mock.patch.object(webapp.SubtitleState, "selection", return_value={"pack": "a"}),
            ):
                self.assertIs(self.create.call_args.kwargs["subtitles"](), state == "ready")
                self.assertIs(self.create_desktop.call_args.kwargs["wanted"](), state == "ready")

    def test_start_from_steamvr_also_opens_the_desktop_page(self) -> None:
        self.assertEqual(self._main("--from-steamvr"), [(URL,)])
        self.supervisor.start.assert_called_once_with()
        self.minimize.assert_called_once_with()

    def test_second_start_by_hand_opens_the_page_of_the_running_console(self) -> None:
        self.console_running = True
        self.assertEqual(self._main(), [(URL,)])
        self.pause.assert_called_once_with()
        self.service.assert_not_called()
        self.create.assert_not_called()

    def test_no_browser_option_only_skips_the_page(self) -> None:
        self.assertEqual(self._main("--no-browser"), [])
        self.supervisor.start.assert_called_once_with()
        self.assertEqual(self.background, [])
        self.assertIsNone(self.create_app.call_args.kwargs["autolaunch"])

    def test_started_by_another_program(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            status = Path(folder) / "status.json"
            self._main("--parent-pid", "4321", "--status-file", str(status))
            port = int(URL.rstrip("/").rsplit(":", 1)[1])
            self.assertEqual(self.background[0], (webapp._write_status_when_listening, status, URL, port))
            self.assertEqual(self.background[1][:2], (webapp._stop_with, 4321))
            # 界面由启动它的程序显示：SteamVR 里没有面板，只在有字幕时把字幕显示在头显视野里。
            self.create.assert_not_called()
            self.assertEqual(self.create_headset.call_args.args, (URL,))
            self.headset.start.assert_called_once_with()
            for selection in ({"pack": "a"}, None):
                with (
                    mock.patch.object(webapp.SubtitleState, "renderer", mock.Mock(state=lambda: "ready")),
                    mock.patch.object(webapp.SubtitleState, "selection", return_value=selection),
                ):
                    self.assertIs(self.create_headset.call_args.kwargs["wanted"](), selection is not None)
            self.headset.stop.reset_mock()
            self.background[1][2]()
            self.headset.stop.assert_called_once_with()
            # 随 SteamVR 启动由启动它的程序决定，页面上没有这个选项。
            self.assertIs(self.create_app.call_args.kwargs["autolaunch"].available, False)
            with mock.patch.object(webapp, "_existing_console", return_value=True):
                webapp._write_status_when_listening(status, URL, port)
            self.assertEqual(json.loads(status.read_text(encoding="utf-8")), {"url": URL, "pid": os.getpid()})

    def test_started_by_a_program_that_is_gone(self) -> None:
        self.parent_gone = True
        self.assertEqual(self._main("--parent-pid", "4321"), [])
        self.service.assert_not_called()

    def test_second_start_by_another_program_reports_the_running_console(self) -> None:
        self.console_running = True
        with tempfile.TemporaryDirectory() as folder:
            status = Path(folder) / "status.json"
            self.assertEqual(self._main("--parent-pid", "4321", "--status-file", str(status)), [])
            self.assertEqual(json.loads(status.read_text(encoding="utf-8")), {"url": URL, "pid": None})
        self.pause.assert_not_called()
        self.service.assert_not_called()

    def test_stops_when_the_program_that_started_it_exits(self) -> None:
        steps = mock.Mock()
        with (
            mock.patch.object(webapp, "wait_for_exit", steps.wait),
            mock.patch.object(webapp.os, "_exit", steps.exit),
        ):
            webapp._stop_with(4321, steps.stop_helpers)
        self.assertEqual(steps.mock_calls, [mock.call.wait(4321), mock.call.stop_helpers(), mock.call.exit(0)])

    def test_second_start_from_steamvr_exits_quietly(self) -> None:
        self.console_running = True
        self.assertEqual(self._main("--from-steamvr"), [])
        self.create.assert_not_called()
        self.minimize.assert_called_once_with()
        self.pause.assert_not_called()
        self.assertEqual(self.output, [])

    def test_no_browser_opens_neither_page_nor_overlay(self) -> None:
        for argv in ((), ("--from-steamvr",), ("--parent-pid", "4321")):
            with self.subTest(argv=argv):
                self.setUp()
                self.assertEqual(self._main(*argv, env={"KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "1"}), [])
                self.create.assert_not_called()
                self.create_headset.assert_not_called()
                self.supervisor.start.assert_not_called()

    def test_supervisor_is_stopped_when_the_server_ends(self) -> None:
        self._main()
        self.supervisor.stop.assert_called_once_with()
        self.setUp()
        self.app.run.side_effect = OSError("port in use")
        with (
            mock.patch.object(webapp, "_can_bind", return_value=True),
            mock.patch.object(webapp, "ConsoleService"),
            mock.patch.object(webapp, "create_app", return_value=self.app),
            mock.patch.object(webapp, "create_supervisor", return_value=self.supervisor),
            mock.patch.object(webapp, "create_desktop_subtitles", return_value=None),
            mock.patch.object(webapp.threading, "Timer", side_effect=self._timer),
            mock.patch.dict(os.environ, {"KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "0"}),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(webapp.main([]), 1)
        self.supervisor.stop.assert_called_once_with()

    def test_arguments_come_from_the_command_line(self) -> None:
        self.console_running = True
        with mock.patch.object(webapp.sys, "argv", ["kanshasai-subtitle-renderer.exe", "--from-steamvr"]):
            with (
                mock.patch.object(webapp, "_can_bind", return_value=False),
                mock.patch.object(webapp, "_existing_console", return_value=True),
                mock.patch.object(webapp, "minimize_command_window") as minimize,
                mock.patch.object(webapp.webbrowser, "open") as open_page,
            ):
                self.assertEqual(webapp.main(), 0)
        minimize.assert_called_once_with()
        open_page.assert_not_called()


class AutolaunchSettingTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        folder = create_helper(self.root)
        self.helper = HelperFiles(
            folder / "kanshasai-subtitle-renderer-steamvr-overlay.exe",
            folder / "icon.png",
            folder / "kanshasai-subtitles.vrmanifest",
        )
        (self.root / "kanshasai-subtitle-renderer.exe").write_bytes(b"")
        self.clock = FakeClock()
        self.steamvr = True
        self.helper_run = FakeRun("autolaunch_off", alive=False)
        patcher = mock.patch.object(steamvr_overlay, "start_helper", side_effect=lambda _command: self.helper_run)
        self.start = patcher.start()
        self.addCleanup(patcher.stop)

    def _setting(self) -> AutolaunchSetting:
        return AutolaunchSetting(self.helper, steamvr=lambda: self.steamvr, clock=self.clock, sleep=self.clock.advance)

    def _actions(self) -> list[str]:
        return [call.args[0][2] for call in self.start.call_args_list]

    def test_every_read_returns_what_steamvr_has_now(self) -> None:
        setting = self._setting()
        self.assertTrue(setting.available)
        self.start.assert_not_called()
        # 用户在 SteamVR 自己的设置里来回修改。
        for action, enabled in (("off", False), ("on", True), ("off", False)):
            self.helper_run = FakeRun(f"autolaunch_{action}", alive=False)
            self.assertIs(setting.read(), enabled)
            self.start.assert_called_with(steamvr_overlay.autolaunch_command(self.helper, "query"))
            self.assertTrue(self.helper_run.closed)
        self.assertEqual(self._actions(), ["query"] * 3)

    def test_setting_is_read_only_while_steamvr_runs(self) -> None:
        setting = self._setting()
        self.steamvr = False
        self.assertIsNone(setting.read())
        self.start.assert_not_called()
        self.steamvr = True
        self.assertIs(setting.read(), False)
        self.steamvr = False
        self.assertIsNone(setting.read())
        self.assertEqual(self._actions(), ["query"])

    def test_change_succeeds_only_when_steamvr_kept_it(self) -> None:
        setting = self._setting()
        for enabled, action in ((True, "on"), (False, "off")):
            self.helper_run = FakeRun(f"autolaunch_{action}")
            self.assertTrue(setting.write(enabled))
        self.assertEqual(self._actions(), ["on", "off"])
        for state in ("autolaunch_failed", "openvr_unavailable", "autolaunch_off", None):
            with self.subTest(state=state):
                self.helper_run = FakeRun(state, alive=False)
                self.assertFalse(setting.write(True))

    def test_setting_can_be_read_again_right_after_a_change(self) -> None:
        setting = self._setting()
        self.helper_run = FakeRun("openvr_unavailable", alive=False)
        self.assertIsNone(setting.read())
        self.helper_run = FakeRun("autolaunch_on", alive=False)
        self.assertTrue(setting.write(True))
        self.assertIs(setting.read(), True)

    def test_unknown_setting_is_asked_again_after_a_while(self) -> None:
        setting = self._setting()
        self.helper_run = FakeRun("openvr_unavailable", alive=False)
        for _ in range(3):
            self.assertIsNone(setting.read())
        self.assertEqual(self._actions(), ["query"])
        self.clock.advance(AUTOLAUNCH_RETRY_DELAY)
        self.helper_run = FakeRun("autolaunch_on", alive=False)
        self.assertIs(setting.read(), True)
        self.assertEqual(self._actions(), ["query", "query"])

    def test_helper_that_never_answers_is_ended_after_the_timeout(self) -> None:
        self.helper_run = FakeRun()
        begin = self.clock.now
        self.assertIsNone(self._setting().read())
        self.assertAlmostEqual(self.clock.now - begin, AUTOLAUNCH_TIMEOUT, delta=0.2)
        self.assertTrue(self.helper_run.ended)
        self.assertTrue(self.helper_run.closed)

    def test_helper_that_cannot_be_started_gives_no_answer(self) -> None:
        self.start.side_effect = OSError("missing")
        setting = self._setting()
        self.assertIsNone(setting.read())
        self.assertFalse(setting.write(True))

    def test_setting_needs_the_helper_and_the_console_program(self) -> None:
        self.assertFalse(AutolaunchSetting(None).available)
        self.assertIsNone(AutolaunchSetting(None).read())
        # 从源码运行时没有 exe，SteamVR 启动不了控制台。
        (self.root / "kanshasai-subtitle-renderer.exe").unlink()
        self.assertFalse(self._setting().available)
        self.start.assert_not_called()


class SteamvrApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.setting = mock.Mock(spec=AutolaunchSetting, available=True)
        self.setting.read.return_value = False
        self.setting.write.return_value = True
        service = mock.Mock(status=lambda: {"ok": True}, event_schedule=lambda: {"ok": True, "events": []})
        self.client = webapp.create_app(service, autolaunch=self.setting).test_client()

    def test_state_is_reported(self) -> None:
        for state in (True, False, None):
            with self.subTest(state=state):
                self.setting.read.return_value = state
                response = self.client.get("/api/steamvr")
                self.assertEqual(response.get_json(), {"ok": True, "available": True, "autolaunch": state})
                self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_missing_helper_is_unavailable(self) -> None:
        self.setting.available = False
        self.assertEqual(
            self.client.get("/api/steamvr").get_json(), {"ok": True, "available": False, "autolaunch": None}
        )
        self.setting.read.assert_not_called()
        response = self.client.post("/api/steamvr", json={"autolaunch": True})
        self.assertEqual(response.status_code, 400)
        self.setting.write.assert_not_called()

    def test_change_is_passed_on(self) -> None:
        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                response = self.client.post("/api/steamvr", json={"autolaunch": enabled})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json(), {"ok": True, "available": True, "autolaunch": enabled})
                self.setting.write.assert_called_with(enabled)

    def test_refused_change_says_what_to_do(self) -> None:
        self.setting.write.return_value = False
        response = self.client.post("/api/steamvr", json={"autolaunch": True})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json(), {"ok": False, "error": "SteamVR 没有保存这项设置。\n请启动 SteamVR，然后重试。"}
        )

    def test_invalid_requests_are_rejected(self) -> None:
        for payload in ({}, {"autolaunch": None}, {"autolaunch": "true"}, {"autolaunch": 1}, [True]):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post("/api/steamvr", json=payload).status_code, 400)
        self.assertEqual(self.client.post("/api/steamvr", data="on").status_code, 400)
        self.setting.write.assert_not_called()

    def test_other_hosts_and_origins_are_rejected(self) -> None:
        for method in ("get", "post"):
            response = getattr(self.client, method)("/api/steamvr", base_url="http://evil.example")
            self.assertEqual(response.status_code, 400)
        for origin in ("http://evil.example", "http://localhost:9999", "null"):
            with self.subTest(origin=origin):
                response = self.client.post(
                    "/api/steamvr",
                    json={"autolaunch": True},
                    base_url="http://localhost:17842",
                    headers={"Origin": origin},
                )
                self.assertEqual(response.status_code, 403)
        self.setting.read.assert_not_called()
        self.setting.write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
