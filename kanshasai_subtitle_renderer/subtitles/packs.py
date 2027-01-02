"""查找和读取 ``subtitles/`` 里的字幕：单个字幕文件，或装着字幕的文件夹。

多数人手上只有一个字幕文件，所以直接放进去就能用；``subtitles.json`` 是给字幕制作者的可选说明。

字幕可能来自任何人，而控制台可能以管理员身份运行。所以只读取直接放在字幕文件夹里的普通文件，不跟随链接，
也不接受带路径的文件名，否则一份字幕就能让页面读到其他文件。
"""

from __future__ import annotations

import json
import os
import re
import stat
import threading
import unicodedata
from collections import OrderedDict
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from typing import Any, Optional

from ..errors import error_summary
from ..specs import BROADCAST_SHOW_START_SECONDS, LIVE_EVENT_DURATION_SECONDS
from .font_name import font_family
from .formats import FORMATS, AssTrack, SubtitleError, SubtitleFormat, TrackInfo, find_format, with_font, without_styles

MANIFEST_NAME = "subtitles.json"
MAX_PACKS = 64
MAX_MANIFEST_BYTES = 64 * 1024
MAX_TRACK_BYTES = 64 * 1024 * 1024
MAX_FONTS = 32
MAX_FONT_BYTES = 64 * 1024 * 1024
MAX_TEXT_LENGTH = 200
MAX_LANGUAGES = 8
MAX_FILTER_STYLES = 200
MAX_TIME_BASE_SECONDS = 86400.0
# 够放一份字幕的全部语言版和单语言版。一份可能有几十 MB，所以不多留。
CACHED_TRACKS = 2
# 占比不超过这个值的字幕不用来判断计时方式，它们可能是制作信息或等待画面。
CREDITS_SHARE = 0.02
FONT_TYPES = {".ttf": "font/ttf", ".otf": "font/otf", ".ttc": "font/collection", ".woff2": "font/woff2"}
FIELDS = frozenset({"title", "language", "author", "license", "file", "format", "fonts", "styles", "time_base"})

_LANGUAGE = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8}){0,3}\Z")
_FORBIDDEN_CHARACTERS = frozenset('<>:"/\\|?*')
_RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"{device}{number}" for device in ("com", "lpt") for number in "0123456789¹²³"}
)
# 符号链接和目录联接的重解析标记带有这一位。网盘的占位文件没有，仍然可以使用。
_NAME_SURROGATE_TAG = 0x20000000


@dataclass(frozen=True)
class PackFile:
    name: str
    size: int
    modified: int


@dataclass(frozen=True)
class Pack:
    """一份字幕：字幕文件、字体和说明。文件都直接放在 ``folder`` 里。

    只有 ``subtitles.json`` 写了 ``time_base`` 时，这里才有值。
    """

    id: str
    folder: Path
    title: str
    file: PackFile
    format: SubtitleFormat
    language: Optional[str] = None
    author: Optional[str] = None
    license: Optional[str] = None
    fonts: tuple[PackFile, ...] = ()
    styles: dict[str, tuple[str, ...]] = field(default_factory=dict)
    time_base: Optional[float] = None

    @property
    def languages(self) -> tuple[str, ...]:
        return tuple(self.styles) or ((self.language,) if self.language else ())


@dataclass(frozen=True)
class PackEntry:
    """列表里的一项：能用的字幕和它的信息，或者不能使用的原因。

    演出开始时，字幕文件里的时间是 ``time_base`` 秒。
    """

    id: str
    pack: Optional[Pack] = None
    info: Optional[TrackInfo] = None
    error: Optional[str] = None
    time_base: float = 0.0


@dataclass(frozen=True)
class _TrackFacts:
    info: TrackInfo
    time_base: float


def _is_plain_text(value: str) -> bool:
    return not any(unicodedata.category(character) in ("Cc", "Cs") for character in value)


def _shown(value: str) -> str:
    """缩短要写进提示里的名称，并换掉 JSON 不能表示的字符。"""
    text = "".join(character if _is_plain_text(character) else "�" for character in value[:40])
    return text + "…" if len(value) > 40 else text


def _suffix(name: str) -> str:
    return PurePath(name).suffix.lower()


def _is_track(name: str, formats: Iterable[SubtitleFormat]) -> bool:
    return any(_suffix(name) in item.suffixes for item in formats)


def _display_order(name: str) -> tuple[str, str]:
    return name.casefold(), name


