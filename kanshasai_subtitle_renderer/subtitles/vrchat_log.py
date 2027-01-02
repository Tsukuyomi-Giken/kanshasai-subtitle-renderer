"""从 VRChat 的日志里读出用户在哪个世界，以及 Live 地图的演出阶段。只读日志，不会碰到游戏进程。

任何世界都能往日志里写任意文字，所以只接受格式完全相符、数值合理的行。日志里的玩家名称和编号一律不保留。
"""

from __future__ import annotations

import os
import re
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Optional

from ..live_cache import WORLD_ID

# 下面是 Live 地图的固定行为，取自地图的脚本和时间轴。更新地图版本时要重新确认。
# 阶段记录的样子："[LivePhase] BeforeOpen -> ShowBeforeRay (now=1798642490.4, event=-1)"。
# now 是地图使用的网络时间。event 是场次编号，包括正在进行、两小时内开始或两小时内结束的场次；都没有时是 -1。
NO_PHASE = "None"  # 进入地图后，第一行的旧阶段。
SHOW_BEFORE_RAY = "ShowBeforeRay"
SHOW_RAY = "ShowRay"
SHOW_PHASES = frozenset({SHOW_BEFORE_RAY, SHOW_RAY})
RAY_SECONDS = 2306.567  # 演出进行到这一秒时，ShowBeforeRay 变成 ShowRay。
QUICK_LINE_SECONDS = 2.0  # 从上面那一秒之后开始的演出，也会先短暂写出 ShowBeforeRay。
PHASE_DELAY_SECONDS = 0.1  # 地图每 0.2 秒检查一次阶段，所以记录平均晚这么多。
NOW_ROUNDING_SECONDS = 0.05  # now 只写到 0.1 秒。

LOG_TIME_FORMAT = "%Y.%m.%d %H:%M:%S"
MAX_CLOCK_DIFFERENCE_SECONDS = 86400.0
MAX_CLOCK_SAMPLES = 64
MAX_LINE_BYTES = 1024
MAX_PHASE_LINES = 64
READ_CHUNK_BYTES = 1024 * 1024

_LOG_NAME = re.compile(r"output_log_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d\.txt")
_MARKER = re.compile(rb"\[(?:LivePhase\] |Behaviour\] (?:Joining wrld_|OnLeftRoom))")
_LINE = re.compile(
    rb"(?P<time>\d{4}\.\d\d\.\d\d \d\d:\d\d:\d\d) \w{1,20} +-  "
    rb"(?:\[Behaviour\] Joining (?P<world>wrld_[\w-]+).*"
    rb"|\[Behaviour\] (?P<left>OnLeftRoom)"
    rb"|\[LivePhase\] (?P<old>\w{1,32}) -> (?P<new>\w{1,32})"
    rb" \(now=(?P<now>\d{1,11}(?:[.,]\d{1,6})?), event=(?P<event>-1|\d{1,3})\))\s*"
)


@dataclass(frozen=True)
class PhaseLine:
    """Live 地图在地图时间 ``now`` 从一个阶段进入另一个阶段。"""

    old: str
    new: str
    now: float
    event: int


@dataclass(frozen=True)
class Visit:
    """用户所在的世界。Live 地图载入完成之前，``phases`` 是空的。

    ``joined_at`` 是进入 Live 地图的电脑时间，只精确到秒。在其他世界时是 0。
    """

    in_live_world: bool
    phases: tuple[PhaseLine, ...] = ()
    joined_at: float = 0.0


@dataclass(frozen=True)
class LogState:
    """日志目前的内容。日志还没写出所在的世界时，``visit`` 是 None。

    ``clock_difference`` 是电脑时间减去地图时间。``written_at`` 是最后一次写入日志的电脑时间。
    """

    visit: Optional[Visit]
    clock_difference: Optional[float]
    written_at: float


@dataclass(frozen=True)
class ClockSample:
    """由一行日志得出的“电脑时间减去地图时间”的上限和下限。"""

    low: float
    high: float


def _join_time(text: bytes) -> float:
    """返回日志行的电脑时间，读不出来时返回 0。

    夏令时结束时，同一个当地时间会出现两次，这里取较早的一次。算早了只会少显示字幕，算晚了可能用错缓存。
    """
    try:
        return datetime.strptime(text.decode("ascii"), LOG_TIME_FORMAT).timestamp()
    except (OverflowError, OSError, ValueError):
        return 0.0


def clock_sample(logged: datetime, world_now: float, read_at: float) -> Optional[ClockSample]:
    """比较一行日志里的电脑时间和地图时间。``read_at`` 是读到这一行的时间。

    日志的电脑时间只写到秒，所以一行只能给出一个范围，多行合起来才准。
    """
    try:
        # 夏令时结束时，同一个当地时间会出现两次，取接近地图时间的一次。
        moments = [logged.replace(fold=fold).timestamp() for fold in (0, 1)]
    except (OverflowError, OSError, ValueError):
        return None
    written = min(moments, key=lambda moment: abs(moment - world_now))
    if abs(written - world_now) > MAX_CLOCK_DIFFERENCE_SECONDS:
        return None
    latest = min(written + 1, read_at) if read_at >= written else written + 1
    return ClockSample(written - world_now - NOW_ROUNDING_SECONDS, latest - world_now + NOW_ROUNDING_SECONDS)


