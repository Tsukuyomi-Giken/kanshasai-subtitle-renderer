"""字幕的整体状态：字幕文件、当前选择、渲染器和演出进度。"""

from __future__ import annotations

import logging
import zlib
from functools import cached_property
from typing import Optional, TypedDict

from ..i18n import N_
from ..paths import RENDERER_DIR_NAME, SUBTITLES_DIR_NAME
from ..service import ConsoleService
from .clock import ShowClock
from .formats import SubtitleError
from .packs import MAX_PACKS, Pack, PackEntry, PackLibrary
from .renderer import READY, RendererFiles
from .system_font import SystemFont, find_system_font

# 用户选了“不显示字幕”时存成空名称。从没选过时存的是 None，两者要分开：没选过就自动用第一份能用的字幕，
# 这样放进文件后不用做任何设置。
OFF = ""

logger = logging.getLogger(__name__)


class Selection(TypedDict):
    """``version`` 随字幕文件变化。用户换了同名文件后，已打开的页面靠它知道要重新载入。"""

    pack: str
    language: Optional[str]
    version: str


def _version(entry: PackEntry, pack: Pack) -> str:
    content = (pack.file, pack.fonts, pack.styles, entry.time_base)
    return f"{zlib.crc32(repr(content).encode('utf-8', 'backslashreplace')):08x}"


class SubtitleState:
    """每个控制台一个。"""

    def __init__(self, service: ConsoleService) -> None:
        self._service = service
        self._reported: dict[str, str] = {}
        self.clock = ShowClock(installed_show=lambda: service.installed_show())

    @cached_property
    def library(self) -> PackLibrary:
        return PackLibrary(self._service.run_dir / SUBTITLES_DIR_NAME)

    @cached_property
    def renderer(self) -> RendererFiles:
        return RendererFiles(self._service.run_dir / RENDERER_DIR_NAME)

    @cached_property
    def system_font(self) -> Optional[SystemFont]:
        return find_system_font()

    def entries(self) -> tuple[list[PackEntry], int]:
        """返回列出的字幕，以及超出数量上限而没有列出的有几份。"""
        names = self.library.names()
        entries = self.library.entries(names[:MAX_PACKS])
        for name, entry in zip(names, entries):
            self._report(name, entry)
        return entries, len(names[MAX_PACKS:])

    def selection(self) -> Optional[Selection]:
        """返回要显示的字幕和语言，语言为 None 时显示全部语言。不显示字幕时返回 None。

        选过的字幕不能用时改用第一份能用的。选过的语言只属于那一份字幕，不带到别的字幕上。
        """
        config = self._service.settings.get()
        chosen = config["subtitle_pack"]
        if chosen == OFF:
            return None
        names = self.library.names()[:MAX_PACKS]
        for name in ([chosen] if chosen in names else []) + names:
            entry = self.library.entries([name])[0]
            if entry.pack is not None:
                language = config["subtitle_language"] if name == chosen else None
                return {
                    "pack": name,
                    "language": language if language in entry.pack.languages else None,
                    "version": _version(entry, entry.pack),
                }
        return None

    def select(self, pack_id: Optional[str], language: Optional[str]) -> None:
        """保存选择，所有页面共用。``pack_id`` 为 None 时不显示字幕。"""
        if pack_id is None:
            language = None
        else:
            try:
                languages = self.library.pack(pack_id).languages
            except SubtitleError as exc:
                if exc.status == 404:
                    raise SubtitleError(N_("找不到这个字幕包。"), 404) from exc
                # 列出以后才坏掉的文件。页面上不写具体原因，命令窗口里有。
                raise SubtitleError(N_("文件无法使用"), exc.status) from exc
            if language not in (None, *languages):
                raise SubtitleError(N_("这个字幕包没有所选语言。"), 404)
        self._service.require_readable_settings()
        self._service.settings.update({"subtitle_pack": pack_id or OFF, "subtitle_language": language})

    def language(self) -> Optional[str]:
        """返回保存的页面语言，没有选过时为 None。"""
        return self._service.language()

    def active(self) -> bool:
        """演出开始后有没有字幕可以显示。"""
        try:
            return self.renderer.state() == READY and self.selection() is not None
        except SubtitleError:
            return False

    def _report(self, name: str, entry: PackEntry) -> None:
        """在命令窗口写出文件无法使用的原因，每个原因只写一次。

        页面只提示文件无法使用：具体原因要懂字幕格式才看得明白，留给制作字幕的人在命令窗口里看。
        """
        if entry.error is None:
            self._reported.pop(name, None)
        elif self._reported.get(name) != entry.error:
            self._reported[name] = entry.error
            logger.warning("字幕“%s”无法使用：%s", entry.id, entry.error)
