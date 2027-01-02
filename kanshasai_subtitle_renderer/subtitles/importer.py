"""把用户选择或上传的字幕复制到 ``subtitles/``：字幕文件、字体、文件夹和 ``.zip`` 压缩包。"""

from __future__ import annotations

import logging
import os
import secrets
import shutil
import zipfile
import zlib
from collections.abc import Callable, Collection, Generator
from contextlib import contextmanager, suppress
from pathlib import Path, PurePosixPath

from ..errors import error_summary
from .formats import SubtitleError, SubtitleFormat
from .packs import (
    FONT_TYPES,
    MANIFEST_NAME,
    MAX_FONT_BYTES,
    MAX_FONTS,
    MAX_PACKS,
    MAX_TRACK_BYTES,
    PackLibrary,
    copy_pack,
    is_link,
    is_safe_name,
    is_track,
    pack_paths,
)

ARCHIVE_SUFFIX = ".zip"
# 一次上传的正文，以及一个压缩包解开的内容，最多这么大、这么多个文件。单个文件的上限仍是字幕和字体各自的上限。
MAX_IMPORT_BYTES = 512 * 1024 * 1024
MAX_IMPORT_FILES = 1000
# 压缩包里没有标明 UTF-8 的文件名，压缩软件用的是系统的编码，中文和日文 Windows 上不是 zipfile 假定的 cp437。
ARCHIVE_NAME_ENCODING = "oem" if os.name == "nt" else "cp437"

logger = logging.getLogger(__name__)


def import_subtitles(path_texts: list[str], library: PackLibrary) -> list[str]:
    """返回导入的字幕在 ``subtitles/`` 里的名称，至少有一个。已有的同名字幕会被替换。

    不能使用的字幕和压缩包跳过，原因写在命令窗口里。
    """
    root = library.root.resolve()
    kept, sources = [], []
    for text in path_texts:
        source = _find_source(text)
        if source == root:
            raise SubtitleError("选择的是存放字幕的文件夹，里面的字幕不用导入。")
        if root in source.parents:
            # 已经在里面的字幕不复制，否则替换同名的文件夹时，会连同要复制的文件一起删掉。
            kept.append(source.relative_to(root).parts[0])
        else:
            sources.append(source)
    names = _usable(library, kept)
    if sources:
        with _staging(root) as staging:
            names += _import(sources, library, staging)
    return _at_least_one(names)


def import_upload(receive: Callable[[Path], None], library: PackLibrary) -> list[str]:
    """``receive`` 把上传的文件写进给它的文件夹，里面的每个文件和文件夹再按 ``import_subtitles`` 的规则导入。"""
    with _staging(library.root.resolve()) as staging:
        folder = staging / "upload"
        folder.mkdir()
        receive(folder)
        return _at_least_one(_import(sorted(folder.iterdir()), library, staging))


def importable_suffixes(formats: Collection[SubtitleFormat]) -> list[str]:
    """可以单独选来导入的文件的扩展名：字幕、字体和压缩包。"""
    return [*(suffix for item in formats for suffix in item.suffixes), *FONT_TYPES, ARCHIVE_SUFFIX]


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


def _at_least_one(names: list[str]) -> list[str]:
    if not names:
        raise SubtitleError("没有可以使用的字幕。")
    return list(dict.fromkeys(names))


def _usable(library: PackLibrary, names: list[str]) -> list[str]:
    """读取这些字幕，返回能用的。"""
    usable = []
    for entry in library.entries(names):
        if entry.error is None:
            usable.append(entry.id)
        else:
            logger.warning("字幕“%s”无法使用：%s", entry.id, entry.error)
    return usable


@contextmanager
def _staging(root: Path) -> Generator[Path, None, None]:
    """导入时放临时文件的文件夹。

    以 . 开头的文件夹不会出现在字幕列表里。放在同一个磁盘上，检查完才能直接移过去。
    """
    try:
        root.mkdir(exist_ok=True)
        staging = root / f".import-{secrets.token_hex(8)}"
        staging.mkdir()
        try:
            yield staging
        finally:
            _clean_up(staging)
    except OSError as exc:
        raise SubtitleError(f"无法写入字幕文件夹：{error_summary(exc)}。") from exc


def _import(sources: list[Path], library: PackLibrary, staging: Path) -> list[str]:
    paths = _pack_paths(sources, library.formats, staging)
    if len(paths) > MAX_PACKS:
        raise _too_many()
    new, old = staging / "new", staging / "old"
    new.mkdir()
    old.mkdir()
    for path in paths:
        try:
            if os.path.lexists(new / path.name):
                raise SubtitleError("这次导入的内容里已经有同名的字幕。")
            copy_pack(path, new, library.formats)
        except SubtitleError as exc:
            logger.warning("字幕“%s”无法使用：%s", path.name, exc)
    staged = PackLibrary(new, library.formats)
    names = _usable(staged, staged.names())
    if len({*library.names(), *names}) > MAX_PACKS:
        raise _too_many()
    _replace(names, staging.parent, new, old)
    return names