def clock_difference(samples: Iterable[ClockSample]) -> Optional[float]:
    """取各个范围的交集，得到电脑时间减去地图时间。``samples`` 从新到旧排列。

    遇到没有交集的范围就停下：那是调整电脑时间之前的记录，已经不适用。
    """
    known: Optional[ClockSample] = None
    for sample in samples:
        if known is not None:
            sample = ClockSample(max(known.low, sample.low), min(known.high, sample.high))
            if sample.low > sample.high:
                break
        known = sample
    return None if known is None else (known.low + known.high) / 2


def _marked_lines(data: bytes) -> Iterator[bytes]:
    """先快速挑出可能有用的行，再逐行仔细检查，因为日志可能很大。``data`` 里都是完整的行。"""
    for marker in _MARKER.finditer(data):
        start = data.rfind(b"\n", max(0, marker.start() - MAX_LINE_BYTES), marker.start()) + 1
        end = data.find(b"\n", marker.end(), marker.end() + MAX_LINE_BYTES)
        if 0 <= end - start <= MAX_LINE_BYTES:
            yield data[start:end]


class WorldTracker:
    def __init__(self, now: Callable[[], float]) -> None:
        self._now = now
        self._samples: deque[ClockSample] = deque(maxlen=MAX_CLOCK_SAMPLES)
        self.visit: Optional[Visit] = None

    @property
    def clock_difference(self) -> Optional[float]:
        return clock_difference(reversed(self._samples))

    def feed(self, data: bytes) -> None:
        for line in _marked_lines(data):
            match = _LINE.fullmatch(line)
            if match is None:
                continue
            if match["world"] is not None:
                in_live_world = match["world"].decode("ascii") == WORLD_ID
                self.visit = Visit(in_live_world, joined_at=_join_time(match["time"]) if in_live_world else 0.0)
            elif match["left"] is not None:
                self.visit = Visit(False)
            elif self.visit is not None and self.visit.in_live_world:
                self._add_phase(self.visit, match)

    def _add_phase(self, visit: Visit, match: re.Match[bytes]) -> None:
        try:
            logged = datetime.strptime(match["time"].decode("ascii"), LOG_TIME_FORMAT)
        except ValueError:
            return
        world_now = float(match["now"].replace(b",", b"."))
        sample = clock_sample(logged, world_now, self._now())
        if sample is None:
            return
        self._samples.append(sample)
        line = PhaseLine(match["old"].decode("ascii"), match["new"].decode("ascii"), world_now, int(match["event"]))
        self.visit = replace(visit, phases=(*visit.phases, line)[-MAX_PHASE_LINES:])


def _newest_log(folder: Path) -> Optional[Path]:
    """文件名里有启动时间，按名称排序就是按时间排序。"""
    try:
        names = [name for name in os.listdir(folder) if _LOG_NAME.fullmatch(name)]
    except OSError:
        return None
    return folder / max(names) if names else None


class LogReader:
    """每次只读最新日志里新增的部分。同一时间只能在一个线程里使用。"""

    def __init__(self, folder: Callable[[], Path], now: Callable[[], float]) -> None:
        self._folder = folder
        self._now = now
        self._file: Optional[tuple[str, int, int]] = None
        self._position = 0
        self._tracker = WorldTracker(now)
        self._state: Optional[LogState] = None

    def read(self) -> Optional[LogState]:
        path = _newest_log(self._folder())
        if path is None:
            self._state = None
            return None
        try:
            # VRChat 正在写这个文件，所以读完马上关闭，也不加锁。
            with open(path, "rb") as stream:
                self._read_added(path.name, stream)
        except OSError:
            pass
        return self._state

    def _read_added(self, name: str, stream: BinaryIO) -> None:
        info = os.fstat(stream.fileno())
        file = (name, info.st_dev, info.st_ino)
        if file != self._file or info.st_size < self._position:
            self._file, self._position, self._tracker = file, 0, WorldTracker(self._now)
        stream.seek(self._position)
        rest = b""
        while self._position + len(rest) < info.st_size:
            chunk = stream.read(min(READ_CHUNK_BYTES, info.st_size - self._position - len(rest)))
            if not chunk:
                break
            data = rest + chunk
            complete = data.rfind(b"\n") + 1
            self._tracker.feed(data[:complete])
            rest = data[complete:]
            if len(rest) > MAX_LINE_BYTES:
                # 这么长的行没有用处。留下一个字节，免得把这一行的结尾当成新的一行。
                rest = rest[-1:]
            self._position += len(data) - len(rest)
        self._state = LogState(self._tracker.visit, self._tracker.clock_difference, info.st_mtime)
