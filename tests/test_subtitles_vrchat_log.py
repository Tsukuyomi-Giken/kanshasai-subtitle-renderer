import io
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from typing import Optional
from unittest import mock

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer.live_cache import WORLD_ID  # noqa: E402
from kanshasai_subtitle_renderer.subtitles import vrchat_log  # noqa: E402
from kanshasai_subtitle_renderer.subtitles.vrchat_log import (  # noqa: E402
    MAX_PHASE_LINES,
    READ_CHUNK_BYTES,
    LogReader,
    LogState,
    PhaseLine,
    Visit,
    clock_difference,
    clock_sample,
)

NOW = 1_798_642_500.0
JOIN = f"[Behaviour] Joining {WORLD_ID}:27793~hidden(usr_x)~region(us)"
JOIN_OTHER = "[Behaviour] Joining wrld_00000000-0000-0000-0000-000000000000:1~private(usr_x)"
LEFT = "[Behaviour] OnLeftRoom"
# 真实日志里的地图时间和电脑时间，都是 Unix 时间，来自一台时钟快 0.8 秒的电脑。电脑时间只写到秒。
REAL_LINES = (
    (1798640825.9, 1798640826),
    (1798642449.2, 1798642449),
    (1798642480.5, 1798642481),
    (1798642490.4, 1798642491),
    (1798663264.2, 1798663265),
    (1798663267.5, 1798663268),
)


def log_line(text: str, at: float = NOW) -> str:
    return f"{datetime.fromtimestamp(at):%Y.%m.%d %H:%M:%S} Debug      -  {text}\n"


def phase_line(old: str, new: str, world_now: float, event: int = -1, *, ahead: float = 0.8) -> str:
    """返回电脑时间比地图时间快 ``ahead`` 秒时写出的日志行。"""
    return log_line(f"[LivePhase] {old} -> {new} (now={world_now:.1f}, event={event})", world_now + ahead)


def in_live(*phases: PhaseLine) -> Visit:
    return Visit(True, phases, NOW)


class LogReaderTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / "output_log_2026-12-30_22-20-00.txt"
        self.now = NOW
        self.reader = LogReader(lambda: self.folder, lambda: self.now)

    def write(self, *lines: str, path: Optional[Path] = None) -> None:
        with open(path or self.path, "ab") as stream:
            stream.write("".join(lines).encode("utf-8"))

    def state(self) -> LogState:
        state = self.reader.read()
        assert state is not None
        return state

    def visit(self) -> Optional[Visit]:
        return self.state().visit

    def test_no_folder_no_log_and_a_log_without_a_world(self) -> None:
        self.assertIsNone(LogReader(lambda: self.folder / "missing", lambda: NOW).read())
        (self.folder / "output_log_old.txt").write_text(log_line(JOIN), encoding="utf-8")
        self.assertIsNone(self.reader.read())
        self.write(log_line("starting"))
        self.assertEqual((self.visit(), self.state().clock_difference), (None, None))

    def test_a_visit_from_joining_to_leaving(self) -> None:
        self.write(log_line(JOIN_OTHER), "\n")
        self.assertEqual(self.visit(), Visit(False))
        self.write(log_line(LEFT), log_line(JOIN))
        self.assertEqual(self.visit(), in_live())
        self.write(phase_line("None", "BeforeOpen", NOW - 20))
        first = PhaseLine("None", "BeforeOpen", NOW - 20, -1)
        self.assertEqual(self.visit(), in_live(first))
        self.write(phase_line("BeforeOpen", "ShowBeforeRay", NOW - 10.1, 3))
        second = PhaseLine("BeforeOpen", "ShowBeforeRay", NOW - 10.1, 3)
        self.assertEqual(self.visit(), in_live(first, second))
        self.write(log_line(JOIN))
        self.assertEqual(self.visit(), in_live())
        self.write(log_line(LEFT))
        self.assertEqual(self.visit(), Visit(False))
        self.write(phase_line("None", "ShowBeforeRay", NOW))
        self.assertEqual(self.visit(), Visit(False))

    def test_the_time_of_joining(self) -> None:
        self.write(log_line(JOIN, NOW - 30), log_line(JOIN, NOW - 20.5), phase_line("None", "BeforeOpen", NOW - 10))
        visit = self.visit()
        assert visit is not None
        self.assertEqual(visit.joined_at, NOW - 21)
        self.write("0000.99.99 00:00:00 Debug      -  " + JOIN + "\n")
        self.assertEqual(self.visit(), Visit(True, (), 0.0))

    def test_only_the_last_phase_lines_are_kept(self) -> None:
        self.write(log_line(JOIN), *(phase_line("a", f"b{index}", NOW - 90) for index in range(MAX_PHASE_LINES + 5)))
        visit = self.visit()
        assert visit is not None
        self.assertEqual((len(visit.phases), visit.phases[-1].new), (MAX_PHASE_LINES, f"b{MAX_PHASE_LINES + 4}"))

    def test_windows_line_ends_and_decimal_commas(self) -> None:
        text = log_line(JOIN) + phase_line("None", "ShowBeforeRay", NOW - 9.5, 2).replace(".5,", ",5,")
        self.path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        self.assertEqual(self.visit(), in_live(PhaseLine("None", "ShowBeforeRay", NOW - 9.5, 2)))

    def test_text_that_only_looks_like_a_log_line_is_ignored(self) -> None:
        self.write(log_line(JOIN), phase_line("None", "BeforeOpen", NOW - 20))
        known = self.state()
        good = phase_line("BeforeOpen", "ShowBeforeRay", NOW)
        for bad in (
            "x" + good,
            good.replace("event=-1", "event=-2"),
            good.replace("event=-1", "event=" + "9" * 5000),
            good.replace("now=", "now=-"),
            good.replace("now=", "now=9"),
            good.replace(f"{NOW:.1f}", "nan"),
            good.replace(f"{NOW:.1f}", "1e999"),
            good.replace(f"{NOW:.1f}", "0.0"),
            good.replace("2026.", "0000.").replace("2027.", "0000."),
            good.replace(" Debug", " Debug" + " x" * 3000),
            good.replace("-> Show", "-> 演出"),
            log_line("say: " + LEFT),
            log_line(LEFT + " or not"),
            log_line("[LivePhase] " * 200_000),
            "\0\xff\n",
        ):
            with self.subTest(bad=bad[:120]):
                self.write(bad)
                self.assertEqual(self.state().visit, known.visit)
                self.assertEqual(self.state().clock_difference, known.clock_difference)

    def test_partly_written_lines_are_read_when_they_are_complete(self) -> None:
        text = log_line(JOIN) + "\n" + phase_line("None", "BeforeOpen", NOW - 20) + log_line("演出")
        text += phase_line("BeforeOpen", "ShowBeforeRay", NOW - 10)
        data = text.encode("utf-8")
        for index in range(len(data)):
            with open(self.path, "ab") as stream:
                stream.write(data[index : index + 1])
            visit = self.visit()
            if index < len(data) - 1:
                self.assertLess(0 if visit is None else len(visit.phases), 2)
        visit = self.visit()
        assert visit is not None
        self.assertEqual(visit.phases[1:], (PhaseLine("BeforeOpen", "ShowBeforeRay", NOW - 10, -1),))

    def test_small_chunks_and_long_lines(self) -> None:
        with mock.patch.object(vrchat_log, "READ_CHUNK_BYTES", 7):
            self.write("y" * 5000 + log_line(JOIN), log_line(JOIN), "z" * 5000)
            self.assertEqual(self.visit(), in_live())
            self.write(log_line(LEFT))
            self.assertEqual(self.visit(), in_live())
            self.write(log_line(LEFT))
            self.assertEqual(self.visit(), Visit(False))

    def test_only_added_text_is_read(self) -> None:
        self.write(log_line("x" * 200) * 100, log_line(JOIN))
        self.state()
        self.write(log_line(LEFT))
        with mock.patch.object(vrchat_log.WorldTracker, "feed") as feed:
            self.state()
            self.state()
        feed.assert_called_once_with(log_line(LEFT).encode("utf-8"))

    def test_shorter_replaced_and_newer_files_start_over(self) -> None:
        self.write(log_line(JOIN), phase_line("None", "BeforeOpen", NOW - 20))
        self.assertIsNotNone(self.state().clock_difference)
        self.path.write_text(log_line(JOIN), encoding="utf-8")
        self.assertEqual((self.visit(), self.state().clock_difference), (in_live(), None))
        other = self.folder / "other"
        other.write_text("\n" * 500 + log_line(JOIN_OTHER), encoding="utf-8")
        os.replace(other, self.path)
        self.assertEqual(self.visit(), Visit(False))
        newer = self.folder / "output_log_2026-12-31_00-00-01.txt"
        self.write(log_line("starting"), path=newer)
        self.write(log_line(JOIN))
        self.assertIsNone(self.visit())
        newer.unlink()
        self.assertEqual(self.visit(), in_live())
        self.path.unlink()
        self.assertIsNone(self.reader.read())

    def test_an_unreadable_log_keeps_the_last_state(self) -> None:
        self.write(log_line(JOIN))
        known = self.state()
        with mock.patch("builtins.open", side_effect=PermissionError):
            self.assertEqual(self.reader.read(), known)

    def test_the_file_is_closed_and_only_read(self) -> None:
        self.write(log_line(JOIN))
        with mock.patch("builtins.open", wraps=open) as opened:
            self.state()
        opened.assert_called_once_with(self.path, "rb")
        os.rename(self.path, self.folder / "renamed")

    def test_a_long_log_is_read_only_once(self) -> None:
        # 要比一次读取的上限长几倍，这样第一次会分几段读。
        filler = log_line("[Behaviour] OnPlayerJoined [x]") * (READ_CHUNK_BYTES * 4 // 50)
        phase = PhaseLine("None", "ShowBeforeRay", NOW - 900, 0)
        self.write(log_line(JOIN), phase_line("None", "ShowBeforeRay", NOW - 900, 0), filler)
        size = self.path.stat().st_size
        self.assertGreater(size, READ_CHUNK_BYTES * 3)
        read: list[int] = []

        class CountingFile(io.FileIO):
            def read(self, size: Optional[int] = -1, /) -> bytes:
                data = super().read(size)
                read.append(len(data))
                return data

        # 按读取的字节数判断，不计时：耗时取决于机器，慢的 CI 机器会误报。
        with mock.patch("builtins.open", CountingFile):
            self.assertEqual(self.visit(), in_live(phase))
            self.assertEqual(sum(read), size)
            self.assertLessEqual(max(read), READ_CHUNK_BYTES)
            read.clear()
            self.assertEqual(self.visit(), in_live(phase))
            self.assertEqual(sum(read), 0)
        added = log_line(LEFT)
        self.write(added)
        with mock.patch("builtins.open", CountingFile):
            self.assertEqual(self.visit(), Visit(False))
        self.assertEqual(sum(read), len(added.encode("utf-8")))


class ClockDifferenceTest(unittest.TestCase):
    @staticmethod
    def difference(lines: tuple[tuple[float, int], ...], read_after: float = 3600) -> float:
        samples = [clock_sample(datetime.fromtimestamp(at), now, at + read_after) for now, at in lines]
        difference = clock_difference(sample for sample in reversed(samples) if sample is not None)
        assert difference is not None
        return difference

    def test_no_lines(self) -> None:
        self.assertIsNone(clock_difference([]))

    def test_one_line_is_right_within_half_a_second(self) -> None:
        for ahead in (-7200.3, -0.7, 0.0, 0.8, 0.99, 65.4):
            for step in range(20):
                now = round(NOW + step * 0.1, 1)
                with self.subTest(ahead=ahead, now=now):
                    self.assertAlmostEqual(self.difference(((now, int(now + ahead)),)), ahead, delta=0.56)

    def test_real_lines_narrow_it(self) -> None:
        self.assertAlmostEqual(self.difference(REAL_LINES), 0.8, delta=0.05)
        self.assertAlmostEqual(self.difference(REAL_LINES[:4]), 0.7, delta=0.15)

    def test_the_time_of_reading_is_a_limit(self) -> None:
        self.assertAlmostEqual(self.difference(((NOW + 0.5, int(NOW) + 1),), read_after=0.4), 0.7, delta=0.001)
        # 写入和读取之间把电脑时间调慢了，读取时间就不能作为上限。
        self.assertAlmostEqual(self.difference(((NOW, int(NOW)),), read_after=-5), 0.5, delta=0.001)

    def test_lines_from_before_a_clock_change_do_not_count(self) -> None:
        old = tuple((now, at + 30) for now, at in REAL_LINES[:4])
        self.assertAlmostEqual(self.difference(old + REAL_LINES[4:]), 1.15, delta=0.001)

    def test_far_off_times_are_refused(self) -> None:
        for now in (0.0, NOW - 90_000, NOW + 90_000, 99_999_999_999.0):
            self.assertIsNone(clock_sample(datetime.fromtimestamp(NOW), now, NOW))
        self.assertIsNone(clock_sample(datetime.min, NOW, NOW))

    @unittest.skipUnless(hasattr(time, "tzset"), "the time zone can only be changed on Unix")
    def test_daylight_saving(self) -> None:
        self.addCleanup(time.tzset)
        zone = mock.patch.dict(os.environ, {"TZ": "America/New_York"})
        zone.start()
        self.addCleanup(zone.stop)
        time.tzset()
        # 夏令时从 2026-03-08 07:00 UTC 开始，到 2026-11-01 06:00 UTC 结束。
        for change in (1772953200, 1793512800):
            for seconds in (-3600, -1800, -1, 0, 1, 1800, 3599):
                at = change + seconds
                with self.subTest(at=at):
                    self.assertAlmostEqual(self.difference(((at - 0.3, at),)), 0.8, delta=0.001)


if __name__ == "__main__":
    unittest.main()