def is_safe_name(name: str) -> bool:
    """是不是普通的文件名。排除路径、设备名，以及 Windows 会当成另一个文件的写法。"""
    if not name or len(name) > MAX_TEXT_LENGTH or name != name.strip() or name.endswith("."):
        return False
    if not _is_plain_text(name) or _FORBIDDEN_CHARACTERS.intersection(name):
        return False
    return name.partition(".")[0].rstrip().lower() not in _RESERVED_NAMES


def is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_reparse_tag", 0) & _NAME_SURROGATE_TAG)


def _file_names(folder: Path) -> frozenset[str]:
    try:
        return frozenset(os.listdir(folder))
    except OSError as exc:
        raise SubtitleError(f"无法打开文件夹：{error_summary(exc)}。") from exc


def _find_file(folder: Path, names: Collection[str], name: str, limit: int) -> PackFile:
    # 与磁盘上的名称比较，因为 Windows 会用不同的写法打开同一个文件。
    if name not in names:
        raise SubtitleError(f"找不到 {_shown(name)}，文件名和大小写要完全一致。")
    if not is_safe_name(name):
        raise SubtitleError(f"{_shown(name)} 的文件名不能使用，请改名。")
    try:
        info = os.lstat(folder / name)
    except OSError as exc:
        raise SubtitleError(f"无法读取 {_shown(name)}：{error_summary(exc)}。") from exc
    if is_link(info) or not stat.S_ISREG(info.st_mode):
        raise SubtitleError(f"{_shown(name)} 不是普通文件。")
    if info.st_size > limit:
        raise _too_large(name, limit)
    return PackFile(name, info.st_size, info.st_mtime_ns)


def _too_large(name: str, limit: int) -> SubtitleError:
    size = f"{limit // (1024 * 1024)} MB" if limit >= 1024 * 1024 else f"{limit // 1024} KB"
    return SubtitleError(f"{_shown(name)} 太大，最多 {size}。")


def _read_file(folder: Path, name: str, limit: int) -> bytes:
    path = folder / name
    try:
        expected = os.lstat(path)
        with open(path, "rb") as stream:
            # 打开后再核对是不是同一个文件：检查之后，它可能已经被换成指向别处的链接。
            if is_link(expected) or not os.path.samestat(expected, os.fstat(stream.fileno())):
                raise SubtitleError(f"{_shown(name)} 不是普通文件。")
            data = stream.read(limit + 1)
    except OSError as exc:
        raise SubtitleError(f"无法读取 {_shown(name)}：{error_summary(exc)}。") from exc
    if len(data) > limit:
        raise _too_large(name, limit)
    return data


def _text_field(source: dict[str, Any], key: str) -> Optional[str]:
    value = source.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > MAX_TEXT_LENGTH or not _is_plain_text(value):
        raise SubtitleError(f"{MANIFEST_NAME} 的 {key} 必须是一行文字，最多 {MAX_TEXT_LENGTH} 个字。")
    return value.strip() or None


def _required_text(source: dict[str, Any], key: str) -> str:
    value = _text_field(source, key)
    if value is None:
        raise SubtitleError(f"{MANIFEST_NAME} 缺少 {key}。")
    return value


def _language(value: object) -> str:
    if not isinstance(value, str) or not _LANGUAGE.match(value):
        raise SubtitleError(f"{MANIFEST_NAME} 的语言要写成 zh-CN、ja 这样的代码。")
    return value


def _file_name(value: object, key: str) -> str:
    if not isinstance(value, str) or not is_safe_name(value):
        raise SubtitleError(f"{MANIFEST_NAME} 的 {key} 只能写字幕包里的文件名，不能带文件夹。")
    return value


def _font_names(value: object) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_FONTS:
        raise SubtitleError(f"{MANIFEST_NAME} 的 fonts 必须是文件名列表，最多 {MAX_FONTS} 个。")
    names = [_file_name(item, "fonts") for item in value]
    if any(_suffix(name) not in FONT_TYPES for name in names):
        raise SubtitleError("字体只能是 .ttf、.otf、.ttc 或 .woff2 文件。")
    return names


def _style_filter(value: object, language: Optional[str]) -> dict[str, tuple[str, ...]]:
    """读取每种语言用到的样式。多语言字幕靠样式区分语言。"""
    if value is None:
        return {}
    if not isinstance(value, dict) or not 1 <= len(value) <= MAX_LANGUAGES:
        raise SubtitleError(f"{MANIFEST_NAME} 的 styles 必须按语言列出样式名，最多 {MAX_LANGUAGES} 种语言。")
    result = {}
    for key, names in value.items():
        if not isinstance(names, list) or not 1 <= len(names) <= MAX_FILTER_STYLES:
            raise SubtitleError(f"{MANIFEST_NAME} 的 styles 里，每种语言要有 1 到 {MAX_FILTER_STYLES} 个样式名。")
        if not all(isinstance(name, str) and _is_plain_text(name) for name in names):
            raise SubtitleError(f"{MANIFEST_NAME} 的 styles 里，样式名必须是一行文字。")
        result[_language(key)] = tuple(names)
    if language is None:
        raise SubtitleError(f"{MANIFEST_NAME} 写了 styles，就要写 language。")
    if language not in result:
        raise SubtitleError(f"{MANIFEST_NAME} 的 styles 里要有 language 写的语言。")
    return result