def _pack_paths(sources: list[Path], formats: Collection[SubtitleFormat], staging: Path) -> list[Path]:
    """返回每份字幕的位置。压缩包解开后当成文件夹；单独的一个字幕文件和几个字体合成一个文件夹。"""
    folders, tracks, fonts, others = [], [], [], []
    for index, source in enumerate(sources):
        suffix = source.suffix.lower()
        if source.is_dir():
            folders.append(source)
        elif suffix == ARCHIVE_SUFFIX:
            try:
                folders.append(_extract(source, staging / f"zip-{index}", formats))
            except SubtitleError as exc:
                logger.warning("压缩包“%s”无法使用：%s", source.name, exc)
        elif suffix in FONT_TYPES:
            fonts.append(source)
        elif is_track(source.name, formats):
            tracks.append(source)
        else:
            # 留给 copy_pack 说明为什么不能用。
            others.append(source)
    if len(tracks) == 1 and fonts:
        # 和只有一个字幕文件的文件夹一样。有几个字幕文件时不知道字体属于谁，所以不带字体。
        track = tracks.pop()
        folders.append(_make_folder(staging / "files" / track.stem, [track, *fonts]))
    split = [
        path
        for index, folder in enumerate(folders)
        for path in _split_folder(folder, formats, staging / f"folder-{index}")
    ]
    return [*split, *tracks, *others]


def _split_folder(folder: Path, formats: Collection[SubtitleFormat], target: Path) -> list[Path]:
    """返回文件夹里每份字幕的位置。有几份又有字体时，在 ``target`` 里给每份合成一个带全部字体的文件夹。

    合成后不能用时只导入字幕文件，不带字体：字体太多或太大，或几个字幕文件只有扩展名不同，合成的文件夹会同名。
    """
    paths = pack_paths(folder, formats)
    if not 1 < len(paths) <= MAX_PACKS:
        return paths
    fonts = [
        path
        for path in sorted(folder.iterdir())
        if path.suffix.lower() in FONT_TYPES
        and not path.name.startswith(".")
        and path.is_file()
        and not is_link(os.lstat(path))
    ]
    if (
        not 0 < len(fonts) <= MAX_FONTS
        or any(font.stat().st_size > MAX_FONT_BYTES for font in fonts)
        or len({path.stem.casefold() for path in paths}) < len(paths)
    ):
        return paths
    # 链接不复制，留给 copy_pack 说明为什么不能用。
    return [path if is_link(os.lstat(path)) else _make_folder(target / path.stem, [path, *fonts]) for path in paths]


def _make_folder(folder: Path, files: list[Path]) -> Path:
    folder.mkdir(parents=True)
    for path in files:
        shutil.copyfile(path, folder / path.name)
    return folder


def _extract(archive: Path, target: Path, formats: Collection[SubtitleFormat]) -> Path:
    """解开压缩包里的字幕、字体和 ``subtitles.json``，返回装着它们的文件夹。其他文件用不到，不解开。

    每个文件的位置由这里逐段检查后拼出来，不交给 zipfile 决定，压缩包里的路径就指不到 ``target`` 外面。
    """
    folder = target / archive.stem
    try:
        with zipfile.ZipFile(archive) as source:
            files = {}
            for info in source.infolist():
                name = PurePosixPath(_entry_name(info))
                if info.is_dir() or not _is_wanted(name.name, formats):
                    continue
                if not all(is_safe_name(part) for part in name.parts):
                    raise SubtitleError(f"压缩包里的路径不能使用：{str(name)[:80]}")
                # 以 . 开头的文件和文件夹本来就不读取，macOS 放在 __MACOSX 里的文件也都以 . 开头。
                if any(part.startswith(".") for part in name.parts):
                    continue
                if info.file_size > max(MAX_TRACK_BYTES, MAX_FONT_BYTES):
                    raise SubtitleError(f"压缩包里的 {name.name[:80]} 太大。")
                files[folder.joinpath(*name.parts)] = info
            if not files:
                raise SubtitleError("压缩包里没有字幕文件。")
            if len(files) > MAX_IMPORT_FILES or sum(info.file_size for info in files.values()) > MAX_IMPORT_BYTES:
                raise SubtitleError("压缩包里的文件太多或太大。")
            for path, info in files.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                # zipfile 读出的内容不会超过 file_size，所以上面核对过的大小就是写入的上限。
                with source.open(info) as data, open(path, "wb") as output:
                    shutil.copyfileobj(data, output)
    except OSError as exc:
        raise SubtitleError(f"无法解开压缩包：{error_summary(exc)}。") from exc
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError) as exc:
        # 文件损坏、加了密码，或用了不支持的压缩方式。
        raise SubtitleError(f"无法解开压缩包：{exc}。") from exc
    # 压缩包常常把全部内容再套一层文件夹。
    while True:
        names = os.listdir(folder)
        if len(names) != 1 or not (folder / names[0]).is_dir():
            return folder
        folder = folder / names[0]


def _is_wanted(name: str, formats: Collection[SubtitleFormat]) -> bool:
    return is_track(name, formats) or Path(name).suffix.lower() in FONT_TYPES or name.lower() == MANIFEST_NAME


def _entry_name(info: zipfile.ZipInfo) -> str:
    """压缩包里的文件名，文件夹一律用 / 隔开。"""
    name = info.filename
    if not info.flag_bits & 0x800:
        # 没有标明 UTF-8 的名称，zipfile 按 cp437 读出来。用没有改动过的 orig_filename 还原成字节，再按实际的编码读。
        raw = info.orig_filename.encode("cp437")
        try:
            name = raw.decode("utf-8")
        except UnicodeDecodeError:
            name = raw.decode(ARCHIVE_NAME_ENCODING, "replace")
    return name.replace("\\", "/")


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
    for name in os.listdir(staging):
        # old 里还有文件，说明原来的字幕没能移回去，留着它们。
        if name != "old":
            shutil.rmtree(staging / name, ignore_errors=True)
    for folder in (staging / "old", staging):
        with suppress(OSError):
            folder.rmdir()
