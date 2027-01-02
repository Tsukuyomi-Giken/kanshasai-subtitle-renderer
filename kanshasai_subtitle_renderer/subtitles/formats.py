"""字幕格式。每种格式都把文件内容转换成 ASS，后面的步骤只需要处理 ASS。

字幕文件可能来自任何人，不要假设它的大小、编码或结构正确。
"""

from __future__ import annotations

import codecs
import html
import re
from collections.abc import Callable, Collection, Iterable, Iterator
from dataclasses import dataclass
from pathlib import PurePath
from typing import NamedTuple, Optional, Protocol

# 避免特意做坏的文件耗尽内存，正常的字幕远远达不到。
MAX_FORMAT_LINE_BYTES = 4096
# 检查的时间主要取决于行数。真实的双语特效字幕约 5.8 万行。嵌入的字体不逐行检查，不算在内。
MAX_LINES = 300_000
MAX_STYLES = 1000
MAX_STYLE_NAME_BYTES = 400
# SRT 和 VTT 的一条字幕最多这么多字。逐个转换标记要占用几十倍于文字的内存。
MAX_CUE_LENGTH = 10_000
DECODE_CHUNK_BYTES = 1024 * 1024

_SCRIPT_INFO = b"script info"
_STYLES = b"v4+ styles"
_SSA_STYLES = b"v4 styles"
_EVENTS = b"events"
_SECTION_LABELS = {_SCRIPT_INFO: "[Script Info]", _STYLES: "[V4+ Styles]", _EVENTS: "[Events]"}
# 这两节是 uuencode 数据，用的字符从 "!" 到 "`"，所以数据行也可能以 "[" 开头，不能当成新的小节。
_DATA_SECTIONS = frozenset({b"fonts", b"graphics"})
_UUENCODED_LINE = re.compile(rb"[!-`]+\Z")
_BRACKET_LINE = re.compile(rb"(?:\A|[\r\n])[ \t]*\[([^\r\n]*)")
_LINE = re.compile(rb"[^\r\n]+")
_LINE_END = re.compile(rb"\r\n|\r|\n")
_PLAY_RES = re.compile(rb"\s*PlayRes([XY])\s*:\s*(\d{1,5})\s*\Z", re.IGNORECASE)
_TIME = re.compile(rb"\s*(\d{1,3}):(\d{1,2}):(\d{1,2})[.:](\d{1,3})\s*\Z")


class SubtitleError(Exception):
    """说明文字是给使用者看的。"""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class TrackInfo:
    """时间是字幕文件里的秒数。"""

    play_res: Optional[tuple[int, int]]
    styles: tuple[str, ...]
    event_count: int
    first_time: Optional[float]
    last_time: Optional[float]


@dataclass(frozen=True)
class AssTrack:
    """完整的 ASS 字幕，编码是不带 BOM 的 UTF-8。

    ``start_seconds`` 是有字幕开始的那些整秒，用来判断字幕的计时方式。
    """

    data: bytes
    info: TrackInfo
    start_seconds: frozenset[int]


