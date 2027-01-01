"""最小化控制台的命令窗口。"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from .elevation import _declare, _load_dll

_SW_SHOWMINNOACTIVE = 7


def minimize_command_window() -> None:
    """把命令窗口最小化，不抢走当前窗口的焦点。"""
    if sys.platform != "win32":
        return
    window = _declare(_load_dll("kernel32").GetConsoleWindow, wintypes.HWND)()
    if window:
        show_window = _declare(_load_dll("user32").ShowWindow, wintypes.BOOL, wintypes.HWND, ctypes.c_int)
        show_window(window, _SW_SHOWMINNOACTIVE)