def _time_base(value: object) -> Optional[float]:
    if value is None:
        return None
    # 先比较再转换，因为太大的整数不能转换成 float。NaN 不能通过比较。
    if not isinstance(value, bool) and isinstance(value, (int, float)) and abs(value) <= MAX_TIME_BASE_SECONDS:
        return float(value)
    raise SubtitleError(f"{MANIFEST_NAME} 的 time_base 必须是秒数，最多 {MAX_TIME_BASE_SECONDS:.0f}。")


def _find_fonts(folder: Path, names: Collection[str], fonts: Iterable[str]) -> tuple[PackFile, ...]:
    return tuple(_find_file(folder, names, name, MAX_FONT_BYTES) for name in fonts)


def _load_file(path: Path, formats: Iterable[SubtitleFormat]) -> Pack:
    folder = path.parent
    return Pack(
        id=path.name,
        folder=folder,
        title=path.stem,
        file=_find_file(folder, _file_names(folder), path.name, MAX_TRACK_BYTES),
        format=find_format(path.name, formats=formats),
    )


def _visible(names: Iterable[str]) -> list[str]:
    return sorted((name for name in names if not name.startswith(".")), key=_display_order)


def _has_manifest(names: Iterable[str]) -> bool:
    # 大小写写错的说明文件也交给 _load_manifest，由它提示错误，而不是悄悄忽略。
    return any(name.lower() == MANIFEST_NAME for name in names)


def _load_plain_folder(folder: Path, names: Collection[str], formats: Collection[SubtitleFormat]) -> Pack:
    """没有 ``subtitles.json`` 时，使用唯一的字幕文件和全部字体。有几个字幕文件时不猜用哪个。"""
    visible = _visible(names)
    tracks = [name for name in visible if _is_track(name, formats)]
    if not tracks:
        raise SubtitleError("文件夹里没有字幕文件。")
    if len(tracks) > 1:
        raise SubtitleError(f"文件夹里有多个字幕文件，请只留一个，或在 {MANIFEST_NAME} 里写明用哪个。")
    fonts = [name for name in visible if _suffix(name) in FONT_TYPES]
    if len(fonts) > MAX_FONTS:
        raise SubtitleError(f"文件夹里的字体太多，最多 {MAX_FONTS} 个。")
    return Pack(
        id=folder.name,
        folder=folder,
        title=folder.name,
        file=_find_file(folder, names, tracks[0], MAX_TRACK_BYTES),
        format=find_format(tracks[0], formats=formats),
        fonts=_find_fonts(folder, names, fonts),
    )


