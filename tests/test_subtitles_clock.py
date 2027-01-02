import os
import sys
import tempfile
import unittest
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from unittest import mock

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer import live_cache  # noqa: E402
from kanshasai_subtitle_renderer.live_cache import InstalledShow  # noqa: E402
from kanshasai_subtitle_renderer.service import ConsoleService  # noqa: E402
from kanshasai_subtitle_renderer.specs import LIVE_EVENT_DURATION_SECONDS  # noqa: E402
from kanshasai_subtitle_renderer.subtitles.clock import ShowClock, read_clock, start_in_world  # noqa: E402
from kanshasai_subtitle_renderer.subtitles.vrchat_log import PhaseLine  # noqa: E402
from tests.live_cache_files import OFFICIAL_TIMES, CacheTestCase, scene  # noqa: E402

START = 1_800_000_000.0
AHEAD = 7.0
JOIN = f"[Behaviour] Joining {live_cache.WORLD_ID}:27793~hidden(usr_x)~region(us)"
JOIN_OTHER = "[Behaviour] Joining wrld_00000000-0000-0000-0000-000000000000:1~private(usr_x)"
LEFT = "[Behaviour] OnLeftRoom"
EVENTS = (START, START + 86400)
SCHEDULED = InstalledShow("schedule", START, None, EVENTS)
OFFICIAL = InstalledShow("official", None, None, EVENTS)
DEBUG = InstalledShow("debug", None, 217.7, EVENTS)


def log_line(text: str, at: float = START) -> str:
    return f"{datetime.fromtimestamp(at):%Y.%m.%d %H:%M:%S} Debug      -  {text}\n"


def phase_line(old: str, new: str, world_now: float, event: int, ahead: float = AHEAD) -> str:
    """返回电脑时间比地图时间快 ``ahead`` 秒时写出的日志行。"""
    return log_line(f"[LivePhase] {old} -> {new} (now={world_now:.1f}, event={event})", world_now + ahead)


class ReadClockTest(unittest.TestCase):
    def test_states_and_positions(self) -> None:
        end = START + LIVE_EVENT_DURATION_SECONDS
        for start, now, state, position in (
            (None, START, "unknown", None),
            (START, START - 60, "before", -60.0),
            (START, START, "running", 0.0),
            (START, START + 217.7, "running", 217.7),
            (START, end - 0.01, "running", 3337.957),
            (START, end + 1, "ended", 3338.967),
        ):
            with self.subTest(state=state, position=position):
                reading = read_clock(start, now)
                self.assertEqual((reading.state, reading.position), (state, position))


