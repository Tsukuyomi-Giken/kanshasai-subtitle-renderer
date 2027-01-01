"""检测 Windows 管理员权限，以及调用 Windows 系统库的辅助函数。"""

from __future__ import annotations

import ctypes
import os
from typing import Any


def _load_dll(name: str) -> Any:
    """加载 Windows 系统库。单独成一个函数，测试可以换成假的系统库。"""
    if os.name != "nt":
        raise RuntimeError("Windows system libraries are only available on Windows.")
    return ctypes.WinDLL(name)


def _declare(function: Any, restype: Any, *argtypes: Any) -> Any:
    """声明系统函数的参数和返回值类型。不声明时 ctypes 按 32 位整数处理，会截断 64 位句柄。"""
    function.restype = restype
    function.argtypes = list(argtypes)
    return function


def is_admin() -> bool:
    """返回当前程序是否以管理员权限运行。"""
    return os.name == "nt" and bool(_load_dll("shell32").IsUserAnAdmin())