class SubtitleFormat(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def suffixes(self) -> tuple[str, ...]: ...

    @property
    def has_styles(self) -> bool: ...

    def to_ass(self, data: bytes) -> AssTrack: ...


class _Event(NamedTuple):
    line: tuple[int, int]
    start: Optional[float]
    end: Optional[float]
    style: bytes


def _section_name(text: bytes, current: bytes) -> Optional[bytes]:
    """``text`` 是一行里 "[" 后面的文字。这一行是小节标题时，返回小写的名称。"""
    name, bracket, rest = text.partition(b"]")
    if not bracket:
        return None
    name = name.strip().lower()
    if current not in _DATA_SECTIONS or not _UUENCODED_LINE.match(text.rstrip()):
        return name
    known = name in _DATA_SECTIONS or name == _EVENTS
    return name if known and not rest.strip() else None


def _sections(data: bytes) -> Iterator[tuple[bytes, int, int]]:
    """逐个返回每个小节的小写名称，以及内容的开始和结束位置。"""
    name, start = b"", 0
    for count, match in enumerate(_BRACKET_LINE.finditer(data), 1):
        if count > MAX_LINES:
            raise _too_many_lines()
        found = _section_name(match.group(1), name)
        if found is None:
            continue
        if name:
            yield name, start, match.start()
        name, start = found, match.end()
    if name:
        yield name, start, len(data)


def _too_many_lines() -> SubtitleError:
    return SubtitleError(f"字幕文件的行数太多，最多 {MAX_LINES} 行。")


def _count_lines(data: bytes, start: int, end: int) -> int:
    # 换行可能是 \r\n、\n 或 \r，取较多的一种。
    return max(data.count(b"\n", start, end), data.count(b"\r", start, end))


def _split_fields(text: bytes) -> list[bytes]:
    if len(text) > MAX_FORMAT_LINE_BYTES:
        raise SubtitleError("字幕文件的格式行太长。")
    return [field.strip().lower() for field in text.split(b",")]


def _seconds(text: bytes) -> Optional[float]:
    match = _TIME.match(text)
    if match is None:
        return None
    hours, minutes, seconds, fraction = match.groups()
    whole = int(hours) * 3600 + int(minutes) * 60 + int(seconds)
    return round(whole + int(fraction) / 10 ** len(fraction), 3)


def _events(data: bytes, start: int, end: int) -> Iterator[_Event]:
    start_at, end_at, style_at = 1, 2, 3  # 没有格式行时，按 ASS 的默认顺序。
    for match in _LINE.finditer(data, start, end):
        kind, _, text = match.group().partition(b":")
        kind = kind.strip()
        if kind == b"Dialogue":
            fields = text.split(b",", max(start_at, end_at, style_at) + 1)
            if len(fields) > max(start_at, end_at, style_at):
                yield _Event(match.span(), _seconds(fields[start_at]), _seconds(fields[end_at]), fields[style_at])
        elif kind == b"Format":
            names = _split_fields(text)
            try:
                start_at, end_at, style_at = (names.index(name) for name in (b"start", b"end", b"style"))
            except ValueError:
                raise SubtitleError("字幕文件的 [Events] 格式行不完整。") from None


def _style_names(data: bytes, start: int, end: int) -> Iterator[bytes]:
    name_at = 0
    for match in _LINE.finditer(data, start, end):
        kind, _, text = match.group().partition(b":")
        kind = kind.strip()
        if kind == b"Style":
            fields = text.split(b",", name_at + 1)
            if len(fields) > name_at:
                yield fields[name_at].strip()
        elif kind == b"Format":
            names = _split_fields(text)
            if b"name" not in names:
                raise SubtitleError("字幕文件的样式格式行不完整。")
            name_at = names.index(b"name")


def inspect_ass(data: bytes) -> AssTrack:
    """``data`` 必须是不带 BOM 的 UTF-8。"""
    required = (_SCRIPT_INFO, _STYLES, _EVENTS)
    seen: set[bytes] = set()
    play_res: dict[bytes, int] = {}
    styles: dict[str, None] = {}
    count = 0
    first: Optional[float] = None
    last: Optional[float] = None
    start_seconds: set[int] = set()
    lines = 0
    for name, start, end in _sections(data):
        # 渲染器按样式一节的名称区分 ASS 和 SSA，不看扩展名，所以两种名称都接受。
        if name == _SSA_STYLES:
            name = _STYLES
        seen.add(name)
        if name in required:
            lines += _count_lines(data, start, end)
            if lines > MAX_LINES:
                raise _too_many_lines()
        if name == _SCRIPT_INFO:
            for line in _LINE.finditer(data, start, end):
                match = _PLAY_RES.match(line.group())
                if match is not None:
                    play_res[match.group(1).upper()] = int(match.group(2))
        elif name == _STYLES:
            for style in _style_names(data, start, end):
                if len(style) > MAX_STYLE_NAME_BYTES or len(styles) >= MAX_STYLES:
                    raise SubtitleError("字幕文件的样式太多，或样式名太长。")
                styles[style.decode("utf-8")] = None
        elif name == _EVENTS:
            for event in _events(data, start, end):
                count += 1
                if event.start is not None and event.end is not None:
                    first = event.start if first is None else min(first, event.start)
                    last = event.end if last is None else max(last, event.end)
                    start_seconds.add(int(event.start))
    missing = [_SECTION_LABELS[name] for name in required if name not in seen]
    if missing:
        raise SubtitleError(f"字幕文件缺少 {'、'.join(missing)}。")
    width, height = play_res.get(b"X"), play_res.get(b"Y")
    size = (width, height) if width and height else None
    return AssTrack(data, TrackInfo(size, tuple(styles), count, first, last), frozenset(start_seconds))


def without_styles(data: bytes, hidden: Collection[str]) -> bytes:
    """去掉使用了 ``hidden`` 里样式的 Dialogue 行，其他内容保持原样。"""
    names = {name.encode("utf-8") for name in hidden}
    view = memoryview(data)
    pieces: list[memoryview] = []
    kept_to = 0
    for name, start, end in _sections(data):
        if name != _EVENTS:
            continue
        for event in _events(data, start, end):
            # 旧脚本常把样式写成 "*Default"，绘制时会忽略星号。
            style = event.style.strip()
            if style not in names and style.lstrip(b"*") not in names:
                continue
            line_start, line_end = event.line
            newline = _LINE_END.match(data, line_end)
            pieces.append(view[kept_to:line_start])
            kept_to = newline.end() if newline is not None else line_end
    pieces.append(view[kept_to:])
    return b"".join(pieces)


def _to_utf8(data: bytes) -> bytes:
    """转换成不带 BOM 的 UTF-8。分段解码，因为一次解码大文件要占用几倍于文件的内存。"""
    encoding = "utf-16" if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else "utf-8"
    data = data.removeprefix(codecs.BOM_UTF8)
    decoder = codecs.getincrementaldecoder(encoding)("strict")
    pieces: list[bytes] = []
    try:
        for start in range(0, len(data), DECODE_CHUNK_BYTES):
            text = decoder.decode(data[start : start + DECODE_CHUNK_BYTES])
            if encoding != "utf-8":
                pieces.append(text.encode("utf-8"))
        decoder.decode(b"", final=True)
    except UnicodeError:
        raise SubtitleError("字幕文件不是 UTF-8 或带 BOM 的 UTF-16，请另存为 UTF-8。") from None
    result = data if encoding == "utf-8" else b"".join(pieces)
    if b"\0" in result:
        raise SubtitleError("字幕文件不是文本文件。")
    return result


class AssFormat:
    """渲染器能直接读 ASS 和 SSA，所以内容保持原样。"""

    name = "ass"
    suffixes = (".ass",)
    has_styles = True

    def to_ass(self, data: bytes) -> AssTrack:
        return inspect_ass(_to_utf8(data))


class SsaFormat(AssFormat):
    name = "ssa"
    suffixes = (".ssa",)


# SRT 和 VTT 没有样式，统一用这一种。字体名不对应任何字体，所以用默认字体绘制；字幕带了字体时换成它的名称。
_PLAIN_FONT = "sans-serif"
_PLAIN_HEADER = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, \
StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{_PLAIN_FONT},72,&H00FFFFFF,&H00FFFFFF,&H00101010,&H00000000,0,0,0,0,100,100,0,0,1,4,0,2,100,100,60,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
_CUE_TIME = r"(?:(\d{1,3}):)?(\d{1,2}):(\d{1,2})[,.](\d{1,3})"
_CUE_TIMES = re.compile(rf"\s*{_CUE_TIME}\s*-->\s*{_CUE_TIME}(?!\d)", re.ASCII)
_SKIPPED_BLOCK = re.compile(r"(?:NOTE|STYLE|REGION)(?:\s|\Z)")
_VTT_HEADER = re.compile(r"WEBVTT(?:\s|\Z)")
_TAG_NAME = re.compile(r"</?([A-Za-z]*)")
_TEXT_TAGS = frozenset("ibu")
_SRT_OVERRIDE = re.compile(r"an[1-9]|[ibu][01]")
# 两种格式里会被当成标记的文字，其余的都是要显示的文字。SRT 里的 "<3" 不是标签。
_SRT_MARKUP = re.compile(r"</?[A-Za-z][^<>]*>|\{\\[^{}]*\}")
_VTT_MARKUP = re.compile(r"<[^<>]*>")
_ENTITY = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9A-Fa-f]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")