class StartInWorldTest(unittest.TestCase):
    """每行是（旧阶段，新阶段，START 之后的秒数，场次编号）。"""

    def assert_start(
        self,
        show: InstalledShow,
        lines: Sequence[tuple[str, str, float, int]],
        expected: Optional[float],
        *,
        now: Optional[float] = None,
    ) -> None:
        """``now`` 是此刻，也是 START 之后的秒数；不写时是最后一行的时间。"""
        phases = [PhaseLine(old, new, START + at, event) for old, new, at, event in lines]
        start = start_in_world(show, phases, phases[-1].now if now is None else START + now)
        if expected is None:
            self.assertIsNone(start)
        else:
            assert start is not None
            self.assertAlmostEqual(start - START, expected, places=3)

    def test_planned_shows(self) -> None:
        day = 86400
        for show in (SCHEDULED, OFFICIAL, DEBUG):
            with self.subTest(mode=show.mode):
                self.assert_start(show, [("None", "DoorsOpen", -7000, 0)], 0)
                self.assert_start(show, [("None", "DoorsOpen", -100, 0), ("DoorsOpen", "ShowBeforeRay", 0.2, 0)], 0)
                self.assert_start(show, [("None", "ShowBeforeRay", day + 1000, 1)], day)
                self.assert_start(show, [("None", "ShowRay", 3337.9, 0)], 0)
                self.assert_start(show, [("None", "PostShow", 4000, 0)], 0)
                next_show = None if show is DEBUG else day
                self.assert_start(
                    show, [("None", "PostShow", 4000, 0), ("PostShow", "BeforeOpen", 12000, -1)], next_show
                )
        self.assert_start(SCHEDULED, [("None", "BeforeOpen", -9000, -1)], 0)
        self.assert_start(SCHEDULED, [("None", "BeforeOpen", 9 * day, -1)], day)
        self.assert_start(DEBUG, [("None", "BeforeOpen", -9000, -1)], None)

    def test_a_show_outside_the_planned_times(self) -> None:
        # 演出分别在附近没有场次时、开门后和一场结束后开始。
        for old, now, event in (("BeforeOpen", 20_000, -1), ("DoorsOpen", -50, 0), ("PostShow", 4000, 0)):
            with self.subTest(old=old):
                lines = [("None", old, now - 10, event), (old, "ShowBeforeRay", now, event)]
                self.assert_start(DEBUG, lines, now - 217.8)
                if old != "DoorsOpen":
                    self.assert_start(SCHEDULED, lines, None)

    def test_a_running_show_with_an_unknown_start_is_known_from_the_ray_line(self) -> None:
        lines = [("None", "ShowBeforeRay", 20_000, -1)]
        for show in (SCHEDULED, DEBUG):
            self.assert_start(show, lines, None)
            self.assert_start(show, [*lines, ("ShowBeforeRay", "ShowRay", 20_500, -1)], 20_500 - 2306.667)
            self.assert_start(show, [*lines, ("ShowBeforeRay", "ShowRay", 20_000.2, -1)], None)
            self.assert_start(show, [("None", "ShowRay", 20_000, -1)], None)

    def test_the_ray_line_corrects_a_planned_show_only_a_little(self) -> None:
        begin = ("None", "ShowBeforeRay", 100, 0)
        for ray, expected in (
            (2306.6, 0),
            (2306.8, 0),
            (2307.6, 0.933),
            (2305.7, -0.967),
            (2307.7, 0),
            (2305.6, 0),
            (2300, 0),
            (2366.667, 0),
        ):
            for show in (SCHEDULED, OFFICIAL, DEBUG):
                with self.subTest(ray=ray, mode=show.mode):
                    self.assert_start(show, [begin, ("ShowBeforeRay", "ShowRay", ray, 0)], expected)

    def test_the_ray_line_corrects_a_show_outside_the_planned_times(self) -> None:
        begin = [("None", "BeforeOpen", 19_990, -1), ("BeforeOpen", "ShowBeforeRay", 20_000, -1)]
        self.assert_start(DEBUG, [*begin, ("ShowBeforeRay", "ShowRay", 22_100, -1)], 22_100 - 2306.667)

    def test_a_show_that_begins_after_the_ray_line(self) -> None:
        late = replace(DEBUG, pm_time=2500.0)
        begin = [("None", "BeforeOpen", 19_990, -1), ("BeforeOpen", "ShowBeforeRay", 20_000, -1)]
        for quick in (20_000.2, 20_005):
            self.assert_start(late, [*begin, ("ShowBeforeRay", "ShowRay", quick, -1)], 20_000 - 2500.1)
        joined = [("None", "ShowBeforeRay", 2500, 0), ("ShowBeforeRay", "ShowRay", 2503, 0)]
        self.assert_start(SCHEDULED, joined, 0)

    def test_the_show_starts_again(self) -> None:
        lines = [("BeforeOpen", "ShowBeforeRay", 20_000, -1), ("ShowBeforeRay", "ShowRay", 22_088.9, -1)]
        self.assert_start(DEBUG, [*lines, ("ShowRay", "ShowBeforeRay", 22_500, -1)], 22_500 - 217.8)
        again = [("None", "ShowRay", 2500, 0), ("ShowRay", "ShowBeforeRay", 2600, 0)]
        self.assert_start(DEBUG, again, 2600 - 217.8)

    def test_the_show_starts_again_before_the_ray_line(self) -> None:
        # 演出在 21_000 再次开始，日志里没有新的一行。
        begin = [("None", "BeforeOpen", 19_990, -1), ("BeforeOpen", "ShowBeforeRay", 20_000, -1)]
        due = 20_000 - 217.8 + 2306.567
        self.assert_start(DEBUG, begin, 20_000 - 217.8, now=due + 9.9)
        self.assert_start(DEBUG, begin, None, now=due + 10.1)
        ray = ("ShowBeforeRay", "ShowRay", due + 1000.1, -1)
        self.assert_start(DEBUG, [*begin, ray], 21_000 - 217.8)
        self.assert_start(DEBUG, [*begin, ray], 21_000 - 217.8, now=due + 1100)
        self.assert_start(SCHEDULED, [("None", "ShowBeforeRay", 100, 0)], 0, now=2400)

    def test_leaving_the_show_phases_ends_the_show(self) -> None:
        duration = LIVE_EVENT_DURATION_SECONDS
        for new in ("BeforeOpen", "DoorsOpen", "PostShow"):
            with self.subTest(new=new):
                self.assert_start(
                    DEBUG, [("BeforeOpen", "ShowBeforeRay", 0, -1), ("ShowBeforeRay", new, 9, -1)], 9 - duration
                )
                self.assert_start(DEBUG, [("None", "ShowRay", 0, -1), ("ShowRay", new, 9, -1)], 9 - duration)
        self.assert_start(SCHEDULED, [("None", "ShowRay", 3000, 0), ("ShowRay", "PostShow", duration + 0.1, 0)], 0)


