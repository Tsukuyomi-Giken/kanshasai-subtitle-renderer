"""检查这台电脑上的 VRChat、SteamVR 和 SteamVR 组件是否在运行。"""

from __future__ import annotations

import os
import time
from typing import Optional

VRCHAT_EXE_NAME = "vrchat.exe"
STEAMVR_EXE_NAME = "vrserver.exe"
OVERLAY_EXE_NAME = "kanshasai-subtitle-renderer-steamvr-overlay.exe"


def _vrchat_window_exists() -> bool:
    """Return whether VRChat's Unity window is open on the current desktop."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HANDLE
    return bool(user32.FindWindowW("UnityWndClass", "VRChat"))


def _running_processes() -> list[tuple[int, str]]:
    """从 Windows 的进程快照里取出进程编号和小写的程序名。"""
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes

    class ProcessEntry32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    TH32CS_SNAPPROCESS = 0x00000002
    INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == INVALID_HANDLE_VALUE:
        return []
    processes: list[tuple[int, str]] = []
    try:
        entry = ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(ProcessEntry32W)
        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return processes
        while True:
            processes.append((entry.th32ProcessID, entry.szExeFile.lower()))
            if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
    finally:
        kernel32.CloseHandle(snapshot)
    return processes


def _running_executables() -> set[str]:
    """返回所有运行中程序的小写名称。"""
    return {name for _, name in _running_processes()}


def process_ids(exe_name: str) -> frozenset[int]:
    """返回这个程序所有进程的编号。``exe_name`` 用小写。"""
    try:
        return frozenset(process_id for process_id, name in _running_processes() if name == exe_name)
    except Exception:
        return frozenset()


def vrchat_running() -> bool:
    """Return True when VRChat.exe is currently running."""
    try:
        if VRCHAT_EXE_NAME in _running_executables():
            return True
    except Exception:
        pass
    try:
        return _vrchat_window_exists()
    except Exception:
        return False


def vrchat_started_at() -> Optional[float]:
    """返回 VRChat 是什么时候启动的（电脑时间）。不知道时返回 0，没有运行时返回 None。"""
    ids = process_ids(VRCHAT_EXE_NAME)
    if not ids:
        return 0.0 if vrchat_running() else None
    try:
        return min(_process_start_time(process_id) for process_id in ids)
    except Exception:
        return 0.0


def sees_vrchat() -> bool:
    """这台电脑上的 VRChat 在运行时，能不能查到它的进程。

    Wine 和 Proton 只能看到同一个前缀里的程序，所以查不到不代表没有运行。
    """
    if os.name != "nt":
        return False
    import ctypes

    return not hasattr(ctypes.WinDLL("ntdll"), "wine_get_version")


def _process_start_time(process_id: int) -> float:
    """返回进程的启动时间（电脑时间）。Windows 不提供时返回 0。"""
    if os.name != "nt":
        return 0.0
    import ctypes
    from ctypes import wintypes

    # 能读到启动时间的最小权限，不能读取或改动 VRChat 的内存。
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    FILETIME_UNIX_EPOCH_SECONDS = 11_644_473_600
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE, *[ctypes.POINTER(wintypes.FILETIME)] * 4]
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    process = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, process_id)
    if not process:
        return 0.0
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel32.GetProcessTimes(process, *map(ctypes.byref, times)):
            return 0.0
    finally:
        kernel32.CloseHandle(process)
    created = times[0].dwHighDateTime << 32 | times[0].dwLowDateTime
    return created / 10_000_000 - FILETIME_UNIX_EPOCH_SECONDS


def steamvr_running() -> bool:
    """SteamVR 是否在运行。其他 VR 平台不算。"""
    return bool(process_ids(STEAMVR_EXE_NAME))


def steamvr_process_id() -> Optional[int]:
    """返回 SteamVR 的进程编号，没有运行时返回 None。SteamVR 重新启动后编号会变。"""
    return min(process_ids(STEAMVR_EXE_NAME), default=None)


def desktop_vrchat_process_id() -> Optional[int]:
    """VRChat 在运行而 SteamVR 没有运行时，返回 VRChat 的进程编号，否则返回 None。

    两项从同一份进程快照里查，免得 SteamVR 正好在两次查询之间启动。
    """
    try:
        processes = _running_processes()
    except Exception:
        return None
    if any(name == STEAMVR_EXE_NAME for _, name in processes):
        return None
    return min((process_id for process_id, name in processes if name == VRCHAT_EXE_NAME), default=None)


def overlay_running() -> bool:
    """组件是否在运行，不管是哪个控制台启动的。

    桌面字幕用的也是这个程序。除了切换时的几秒，它只在 SteamVR 没有运行时运行。
    """
    return bool(process_ids(OVERLAY_EXE_NAME))


def wait_for_exit(process_id: int, timeout: Optional[float] = None) -> bool:
    """等一个进程结束，返回它是否已经结束。``timeout`` 是最多等几秒，None 表示一直等。找不到进程也算结束。"""
    if os.name != "nt":
        deadline = None if timeout is None else time.monotonic() + timeout
        while _exists(process_id):
            if deadline is not None and time.monotonic() >= deadline:
                return False
            time.sleep(0.5)
        return True
    import ctypes
    from ctypes import wintypes

    # 只能等待它结束的权限，不能读取或改动它。
    SYNCHRONIZE = 0x00100000
    INFINITE = 0xFFFFFFFF
    WAIT_TIMEOUT = 0x102
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    process = kernel32.OpenProcess(SYNCHRONIZE, False, process_id)
    if not process:
        return True
    try:
        milliseconds = INFINITE if timeout is None else int(timeout * 1000)
        return kernel32.WaitForSingleObject(process, milliseconds) != WAIT_TIMEOUT
    finally:
        kernel32.CloseHandle(process)


def _exists(process_id: int) -> bool:
    try:
        os.kill(process_id, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True