def _ass_time(hours: Optional[str], minutes: str, seconds: str, fraction: str) -> str:
    milliseconds = int(fraction.ljust(3, "0"))
    total = (int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds)) * 100 + (milliseconds + 5) // 10
    return f"{total // 360000}:{total // 6000 % 60:02}:{total // 100 % 60:02}.{total % 100:02}"


def _ass_markup(markup: str) -> str:
    """只留下斜体、粗体、下划线和对齐位置，其他标记去掉。"""
    if markup.startswith("{"):
        tags = [tag for tag in markup[1:-1].split("\\") if _SRT_OVERRIDE.fullmatch(tag)]
    else:
        name = _TAG_NAME.match(markup)
        tag = name.group(1).lower() if name is not None else ""
        tags = [tag + ("0" if markup.startswith("</") else "1")] if tag in _TEXT_TAGS else []
    return "{" + "".join("\\" + tag for tag in tags) + "}" if tags else ""


def _ass_text(text: str) -> str:
    """让文字原样显示，不会变成 ASS 的标记或新的一行。反斜杠后面加一个不显示的字符，它就不会与后面的字组成标记。"""
    return re.sub(r"\r\n|\r|\n", r"\\N", text.replace("\\", "\\\u2060").replace("{", "\\{"))


def _cues(text: str) -> Iterator[tuple[str, str, str]]:
    """逐条返回开始时间、结束时间和文字。空行结束一条字幕，时间行以外的内容（编号、说明）不属于字幕。"""
    times: Optional[tuple[str, str]] = None
    lines: list[str] = []
    new_block, skipped = True, False
    for line in (*re.split(r"\r\n|\r|\n", text), ""):
        blank = not line.strip()
        if new_block:
            skipped = _SKIPPED_BLOCK.match(line) is not None
        new_block = blank
        match = None if skipped else _CUE_TIMES.match(line)
        if blank or match is not None:
            if times is not None and lines:
                yield (*times, "\n".join(lines))
            times, lines = None, []
        if match is not None:
            fields = match.groups()
            times = _ass_time(*fields[:4]), _ass_time(*fields[4:])
        elif times is not None and not blank:
            lines.append(line)


