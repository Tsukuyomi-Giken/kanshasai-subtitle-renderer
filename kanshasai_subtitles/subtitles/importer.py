"""把用户选择的字幕文件或文件夹复制到 ``subtitles/``。"""

from __future__ import annotations

import logging
import os
import secrets
import shutil
from contextlib import suppress
from pathlib import Path

from ..errors import error_summary
from .formats import SubtitleError
from .packs import MAX_PACKS, PackLibrary, copy_pack, is_link, pack_paths

logger = logging.getLogger(__name__)


def import_subtitles(path_text: str, library: PackLibrary) -> list[str]:
    """返回导入的字幕在 ``subtitles/`` 里的名称，至少有一个。已有的同名字幕会被替换。

    一个文件夹里有几份字幕时，不能使用的跳过，原因写在命令窗口里。
    """
    source = _find_source(path_text)
    root = library.root.resolve()
    if source == root:
        raise SubtitleError("选择的是存放字幕的文件夹，里面的字幕不用导入。")
    if root in source.parents:
        # 已经在里面的字幕不复制，否则替换同名的文件夹时，会连同要复制的文件一起删掉。
        return _usable(library, [source.relative_to(root).parts[0]])
    paths = pack_paths(source, library.formats)
    if len(paths) > MAX_PACKS:
        raise _too_many()
    try:
        root.mkdir(exist_ok=True)
        # 以 . 开头的文件夹不会出现在字幕列表里。放在同一个磁盘上，检查完才能直接移过去。
        staging = root / f".import-{secrets.token_hex(8)}"
        staging.mkdir()
        try:
            return _import(paths, library, staging)
        finally:
            _clean_up(staging)
    except OSError as exc:
        raise SubtitleError(f"无法写入字幕文件夹：{error_summary(exc)}。") from exc


def _find_source(path_text: str) -> Path:
    # Windows 的“复制文件地址”带引号。
    source = Path(os.path.expandvars(os.path.expanduser(path_text.strip().strip("\"'"))))
    if not source.is_absolute():
        raise SubtitleError("要填写完整的路径。")
    try:
        if is_link(os.lstat(source)):
            raise SubtitleError("不能导入快捷方式或链接。")
        # 换成磁盘上的大小写，读取字幕时名称要完全一致。
        return source.resolve(strict=True)
    except (OSError, ValueError) as exc:
        raise SubtitleError(f"无法打开这个位置：{error_summary(exc)}。") from exc


def _too_many() -> SubtitleError:
    return SubtitleError(f"字幕太多，subtitles 文件夹里最多 {MAX_PACKS} 份。")


def _usable(library: PackLibrary, names: list[str]) -> list[str]:
    """读取这些字幕，返回能用的。"""
    usable = []
    for entry in library.entries(names):
        if entry.error is None:
            usable.append(entry.id)
        else:
            logger.warning("字幕“%s”无法使用：%s", entry.id, entry.error)
    if not usable:
        raise SubtitleError("没有可以使用的字幕。")
    return usable


def _import(paths: list[Path], library: PackLibrary, staging: Path) -> list[str]:
    new, old = staging / "new", staging / "old"
    new.mkdir()
    old.mkdir()
    for path in paths:
        try:
            copy_pack(path, new, library.formats)
        except SubtitleError as exc:
            logger.warning("字幕“%s”无法使用：%s", path.name, exc)
    staged = PackLibrary(new, library.formats)
    names = _usable(staged, staged.names())
    if len({*library.names(), *names}) > MAX_PACKS:
        raise _too_many()
    _replace(names, staging.parent, new, old)
    return names


def _replace(names: list[str], root: Path, new: Path, old: Path) -> None:
    """把 ``new`` 里的字幕移到 ``root``，原来的同名字幕移到 ``old``。中途失败时全部移回原处。"""
    try:
        for name in names:
            if os.path.lexists(root / name):
                os.rename(root / name, old / name)
            os.rename(new / name, root / name)
    except OSError:
        for name in names:
            if not os.path.lexists(new / name):
                os.rename(root / name, new / name)
            if os.path.lexists(old / name):
                os.rename(old / name, root / name)
        raise
    shutil.rmtree(old, ignore_errors=True)


def _clean_up(staging: Path) -> None:
    shutil.rmtree(staging / "new", ignore_errors=True)
    # old 里还有文件，说明原来的字幕没能移回去，留着它们。
    for folder in (staging / "old", staging):
        with suppress(OSError):
            folder.rmdir()
