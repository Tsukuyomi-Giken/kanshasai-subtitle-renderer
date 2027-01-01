"""User-facing messages for low-level errors."""

from __future__ import annotations

import errno
import re
from collections.abc import Iterator
from typing import Optional

from .i18n import N_

# 第一行写原因，换行后写用户要做的事：页面按换行把两者分开，后者加粗。
PERMISSION_MESSAGE = N_("权限不足，无法访问 VRChat 缓存或工具文件夹。\n请检查文件夹的权限，然后重试。")
NOT_FOUND_MESSAGE = N_("找不到文件。\n请确认 VRChat 缓存位置后重试。")
DISK_FULL_MESSAGE = N_("磁盘空间不足。\n请清理磁盘后重试。")
READ_ONLY_MESSAGE = N_("文件夹是只读的，无法写入。\n请把工具移到可以写入的文件夹，然后重试。")
BUSY_MESSAGE = N_("文件正被占用。\n请关闭占用它的程序后重试。")
PORT_IN_USE_MESSAGE = N_("端口已被占用。\n请更换端口后重试。")
UNKNOWN_MESSAGE = N_("操作没有完成。\n请稍后重试。")

_PERMISSION = "permission"
_NOT_FOUND = "not_found"
_DISK_FULL = "disk_full"
_READ_ONLY = "read_only"
_BUSY = "busy"
_PORT_IN_USE = "port_in_use"

_MESSAGES = {
    _PERMISSION: PERMISSION_MESSAGE,
    _NOT_FOUND: NOT_FOUND_MESSAGE,
    _DISK_FULL: DISK_FULL_MESSAGE,
    _READ_ONLY: READ_ONLY_MESSAGE,
    _BUSY: BUSY_MESSAGE,
    _PORT_IN_USE: PORT_IN_USE_MESSAGE,
}
_SUMMARIES = {
    _PERMISSION: N_("权限不足"),
    _NOT_FOUND: N_("找不到文件"),
    _DISK_FULL: N_("磁盘空间不足"),
    _READ_ONLY: N_("目录只读"),
    _BUSY: N_("文件被占用"),
    _PORT_IN_USE: N_("端口被占用"),
}
_UNKNOWN_SUMMARY = N_("未知错误")

_PERMISSION_ERRNOS = {errno.EACCES, errno.EPERM}
_NOT_FOUND_ERRNOS = {errno.ENOENT}
_DISK_FULL_ERRNOS = {errno.ENOSPC}
_READ_ONLY_ERRNOS = {errno.EROFS}
_BUSY_ERRNOS = {errno.EBUSY}
_PORT_IN_USE_ERRNOS = {errno.EADDRINUSE}

_WINERRORS = {
    2: _NOT_FOUND,
    3: _NOT_FOUND,
    5: _PERMISSION,
    32: _BUSY,
    33: _BUSY,
    39: _DISK_FULL,
    112: _DISK_FULL,
    10048: _PORT_IN_USE,
}
_ERRNOS = {
    **{code: _PERMISSION for code in _PERMISSION_ERRNOS},
    **{code: _NOT_FOUND for code in _NOT_FOUND_ERRNOS},
    **{code: _DISK_FULL for code in _DISK_FULL_ERRNOS},
    **{code: _READ_ONLY for code in _READ_ONLY_ERRNOS},
    **{code: _BUSY for code in _BUSY_ERRNOS},
    **{code: _PORT_IN_USE for code in _PORT_IN_USE_ERRNOS},
}
_TEXT_PATTERNS = (
    (_PERMISSION, re.compile(r"permission denied|access is denied|\[errno 13\]|\[winerror 5\]", re.IGNORECASE)),
    (_NOT_FOUND, re.compile(r"no such file or directory|\[errno 2\]|\[winerror [23]\]", re.IGNORECASE)),
    (
        _DISK_FULL,
        re.compile(r"no space left on device|not enough space|\[errno 28\]|\[winerror (?:39|112)\]", re.IGNORECASE),
    ),
    (_READ_ONLY, re.compile(r"read-only file system|\[errno 30\]", re.IGNORECASE)),
    (
        _BUSY,
        re.compile(
            r"device or resource busy|being used by another process|sharing violation|\[errno 16\]", re.IGNORECASE
        ),
    ),
)


def _chain(exc: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    current: Optional[BaseException] = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def _kind_from_oserror(exc: BaseException) -> Optional[str]:
    if not isinstance(exc, OSError):
        return None
    # Windows 的共享冲突等会同时带 errno 13 和 winerror 32，先看 winerror。
    winerror = getattr(exc, "winerror", None)
    if isinstance(winerror, int) and winerror in _WINERRORS:
        return _WINERRORS[winerror]
    return _ERRNOS.get(exc.errno) if exc.errno is not None else None


def _kind_from_text(text: str) -> Optional[str]:
    for kind, pattern in _TEXT_PATTERNS:
        if pattern.search(text):
            return kind
    return None


def _kind(exc: BaseException) -> Optional[str]:
    for current in _chain(exc):
        kind = _kind_from_oserror(current)
        if kind is None:
            kind = _kind_from_text(str(current))
        if kind is not None:
            return kind
    return None


def friendly_error(exc: BaseException) -> str:
    """Return a short message for an exception without internal details."""
    kind = _kind(exc)
    if kind is None:
        return UNKNOWN_MESSAGE
    return _MESSAGES[kind]


def error_summary(exc: BaseException) -> str:
    """Return a short reason for prefixing a configuration error message."""
    kind = _kind(exc)
    if kind is None:
        return _UNKNOWN_SUMMARY
    return _SUMMARIES[kind]
