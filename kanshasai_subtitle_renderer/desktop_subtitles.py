"""不通过 SteamVR 玩时，把字幕显示在 VRChat 窗口上。

字幕画在组件自己的透明窗口里，不注入 VRChat，也不读取它的内存，以免触发反作弊。
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Optional

from .processes import desktop_vrchat_process_id
from .steamvr_overlay import (
    RETRY_STATES,
    STATE_STOPPED,
    HelperFiles,
    OverlaySupervisor,
    enabled_helper,
    start_helper,
    subtitles_page,
)

# SteamVR 启动时组件会正常退出。如果 SteamVR 在下一次检查前又关闭了，VRChat 的进程编号没有变，
# 所以正常退出后也要再次启动。
DESKTOP_RETRY_STATES = RETRY_STATES | {STATE_STOPPED}


def desktop_command(helper: HelperFiles, url: str) -> list[str]:
    return [
        str(helper.exe),
        "--desktop",
        "--subtitles-url",
        subtitles_page(url),
        "--parent-pid",
        str(os.getpid()),
    ]


def create_desktop_subtitles(
    url: str, *, wanted: Callable[[], bool], clock: Callable[[], float] = time.monotonic
) -> Optional[OverlaySupervisor]:
    """返回看护桌面字幕的对象。没有组件或关闭了组件时返回 None。

    ``wanted`` 表示有没有字幕可以显示，只在启动时检查。之后关掉字幕，组件继续运行，显示空页面，
    这样再打开字幕时马上就能看到。
    """
    helper = enabled_helper()
    if helper is None:
        return None
    return OverlaySupervisor(
        lambda: start_helper(desktop_command(helper, url)),
        session=desktop_vrchat_process_id,
        wanted=wanted,
        retry_states=DESKTOP_RETRY_STATES,
        name="desktop-subtitles",
        clock=clock,
    )