class ShowClockTest(unittest.TestCase):
    """电脑时间比地图时间快 AHEAD 秒。"""

    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / "output_log_2027-01-15_16-00-00.txt"
        self.show: Optional[InstalledShow] = SCHEDULED
        self.world_now = START
        self.vrchat_started: Optional[float] = 0.0
        self.can_see_vrchat = True
        self.clock = ShowClock(
            installed_show=lambda: self.show,
            now=lambda: self.world_now + AHEAD,
            log_folder=lambda: self.folder,
            vrchat_started=lambda: self.vrchat_started,
            can_see_vrchat=lambda: self.can_see_vrchat,
        )

    def write(self, *lines: str) -> None:
        with open(self.path, "a", encoding="utf-8") as stream:
            stream.writelines(lines)

    def phase(self, old: str, new: str, event: int = -1) -> None:
        self.write(phase_line(old, new, self.world_now, event))

    def assert_clock(self, state: str, position: Optional[float] = None, delta: float = 0.06) -> None:
        values = self.clock.describe()
        self.assertEqual(list(values), ["state", "position", "duration", "in_world"])
        self.assertEqual((values["state"], values["duration"]), (state, LIVE_EVENT_DURATION_SECONDS))
        if position is None:
            self.assertIsNone(values["position"])
        else:
            self.assertAlmostEqual(values["position"], position, delta=delta)

    def test_planned_show_from_joining_to_the_end(self) -> None:
        self.world_now = START - 100
        self.write(log_line(JOIN_OTHER, self.world_now))
        self.assert_clock("unknown")
        self.write(log_line(JOIN, self.world_now))
        self.assert_clock("before", -100 + AHEAD)
        self.phase("None", "DoorsOpen", 0)
        self.assert_clock("before", -100)
        self.world_now = START + 1
        self.assert_clock("running", 1)
        self.phase("DoorsOpen", "ShowBeforeRay", 0)
        self.assert_clock("running", 1)
        self.world_now = START + LIVE_EVENT_DURATION_SECONDS + 1
        self.assert_clock("ended", LIVE_EVENT_DURATION_SECONDS + 1)
        self.write(log_line(LEFT, self.world_now))
        self.assert_clock("unknown")

    def test_a_refused_correction_is_reported_once(self) -> None:
        self.write(log_line(JOIN, self.world_now))
        self.phase("None", "ShowBeforeRay", 0)
        self.assert_clock("running", 0)
        self.world_now = START + 2366.7
        self.phase("ShowBeforeRay", "ShowRay", 0)
        with self.assertLogs("kanshasai_subtitle_renderer.subtitles.clock", "WARNING") as logs:
            self.assert_clock("running", 2366.7)
            self.assert_clock("running", 2366.7)
        self.assertEqual(len(logs.output), 1)
        self.assertIn("相差 60.0 秒", logs.output[0])

    def test_in_world_only_while_the_user_is_in_the_live_world(self) -> None:
        def in_world() -> bool:
            return self.clock.describe()["in_world"]

        self.show = DEBUG
        self.assertIs(in_world(), False)
        self.write(log_line(JOIN_OTHER, self.world_now))
        self.assertIs(in_world(), False)
        self.write(log_line(JOIN, self.world_now))
        self.assertIs(in_world(), True)
        # 演出还没开始，没有进度。
        self.phase("None", "BeforeOpen")
        self.assert_clock("unknown")
        self.assertIs(in_world(), True)
        self.phase("BeforeOpen", "ShowBeforeRay")
        self.assertIs(in_world(), True)
        self.vrchat_started = None
        self.assertIs(in_world(), False)
        self.vrchat_started = 0.0
        self.write(log_line(LEFT, self.world_now))
        self.assertIs(in_world(), False)

    def test_unreadable_cache_is_reported_once_the_world_has_loaded(self) -> None:
        self.show = None
        self.assert_clock("unknown")
        self.write(log_line(JOIN, self.world_now))
        # 第一次进入时，VRChat 还在下载缓存。
        self.assert_clock("unknown")
        self.phase("None", "BeforeOpen")
        self.assert_clock("no_cache")

    def test_joining_late(self) -> None:
        self.world_now = START + 1000
        self.write(log_line(JOIN, self.world_now))
        self.assert_clock("unknown")
        self.phase("None", "ShowBeforeRay", 0)
        self.assert_clock("running", 1000)

    def test_a_show_outside_the_planned_times_and_entering_again(self) -> None:
        self.show = DEBUG
        for _ in range(2):
            self.write(log_line(JOIN, self.world_now))
            self.phase("None", "BeforeOpen")
            self.assert_clock("unknown")
            self.world_now += 20
            self.phase("BeforeOpen", "ShowBeforeRay")
            self.assert_clock("running", 217.8)
            self.world_now += 100
            self.assert_clock("running", 317.8)
            self.write(log_line(LEFT, self.world_now))
            self.assert_clock("unknown")
        self.write(log_line(JOIN, self.world_now))
        self.phase("BeforeOpen", "ShowBeforeRay")
        self.world_now += 2306.567 - 217.7
        self.phase("ShowBeforeRay", "ShowRay")
        self.world_now += LIVE_EVENT_DURATION_SECONDS - 2306.567 + 217.7
        self.assert_clock("ended", LIVE_EVENT_DURATION_SECONDS + 217.8)

    def test_a_pc_clock_that_is_hours_wrong(self) -> None:
        self.world_now = START + 40
        ahead = AHEAD + 7200
        clock = ShowClock(
            installed_show=lambda: SCHEDULED,
            now=lambda: self.world_now + ahead,
            log_folder=lambda: self.folder,
            vrchat_started=lambda: 0.0,
        )
        self.write(log_line(JOIN), phase_line("None", "ShowBeforeRay", self.world_now, 0, ahead))
        self.assertAlmostEqual(clock.describe()["position"], 40, delta=0.06)

    def test_the_cache_is_not_searched_outside_the_live_world(self) -> None:
        show = mock.Mock(return_value=SCHEDULED)
        clock = ShowClock(
            installed_show=show,
            now=lambda: START,
            log_folder=lambda: self.folder,
            vrchat_started=lambda: self.vrchat_started,
            can_see_vrchat=lambda: True,
        )
        self.write(log_line(LEFT, START))
        self.assertEqual(clock.describe()["state"], "unknown")
        self.vrchat_started = None
        self.assertEqual(clock.describe()["state"], "unknown")
        show.assert_not_called()

    def test_a_cache_changed_during_a_show_matters_only_on_the_next_visit(self) -> None:
        self.world_now = START + 100
        self.write(log_line(JOIN, self.world_now + AHEAD))
        self.phase("None", "ShowBeforeRay", 0)
        self.assert_clock("running", 100)
        # 缓存正在写入，读不出来。
        self.show = None
        self.world_now += 10
        self.assert_clock("running", 110)
        later = START + 7200
        self.show = replace(SCHEDULED, start=later, events=(later, EVENTS[1]), replaced_at=self.world_now + AHEAD)
        self.world_now += 10
        self.assert_clock("running", 120)
        self.write(log_line(LEFT, self.world_now + AHEAD), log_line(JOIN, self.world_now + AHEAD))
        self.phase("None", "BeforeOpen")
        self.assert_clock("before", START + 120 - later)

    def test_a_cache_written_after_joining_is_not_used(self) -> None:
        self.world_now = START + 100
        self.write(log_line(JOIN, self.world_now + AHEAD))
        self.show = replace(SCHEDULED, replaced_at=self.world_now + AHEAD + 5)
        self.assert_clock("unknown")
        self.phase("None", "ShowBeforeRay", 0)
        self.assert_clock("unknown")
        self.show = replace(SCHEDULED, replaced_at=self.world_now + AHEAD - 5)
        self.assert_clock("running", 100)

    def test_a_cache_downloaded_after_joining_is_used(self) -> None:
        self.show = None
        self.world_now = START - 100
        self.write(log_line(JOIN, self.world_now + AHEAD))
        self.assert_clock("unknown")
        self.show = OFFICIAL
        self.world_now += 10
        self.phase("None", "DoorsOpen", 0)
        self.assert_clock("before", -90)

    def test_without_a_log_vrchat_must_run(self) -> None:
        self.world_now = START + 100
        for show in (SCHEDULED, OFFICIAL):
            with self.subTest(mode=show.mode):
                self.show = show
                self.vrchat_started = None
                self.assert_clock("unknown")
                # 刚启动，还没有进入第一个世界。
                self.vrchat_started = self.world_now + AHEAD - 20
                self.assert_clock("unknown")
                self.vrchat_started = self.world_now + AHEAD - 90
                self.assert_clock("running", 100 + AHEAD)

    def test_a_system_that_cannot_see_vrchat(self) -> None:
        self.vrchat_started = None
        self.can_see_vrchat = False
        self.world_now = START + 100
        self.assert_clock("running", 100 + AHEAD)
        # 日志可能是上一次运行留下的。
        self.write(log_line(JOIN, self.world_now), phase_line("None", "ShowBeforeRay", self.world_now, 0))
        self.assert_clock("unknown")

    def test_vrchat_is_not_running(self) -> None:
        self.write(log_line(JOIN, self.world_now))
        self.phase("None", "ShowBeforeRay", 0)
        self.assert_clock("running", 0)
        self.vrchat_started = None
        self.assert_clock("unknown")

    def test_without_a_log_the_pc_clock_counts(self) -> None:
        self.world_now = START + 5
        for show, state, position in (
            (SCHEDULED, "running", 5 + AHEAD),
            (OFFICIAL, "running", 5 + AHEAD),
            (DEBUG, "unknown", None),
            (None, "unknown", None),
        ):
            with self.subTest(mode=show and show.mode):
                self.show = show
                self.assert_clock(state, position)
        self.show = OFFICIAL
        self.world_now = START + 5000
        self.assert_clock("before", 5000 - 86400 + AHEAD)
        self.world_now = START + 100_000
        self.assert_clock("ended", 13_600 + AHEAD)
        self.show = SCHEDULED
        self.world_now = START + 5000
        self.assert_clock("ended", 5000 + AHEAD)

    def test_a_log_that_says_nothing_about_this_run(self) -> None:
        self.world_now = START + 5
        self.write(log_line("starting", self.world_now))
        self.assert_clock("running", 5 + AHEAD)
        # VRChat 刚启动，还没有进入第一个世界。
        self.vrchat_started = self.world_now + AHEAD - 20
        self.assert_clock("unknown")
        self.vrchat_started = self.world_now + AHEAD - 90
        self.assert_clock("running", 5 + AHEAD)
        self.vrchat_started = 0.0
        self.write(log_line(JOIN_OTHER, self.world_now))
        self.assert_clock("unknown")
        os.utime(self.path, (START - 100, START - 100))
        self.vrchat_started = START - 95
        self.assert_clock("unknown")
        self.vrchat_started = START - 80
        self.assert_clock("running", 5 + AHEAD)
        self.show = DEBUG
        self.assert_clock("unknown")

    def test_many_threads(self) -> None:
        self.write(log_line(JOIN, self.world_now))
        self.phase("None", "ShowBeforeRay", 0)
        with ThreadPoolExecutor(8) as pool:
            positions = [value["position"] for value in pool.map(lambda _: self.clock.describe(), range(200))]
        self.assertEqual(len(set(positions)), 1)
        self.assertAlmostEqual(positions[0], 0, delta=0.06)


