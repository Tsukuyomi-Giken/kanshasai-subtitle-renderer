"""演出进度：根据 VRChat 的日志和已安装的缓存，算出演出进行到第几秒。

没有手动对时的选项，因为多数人不会对时间轴。算不出来时返回 unknown：宁可不显示字幕，也不显示错位的字幕。
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Optional

from ..live_cache import InstalledShow, vrchat_data_dir
from ..processes import sees_vrchat, vrchat_started_at
from ..specs import LIVE_EVENT_DURATION_SECONDS
from .vrchat_log import (
    NO_PHASE,
    NOW_ROUNDING_SECONDS,
    PHASE_DELAY_SECONDS,
    QUICK_LINE_SECONDS,
    RAY_SECONDS,
    SHOW_BEFORE_RAY,
    SHOW_PHASES,
    SHOW_RAY,
    LogReader,
    LogState,
    PhaseLine,
    Visit,
)

UNKNOWN = "unknown"
# 地图已经载入，却读不到它的缓存。字幕不会出现，页面据此提示。
NO_CACHE = "no_cache"
BEFORE = "before"
RUNNING = "running"
ENDED = "ended"
# 日志的最后一次写入比 VRChat 启动早这么多秒时，它属于上一次运行。
OLD_LOG_SECONDS = 10.0
# VRChat 启动后，进入第一个世界用不了这么久。
VRCHAT_LOADING_SECONDS = 60.0
# 页面每秒查询一次进度，而查找 Live 缓存要读遍整个缓存文件夹。找不到时隔这么久再找。
SEARCH_AGAIN_SECONDS = 5.0
# 差别比这还小时，只是日志本身的误差，不改正，避免字幕跳动。
RAY_TOLERANCE_SECONDS = PHASE_DELAY_SECONDS + NOW_ROUNDING_SECONDS
# 按场次开演时，最多改正这么多。场次和日志里的 now 都是地图时间，差得更多时，可能是 RAY_SECONDS 与现在的地图不符。
# 不超过 1 秒时，即使改错，字幕也只偏 1 秒。
MAX_SCHEDULE_CORRECTION_SECONDS = 1.0
# 不在场次的时间开演时，ShowBeforeRay -> ShowRay 晚这么久还没出现，就认定算错了。误差合起来约 1 秒，多留
# 一些，免得电脑卡顿时误判。
RAY_LATE_SECONDS = 10.0

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ClockReading:
    """演出的状态和进度。进度是秒数，开演前为负数。

    ``in_world`` 表示用户在 Live 地图里。不在场次的时间开演时，开始之前没有进度，字幕页面靠它提前载入字幕。
    """

    state: str
    position: Optional[float]
    in_world: bool = False


def read_clock(start: Optional[float], now: float) -> ClockReading:
    if start is None:
        return ClockReading(UNKNOWN, None)
    position = round(now - start, 3)
    if position < 0:
        return ClockReading(BEFORE, position)
    return ClockReading(RUNNING if position < LIVE_EVENT_DURATION_SECONDS else ENDED, position)


def planned_start(show: InstalledShow, now: float) -> Optional[float]:
    """返回正在进行的场次的开演时间；没有时返回下一场的，都结束了就返回最后一场的。"""
    current = (start for start in sorted(show.events) if now < start + LIVE_EVENT_DURATION_SECONDS)
    return next(current, max(show.events, default=show.start))


def start_without_log(show: InstalledShow, now: float) -> Optional[float]:
    """只根据已安装的缓存推算开演时间。不在场次的时间开演时，没有日志就不知道什么时候开始。"""
    if show.mode == "debug":
        return None
    return show.start if show.start is not None else planned_start(show, now)


def start_in_world(
    show: InstalledShow,
    phases: Sequence[PhaseLine],
    now: float,
    refused: Callable[[PhaseLine, float], None] = lambda line, difference: None,
) -> Optional[float]:
    """根据进入地图后的阶段记录，推算演出何时开始。时间都是地图时间，``now`` 是此刻。

    ``ShowBeforeRay -> ShowRay`` 总在演出的固定位置发生，所以用它改正前面的估算。按场次开演时只接受很小的
    改正，差得太多就不改，并把这一行和相差的秒数交给 ``refused``。

    阶段还是 ``ShowBeforeRay`` 时，演出再次从设置的秒数开始，日志里不会有新的一行。所以这一行迟迟不来，就
    说明演出重新开始过，返回 None，等它出现后再改正。
    """
    start: Optional[float] = None
    began_at, began_position = -math.inf, 0.0
    for line in phases:
        if line.new not in SHOW_PHASES:
            start = _start_outside_show(show, line, start)
        elif line.old != SHOW_BEFORE_RAY:
            start = _start_of_show(show, line)
            began_at, began_position = line.now, 0.0 if start is None else line.now - start
        # 从这个位置之后开始的演出，也会先短暂经过 ShowBeforeRay，那一次转换不代表固定位置。
        elif began_position < RAY_SECONDS and line.now - began_at > QUICK_LINE_SECONDS:
            ray_start = line.now - RAY_SECONDS - PHASE_DELAY_SECONDS
            difference = math.inf if start is None else ray_start - start
            # 场次的时间原样来自 events，不在场次的时间开演时，算出的时间不会正好等于它。
            if start in show.events and abs(difference) > MAX_SCHEDULE_CORRECTION_SECONDS:
                refused(line, difference)
            elif abs(difference) > RAY_TOLERANCE_SECONDS:
                start = ray_start
    last = phases[-1]
    # 按场次开演时不判断，因为那一行出现后也只作很小的改正。
    if start is None or start in show.events or last.new != SHOW_BEFORE_RAY:
        return start
    return None if now - max(last.now, start + RAY_SECONDS) > RAY_LATE_SECONDS else start


def _start_outside_show(show: InstalledShow, line: PhaseLine, start: Optional[float]) -> Optional[float]:
    if line.old in SHOW_PHASES:
        over = line.now - LIVE_EVENT_DURATION_SECONDS
        return over if start is None else min(start, over)
    planned = _event_start(show, line)
    if planned is None and show.mode != "debug":
        return planned_start(show, line.now)
    return planned


def _start_of_show(show: InstalledShow, line: PhaseLine) -> Optional[float]:
    """返回从这一行开始的演出的开演时间。

    不在场次的时间开演的演出只在这个客户端里进行，所以总是从这台电脑的缓存里设置的秒数开始。
    """
    planned = _event_start(show, line)
    # 从 ShowRay 回到 ShowBeforeRay，说明演出再次从设置的秒数开始，这时不能再按场次的时间算。
    started_again = line.old == SHOW_RAY and show.pm_time is not None
    if planned is not None and 0 <= line.now - planned < LIVE_EVENT_DURATION_SECONDS and not started_again:
        return planned
    # 写出进入地图后的第一行时，演出还不可能从设置的秒数开始，所以不能用它推算。
    if show.pm_time is None or line.old == NO_PHASE:
        return None
    return line.now - show.pm_time - PHASE_DELAY_SECONDS


def _event_start(show: InstalledShow, line: PhaseLine) -> Optional[float]:
    return show.events[line.event] if 0 <= line.event < len(show.events) else None


class ShowClock:
    """返回演出此刻的进度，可以在多个线程里使用。"""

    def __init__(
        self,
        *,
        installed_show: Callable[[], Optional[InstalledShow]],
        now: Callable[[], float] = time.time,
        log_folder: Callable[[], Path] = vrchat_data_dir,
        vrchat_started: Callable[[], Optional[float]] = vrchat_started_at,
        can_see_vrchat: Callable[[], bool] = sees_vrchat,
    ) -> None:
        """``now`` 返回电脑时间。后两个参数的用法与 ``vrchat_started_at`` 和 ``sees_vrchat`` 相同。"""
        self._installed_show = installed_show
        self._now = now
        self._vrchat_started = vrchat_started
        self._can_see_vrchat = can_see_vrchat
        self._log = LogReader(log_folder, now)
        self._lock = threading.Lock()
        self._not_found_at: Optional[float] = None
        self._visit_show: Optional[tuple[float, InstalledShow]] = None
        self._refused_until = -math.inf

    def describe(self) -> dict[str, Any]:
        with self._lock:
            reading = self._read(self._log.read())
        return {
            "state": reading.state,
            "position": reading.position,
            "duration": LIVE_EVENT_DURATION_SECONDS,
            "in_world": reading.in_world,
        }

    def _report_refused(self, line: PhaseLine, difference: float) -> None:
        """页面每秒查询一次进度，所以每行日志只提示一次。"""
        if line.now > self._refused_until:
            self._refused_until = line.now
            logger.warning(
                "VRChat 日志里的演出进度与开演时间相差 %.1f 秒，没有采用。字幕仍按开演时间显示。", abs(difference)
            )

    def _find_show(self, now: float) -> Optional[InstalledShow]:
        if self._not_found_at is not None and 0 <= now - self._not_found_at < SEARCH_AGAIN_SECONDS:
            return None
        show = self._installed_show()
        self._not_found_at = now if show is None else None
        return show

    def _show_of_visit(self, visit: Visit, now: float) -> Optional[InstalledShow]:
        """返回这次进入 Live 地图时已安装的缓存。VRChat 只在进入时读缓存，之后写入的缓存要重新进入才生效。"""
        if self._visit_show is not None and self._visit_show[0] == visit.joined_at:
            return self._visit_show[1]
        show = self._find_show(now)
        if show is None or (show.replaced_at is not None and show.replaced_at > visit.joined_at):
            # 缓存在进入以后写入过，已经查不到进入时的那一份。
            return None
        # 地图写出阶段记录，说明它已经载入，VRChat 不会再为这次进入下载缓存。
        if visit.phases:
            self._visit_show = (visit.joined_at, show)
        return show

    def _read(self, log: Optional[LogState]) -> ClockReading:
        started_at = self._vrchat_started()
        if started_at is None:
            # 查不到 VRChat 的系统上，没有日志时仍按电脑时间计算。有日志时不行：它可能是上一次运行留下的。
            if log is not None or self._can_see_vrchat():
                return ClockReading(UNKNOWN, None)
            started_at = 0.0
        # 没有这次运行的日志时为 None，例如 VRChat 关闭了日志。
        visit = None if log is None or log.written_at < started_at - OLD_LOG_SECONDS else log.visit
        if visit is not None and not visit.in_live_world:
            return ClockReading(UNKNOWN, None)
        now = self._now()
        # 不知道在哪个世界。VRChat 刚启动时多半还在载入，先不显示，免得字幕盖在载入画面上。
        if visit is None and 0 <= now - started_at < VRCHAT_LOADING_SECONDS:
            return ClockReading(UNKNOWN, None)
        show = self._find_show(now) if visit is None else self._show_of_visit(visit, now)
        if show is None:
            # 进入以后才写入的缓存不算读不到，重新进入地图就能用。
            no_cache = visit is not None and bool(visit.phases) and self._not_found_at is not None
            return ClockReading(NO_CACHE if no_cache else UNKNOWN, None)
        if log is None or visit is None:
            return read_clock(start_without_log(show, now), now)
        # 演出按地图的网络时间进行，电脑时间可能差几秒，所以换算成地图时间再比较。
        world_now = now - (log.clock_difference or 0.0)
        if visit.phases:
            reading = read_clock(start_in_world(show, visit.phases, world_now, self._report_refused), world_now)
        else:
            # Live 地图还在载入，看不到演出，只有倒计时是对的。
            reading = read_clock(start_without_log(show, world_now), world_now)
            if reading.state != BEFORE:
                reading = ClockReading(UNKNOWN, None)
        return replace(reading, in_world=True)
