"""查找电脑的默认字体：有中文和日文字的 Windows 字体。

字幕没带字体时用它绘制。渲染器自带的字体没有中文和日文字。
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# 渲染器能读取的系统字体。
SYSTEM_FONT_SUFFIXES = frozenset({".ttf", ".otf", ".ttc"})
# 中文、日文和韩文 Windows 的界面字体。电脑用的是其中一种时就用它，汉字的字形才符合用户的语言。
CJK_INTERFACE_FONTS = frozenset(
    {
        "microsoft yahei",
        "microsoft yahei ui",
        "microsoft jhenghei",
        "microsoft jhenghei ui",
        "yu gothic",
        "yu gothic ui",
        "meiryo",
        "meiryo ui",
        "malgun gothic",
    }
)
# 其他语言的界面字体没有中文和日文字，例如 Segoe UI。各种语言的 Windows 10 和 11 都带有这种字体。
CJK_FONT = "Microsoft YaHei"


@dataclass(frozen=True)
class SystemFont:
    name: str
    path: Path

    def readable(self) -> bool:
        try:
            with open(self.path, "rb"):
                return True
        except OSError:
            return False


def _message_font_name() -> str:
    """向 Windows 询问消息框使用的字体名称。其他系统上返回空字符串。"""
    if os.name != "nt":
        return ""
    import ctypes
    from ctypes import wintypes

    class LogFontW(ctypes.Structure):
        _fields_ = [
            ("lfHeight", wintypes.LONG),
            ("lfWidth", wintypes.LONG),
            ("lfEscapement", wintypes.LONG),
            ("lfOrientation", wintypes.LONG),
            ("lfWeight", wintypes.LONG),
            ("lfItalic", wintypes.BYTE),
            ("lfUnderline", wintypes.BYTE),
            ("lfStrikeOut", wintypes.BYTE),
            ("lfCharSet", wintypes.BYTE),
            ("lfOutPrecision", wintypes.BYTE),
            ("lfClipPrecision", wintypes.BYTE),
            ("lfQuality", wintypes.BYTE),
            ("lfPitchAndFamily", wintypes.BYTE),
            ("lfFaceName", wintypes.WCHAR * 32),
        ]

    class NonClientMetricsW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("iBorderWidth", ctypes.c_int),
            ("iScrollWidth", ctypes.c_int),
            ("iScrollHeight", ctypes.c_int),
            ("iCaptionWidth", ctypes.c_int),
            ("iCaptionHeight", ctypes.c_int),
            ("lfCaptionFont", LogFontW),
            ("iSmCaptionWidth", ctypes.c_int),
            ("iSmCaptionHeight", ctypes.c_int),
            ("lfSmCaptionFont", LogFontW),
            ("iMenuWidth", ctypes.c_int),
            ("iMenuHeight", ctypes.c_int),
            ("lfMenuFont", LogFontW),
            ("lfStatusFont", LogFontW),
            ("lfMessageFont", LogFontW),
            ("iPaddedBorderWidth", ctypes.c_int),
        ]

    SPI_GETNONCLIENTMETRICS = 0x0029
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT]
    user32.SystemParametersInfoW.restype = wintypes.BOOL
    metrics = NonClientMetricsW()
    metrics.cbSize = ctypes.sizeof(metrics)
    if not user32.SystemParametersInfoW(SPI_GETNONCLIENTMETRICS, metrics.cbSize, ctypes.byref(metrics), 0):
        raise ctypes.WinError(ctypes.get_last_error())
    return metrics.lfMessageFont.lfFaceName


def _installed_fonts() -> dict[str, str]:
    """返回 Windows 的字体列表：显示名称和文件名。其他系统上是空的。"""
    if os.name != "nt":
        return {}
    import winreg

    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as key:
        values = [winreg.EnumValue(key, index) for index in range(winreg.QueryInfoKey(key)[1])]
    return {name: value for name, value, kind in values if kind == winreg.REG_SZ}


def _font_file(name: str, installed: Mapping[str, str]) -> Optional[str]:
    """一个 .ttc 文件有几种字体，显示名称写成 "Microsoft YaHei & Microsoft YaHei UI (TrueType)"。"""
    wanted = {name.casefold(), f"{name} Regular".casefold()}
    for title, file_name in installed.items():
        faces = re.sub(r"\s*\([^()]*\)\s*\Z", "", title).split(" & ")
        if wanted.intersection(face.strip().casefold() for face in faces):
            return file_name
    return None


def find_system_font() -> Optional[SystemFont]:
    """找不到或读不了时返回 None，字幕改用渲染器自带的字体。"""
    try:
        message_font = _message_font_name()
        names = [CJK_FONT, message_font]
        if message_font.casefold() in CJK_INTERFACE_FONTS:
            names.reverse()
        installed = _installed_fonts()
        for name in names:
            file_name = _font_file(name, installed)
            if file_name is None:
                continue
            # 列表里通常只有文件名；写了完整路径时，以完整路径为准。
            font = SystemFont(name, Path(os.environ["SystemRoot"], "Fonts", file_name))
            if font.path.suffix.lower() in SYSTEM_FONT_SUFFIXES and font.readable():
                return font
    except Exception:
        pass
    return None