class InstalledShowTest(CacheTestCase):
    """控制台从缓存文件得到的开演设置。文件内容怎么读，由 test_live_cache.py 检查。"""

    def setUp(self) -> None:
        super().setUp()
        self.cache_root.mkdir()
        self.service = ConsoleService(run_dir=self.root, config_path=self.root / "config.json")
        self.service.set_cache_location(str(self.cache_root))

    def test_replaced_at_is_the_time_the_file_was_written(self) -> None:
        start = datetime(2027, 2, 3, 12, 5, tzinfo=timezone.utc).timestamp()
        for raw, expected in (
            (
                scene(first_event="2027/02/03 21:05:00"),
                InstalledShow("schedule", start, None, (start, *OFFICIAL_TIMES[1:]), replaced_at=START),
            ),
            (
                scene(pm_time=217.7, active=b"\1"),
                InstalledShow("debug", None, 217.7, OFFICIAL_TIMES, replaced_at=START),
            ),
            (scene(), InstalledShow("official", None, None, OFFICIAL_TIMES)),
        ):
            with self.subTest(mode=expected.mode):
                self.write_live(raw)
                os.utime(self.live, (START, START))
                # 每次新建服务，因为这几个文件的大小和时间相同。
                service = ConsoleService(run_dir=self.root, config_path=self.root / "config.json")
                self.assertEqual(service.installed_show(), expected)

    def test_missing_or_damaged_cache_gives_nothing(self) -> None:
        self.assertIsNone(self.service.installed_show())
        self.write_live()
        data = bytearray(self.live.read_bytes())
        data[2000] ^= 1
        self.live.write_bytes(data)
        self.assertIsNone(self.service.installed_show())

    def test_cache_is_read_again_only_after_it_changes(self) -> None:
        self.write_live(scene(first_event="2027/02/03 21:05:00"))
        first = self.service.installed_show()
        with mock.patch.object(live_cache, "parse_layout", side_effect=AssertionError("read again")):
            self.assertIs(self.service.installed_show(), first)
        self.write_live(scene(first_event="2027/02/03 21:06:00"))
        os.utime(self.live, ns=(1, 1))
        second = self.service.installed_show()
        assert first is not None and second is not None
        assert first.start is not None and second.start is not None
        self.assertEqual(second.start - first.start, 60)


if __name__ == "__main__":
    unittest.main()