def _load_manifest(folder: Path, names: Collection[str], formats: Iterable[SubtitleFormat]) -> Pack:
    _find_file(folder, names, MANIFEST_NAME, MAX_MANIFEST_BYTES)
    try:
        source = json.loads(_read_file(folder, MANIFEST_NAME, MAX_MANIFEST_BYTES).decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise SubtitleError(f"{MANIFEST_NAME} 不是有效的 UTF-8 JSON 文件。") from None
    if not isinstance(source, dict):
        raise SubtitleError(f"{MANIFEST_NAME} 必须是 JSON 对象。")
    # 不认识的字段直接报错，否则写错的字段名会被忽略，制作者找不到原因。
    unknown = sorted(set(source) - FIELDS)
    if unknown:
        raise SubtitleError(f"{MANIFEST_NAME} 有不认识的字段：{_shown(unknown[0])}。")
    language = _text_field(source, "language")
    if language is not None:
        language = _language(language)
    file_name = _file_name(_required_text(source, "file"), "file")
    subtitle_format = find_format(file_name, _text_field(source, "format"), formats)
    fonts = _font_names(source.get("fonts"))
    return Pack(
        id=folder.name,
        folder=folder,
        title=_required_text(source, "title"),
        file=_find_file(folder, names, file_name, MAX_TRACK_BYTES),
        format=subtitle_format,
        language=language,
        author=_text_field(source, "author"),
        license=_text_field(source, "license"),
        fonts=_find_fonts(folder, names, fonts),
        styles=_style_filter(source.get("styles"), language),
        time_base=_time_base(source.get("time_base")),
    )


def load_pack(path: Path, formats: Collection[SubtitleFormat] = FORMATS) -> Pack:
    """检查一个字幕文件，或装着字幕的文件夹。这里不读字幕内容。"""
    if not is_safe_name(path.name):
        raise SubtitleError("这个名称不能使用，请改名。")
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise SubtitleError(f"无法打开字幕：{error_summary(exc)}。") from exc
    if is_link(info):
        raise SubtitleError("字幕不能是快捷方式或链接。")
    if not stat.S_ISDIR(info.st_mode):
        return _load_file(path, formats)
    names = _file_names(path)
    if _has_manifest(names):
        return _load_manifest(path, names, formats)
    return _load_plain_folder(path, names, formats)


def pack_paths(path: Path, formats: Collection[SubtitleFormat] = FORMATS) -> list[Path]:
    """``path`` 里有哪几份字幕。没有 ``subtitles.json`` 的文件夹里有几个字幕文件时，每个文件是一份，其他情况是一份。"""
    if path.is_dir():
        names = _file_names(path)
        tracks = [name for name in _visible(names) if _is_track(name, formats)]
        if len(tracks) > 1 and not _has_manifest(names):
            return [path / name for name in tracks]
    return [path]


def copy_pack(path: Path, target: Path, formats: Collection[SubtitleFormat] = FORMATS) -> None:
    """检查一份字幕，把它用到的文件复制到 ``target`` 里，名称不变。"""
    pack = load_pack(path, formats)
    files = {pack.file.name: MAX_TRACK_BYTES, **{font.name: MAX_FONT_BYTES for font in pack.fonts}}
    if pack.folder == path:
        target = target / pack.id
        target.mkdir()
        if MANIFEST_NAME in _file_names(path):
            files[MANIFEST_NAME] = MAX_MANIFEST_BYTES
    for name, limit in files.items():
        (target / name).write_bytes(_read_file(pack.folder, name, limit))


def detect_time_base(start_seconds: Collection[int]) -> float:
    """判断演出开始时，字幕文件里的时间是多少秒。

    字幕要么按演出计时，要么按官方直播录像计时。超过演出总时长后还有不少字幕，或开头半小时几乎没有字幕，
    就是按录像计时。数有字幕开始的整秒，而不数条数，因为一秒钟的动态特效可以有几百条。
    """
    credits = len(start_seconds) * CREDITS_SHARE
    early = sum(second < BROADCAST_SHOW_START_SECONDS for second in start_seconds)
    late = sum(second > LIVE_EVENT_DURATION_SECONDS for second in start_seconds)
    return 0.0 if early > credits >= late else BROADCAST_SHOW_START_SECONDS


class PackLibrary:
    """查找字幕，并保留读取过的结果，直到文件改变。

    解析一份大字幕可能要几秒。``_parsing`` 让解析逐份进行，免得同时占用几份内存；``_lock`` 只在存取结果时占用，
    所以解析时，已经读过的字幕照常返回。
    """

    def __init__(self, root: Path, formats: Iterable[SubtitleFormat] = FORMATS) -> None:
        self.root = root
        self.formats = tuple(formats)
        self._parsing = threading.Lock()
        self._lock = threading.Lock()
        self._facts: dict[str, tuple[tuple[PackFile, str], _TrackFacts | SubtitleError]] = {}
        self._tracks: OrderedDict[tuple[str, PackFile, frozenset[str]], bytes] = OrderedDict()

    def names(self) -> list[str]:
        """按显示顺序返回字幕文件和子文件夹的名称。没有字幕文件夹就是没有字幕，不算错误。"""
        try:
            with os.scandir(self.root) as entries:
                names = [entry.name for entry in entries if not entry.name.startswith(".") and self._is_listed(entry)]
        except (FileNotFoundError, NotADirectoryError):
            return []
        except OSError as exc:
            raise SubtitleError(f"无法打开字幕文件夹：{error_summary(exc)}。") from exc
        return sorted(names, key=_display_order)

    def _is_listed(self, entry: os.DirEntry[str]) -> bool:
        # 链接也列出来，这样用户能看到它为什么不能用。
        if entry.is_symlink() or entry.is_dir(follow_symlinks=False):
            return True
        return _is_track(entry.name, self.formats) and entry.is_file(follow_symlinks=False)

    def entries(self, names: Iterable[str]) -> list[PackEntry]:
        """检查这些字幕，名称来自 ``names()``。一份有问题不影响其他的。"""
        result = []
        for name in names:
            try:
                pack = load_pack(self.root / name, self.formats)
                facts = self._track_facts(pack)
                time_base = facts.time_base if pack.time_base is None else pack.time_base
                result.append(PackEntry(name, pack=pack, info=facts.info, time_base=time_base))
            except SubtitleError as exc:
                result.append(PackEntry(_shown(name), error=str(exc)))
            except Exception as exc:
                result.append(PackEntry(_shown(name), error=f"无法读取字幕包：{error_summary(exc)}。"))
        return result

    def pack(self, pack_id: str) -> Pack:
        # 只接受磁盘上找到的名称，请求就不能指向别处。
        if pack_id not in self.names()[:MAX_PACKS]:
            raise SubtitleError("找不到这个字幕包。", 404)
        return load_pack(self.root / pack_id, self.formats)

    def track(self, pack: Pack, language: Optional[str] = None) -> bytes:
        """指定了语言时，去掉其他语言的字幕。没有样式的格式不能指定字体，所以用字幕带的第一个字体。"""
        data = self._track_data(pack, language)
        if pack.format.has_styles or not pack.fonts:
            return data
        family = font_family(self.font(pack, 0)[0])
        return data if family is None else with_font(data, family)

    def _track_data(self, pack: Pack, language: Optional[str]) -> bytes:
        if language is not None and language not in pack.languages:
            raise SubtitleError("这个字幕包没有所选语言。", 404)
        self._track_facts(pack)
        hidden: frozenset[str] = frozenset()
        if language is not None and pack.styles:
            shown = pack.styles[language]
            hidden = frozenset(name for names in pack.styles.values() for name in names if name not in shown)
        data = self._cached_track(pack, hidden)
        if data is not None:
            return data
        with self._parsing:
            # 等待期间，别的请求可能已经准备好了。
            data = self._cached_track(pack, hidden)
            if data is None:
                data = self._cached_track(pack, frozenset()) or self._parse(pack, self._read_track(pack)).data
                if hidden:
                    data = without_styles(data, hidden)
                    self._keep_track(pack, hidden, data)
            return data

    def font(self, pack: Pack, index: int) -> tuple[bytes, str]:
        if not 0 <= index < len(pack.fonts):
            raise SubtitleError("找不到这个字体。", 404)
        name = pack.fonts[index].name
        return _read_file(pack.folder, name, MAX_FONT_BYTES), FONT_TYPES[_suffix(name)]

    def _track_facts(self, pack: Pack) -> _TrackFacts:
        """解析失败也会记住，避免每次请求都重新解析坏文件。"""
        facts = self._known_facts(pack)
        if facts is None:
            with self._parsing:
                facts = self._known_facts(pack) or self._read_facts(pack)
        if isinstance(facts, SubtitleError):
            raise SubtitleError(str(facts))
        missing = {name for names in pack.styles.values() for name in names} - set(facts.info.styles)
        if missing:
            raise SubtitleError(f"字幕文件里没有样式 {_shown(min(missing))}。")
        return facts

    def _known_facts(self, pack: Pack) -> _TrackFacts | SubtitleError | None:
        with self._lock:
            known = self._facts.get(pack.id)
        return known[1] if known is not None and known[0] == (pack.file, pack.format.name) else None

    def _read_facts(self, pack: Pack) -> _TrackFacts | SubtitleError:
        data = self._read_track(pack)
        facts: _TrackFacts | SubtitleError
        try:
            track = self._parse(pack, data)
            facts = _TrackFacts(track.info, detect_time_base(track.start_seconds))
        except SubtitleError as exc:
            facts = exc
        with self._lock:
            if len(self._facts) >= MAX_PACKS:
                self._facts.clear()
            self._facts[pack.id] = ((pack.file, pack.format.name), facts)
        return facts

    @staticmethod
    def _read_track(pack: Pack) -> bytes:
        return _read_file(pack.folder, pack.file.name, MAX_TRACK_BYTES)

    def _parse(self, pack: Pack, data: bytes) -> AssTrack:
        track = pack.format.to_ass(data)
        self._keep_track(pack, frozenset(), track.data)
        return track

    def _cached_track(self, pack: Pack, hidden: frozenset[str]) -> Optional[bytes]:
        key = (pack.id, pack.file, hidden)
        with self._lock:
            data = self._tracks.get(key)
            if data is not None:
                self._tracks.move_to_end(key)
            return data

    def _keep_track(self, pack: Pack, hidden: frozenset[str], data: bytes) -> None:
        with self._lock:
            self._tracks[(pack.id, pack.file, hidden)] = data
            while len(self._tracks) > CACHED_TRACKS:
                self._tracks.popitem(last=False)