def _plain_to_ass(text: str, markup: re.Pattern[str], plain: Callable[[str], str] = str) -> AssTrack:
    """``markup`` 找出标记，``plain`` 处理标记以外的文字。"""
    events = []
    for start, end, cue in _cues(text):
        if len(cue) > MAX_CUE_LENGTH:
            raise SubtitleError(f"有一条字幕太长，最多 {MAX_CUE_LENGTH} 个字。")
        pieces, done = [], 0
        for match in markup.finditer(cue):
            pieces += [_ass_text(plain(cue[done : match.start()])), _ass_markup(match.group())]
            done = match.end()
        pieces.append(_ass_text(plain(cue[done:])))
        events.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{''.join(pieces)}\n")
    if not events:
        raise SubtitleError("字幕文件里没有字幕，时间要写成 00:00:01,000 --> 00:00:02,000 这样。")
    return inspect_ass((_PLAIN_HEADER + "".join(events)).encode("utf-8"))


def with_font(data: bytes, family: str) -> bytes:
    """让没有样式的格式转换成的 ASS 使用这种字体。``family`` 不能有逗号和换行，见 ``font_family()``。"""
    return data.replace(f",{_PLAIN_FONT},".encode(), f",{family},".encode(), 1)


def _decode_plain(data: bytes) -> str:
    data = _to_utf8(data)
    if _count_lines(data, 0, len(data)) > MAX_LINES:
        raise _too_many_lines()
    return data.decode("utf-8")


class SrtFormat:
    name = "srt"
    suffixes = (".srt",)
    has_styles = False

    def to_ass(self, data: bytes) -> AssTrack:
        text = _decode_plain(data)
        if _VTT_HEADER.match(text):
            raise SubtitleError("字幕文件的内容是 WebVTT，请把扩展名改成 .vtt。")
        return _plain_to_ass(text, _SRT_MARKUP)


class VttFormat:
    name = "vtt"
    suffixes = (".vtt",)
    has_styles = False

    def to_ass(self, data: bytes) -> AssTrack:
        text = _decode_plain(data)
        if not _VTT_HEADER.match(text):
            raise SubtitleError("字幕文件的第一行不是 WEBVTT。")
        return _plain_to_ass(text, _VTT_MARKUP, lambda part: _ENTITY.sub(lambda match: html.unescape(match[0]), part))


# 增加字幕格式时，只需要在这里加一个转换成 ASS 的类。
FORMATS: tuple[SubtitleFormat, ...] = (AssFormat(), SsaFormat(), SrtFormat(), VttFormat())


def find_format(
    file_name: str, format_name: Optional[str] = None, formats: Iterable[SubtitleFormat] = FORMATS
) -> SubtitleFormat:
    """按扩展名选择格式。写明了格式名时，必须与扩展名一致。"""
    suffix = PurePath(file_name).suffix.lower()
    for item in formats:
        if suffix in item.suffixes and format_name in (None, item.name):
            return item
    raise SubtitleError("不支持这种字幕格式。")
