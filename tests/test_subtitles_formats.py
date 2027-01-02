import sys
import unittest
from pathlib import Path
from unittest import mock

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer.subtitles import formats  # noqa: E402
from kanshasai_subtitle_renderer.subtitles.formats import AssFormat, SrtFormat, SsaFormat, SubtitleError, VttFormat  # noqa: E402

SCRIPT = """[Script Info]
; 测试用
Title: 示例
PlayResX: 1280
PlayResY: 720

[V4+ Styles]
Format: Name, Fontname, Fontsize
Style: 中文,Example,40
Style: Japanese,Example,30

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Comment: 0,0:00:00.00,9:00:00.00,中文,,0,0,0,,注释
Dialogue: 0,0:00:02.50,0:00:04.00,中文,,0,0,0,,{\\pos(1,2)\\fad(10,20)}第一行, 带逗号
Dialogue: 0,0:00:01.25,0:00:03.00,Japanese,,0,0,0,,[Fonts] line
Dialogue: 0,0:01:00.00,1:02:03.45,中文,,0,0,0,,最后一行
"""
# uuencode 数据可能以 "[" 开头，甚至正好拼成小节名称。
FONT_LINES = "[Fonts]\nfontname: a_0.ttf\n[ABC]DEF!#$\n[EVENTS]@@\n[V4+STYLES]\n[!!!\n"


def to_ass(text: str) -> formats.AssTrack:
    return AssFormat().to_ass(text.encode("utf-8"))


class AssFormatTest(unittest.TestCase):
    def test_reports_facts_and_keeps_the_script_unchanged(self) -> None:
        text = SCRIPT + "\n" + FONT_LINES
        track = to_ass(text)
        self.assertEqual(track.data, text.encode("utf-8"))
        self.assertEqual(track.info.play_res, (1280, 720))
        self.assertEqual(track.info.styles, ("中文", "Japanese"))
        self.assertEqual(track.info.event_count, 3)
        self.assertEqual((track.info.first_time, track.info.last_time), (1.25, 3723.45))

    def test_start_seconds_count_each_second_once_and_ignore_comments(self) -> None:
        self.assertEqual(to_ass(SCRIPT).start_seconds, {1, 2, 60})
        sign = "Dialogue: 0,0:00:07.%02d,0:00:09.00,中文,,0,0,0,,x\n"
        self.assertEqual(to_ass(SCRIPT + "".join(sign % index for index in range(100))).start_seconds, {1, 2, 7, 60})

    def test_every_supported_encoding_gives_the_same_script(self) -> None:
        expected = to_ass(SCRIPT)
        for encoding in ("utf-8-sig", "utf-16"):
            with self.subTest(encoding=encoding):
                self.assertEqual(AssFormat().to_ass(SCRIPT.encode(encoding)), expected)
        big_endian = b"\xfe\xff" + SCRIPT.encode("utf-16-be")
        self.assertEqual(AssFormat().to_ass(big_endian), expected)

    def test_decodes_characters_split_between_chunks(self) -> None:
        text = SCRIPT + "字" * formats.DECODE_CHUNK_BYTES
        for encoding in ("utf-8", "utf-16"):
            with self.subTest(encoding=encoding):
                self.assertEqual(AssFormat().to_ass(text.encode(encoding)).data, text.encode("utf-8"))

    def test_other_encodings_and_binary_data_are_rejected(self) -> None:
        for data in (
            SCRIPT.encode("gb18030"),
            SCRIPT.encode("utf-16-le"),
            SCRIPT.encode("utf-8")[:-1] + "行".encode()[:2],
            (SCRIPT + "\0").encode("utf-8"),
            b"\xff\xfe\x00",
        ):
            with self.subTest(data=data[:4]), self.assertRaises(SubtitleError):
                AssFormat().to_ass(data)

    def test_all_line_endings_work(self) -> None:
        expected = to_ass(SCRIPT).info
        for ending in ("\r\n", "\r"):
            with self.subTest(ending=ending):
                self.assertEqual(to_ass(SCRIPT.replace("\n", ending)).info, expected)

    def test_font_data_is_not_mistaken_for_sections(self) -> None:
        fonts_first = SCRIPT.replace("[V4+ Styles]", FONT_LINES + "\n[V4+ Styles]")
        track = to_ass(fonts_first)
        self.assertEqual(track.info, to_ass(SCRIPT).info)
        names = [name for name, _start, _end in formats._sections(track.data)]
        self.assertEqual(names, [b"script info", b"fonts", b"v4+ styles", b"events"])

    def test_missing_sections_are_named(self) -> None:
        with self.assertRaisesRegex(SubtitleError, r"缺少 \[V4\+ Styles\]、\[Events\]。"):
            to_ass("[Script Info]\nTitle: x\n" + FONT_LINES)
        with self.assertRaisesRegex(SubtitleError, r"缺少 \[Script Info\]"):
            to_ass("plain text")

    def test_reads_the_field_order_of_the_format_line(self) -> None:
        head = "[Script Info]\n[V4+ Styles]\n[Events]\nFormat: Style, End, Start, Text\n"
        text = head + "Dialogue: A,0:00:09.00,0:00:00.75,x\nDialogue: B,0:00:05.00,0:00:01.00,y\n"
        info = to_ass(text).info
        self.assertEqual((info.first_time, info.last_time), (0.75, 9.0))
        self.assertNotIn(b"Dialogue: A", formats.without_styles(text.encode("utf-8"), {"A"}))
        with self.assertRaises(SubtitleError):
            to_ass(SCRIPT.replace("Format: Layer, Start,", "Format: Layer, Begin,"))

    def test_missing_play_res_and_bad_times_are_not_errors(self) -> None:
        info = to_ass(
            "[Script Info]\nPlayResX: 1280\n[V4+ Styles]\n[Events]\nDialogue: 0,x,y,Default,,0,0,0,,a\nDialogue: 0\n"
        ).info
        self.assertEqual(info, formats.TrackInfo(None, (), 1, None, None))
        self.assertEqual(to_ass(SCRIPT.replace("0:00:02.50", "x")).start_seconds, {1, 60})

    def test_too_many_or_too_long_style_names_are_rejected(self) -> None:
        many = "".join(f"Style: s{index},Example\n" for index in range(formats.MAX_STYLES + 1))
        for styles in (many, "Style: " + "x" * 500 + ",Example\n"):
            with self.subTest(length=len(styles)), self.assertRaises(SubtitleError):
                to_ass(SCRIPT.replace("Style: Japanese,Example,30\n", styles))

    def test_too_many_lines_are_rejected_before_they_are_read(self) -> None:
        many = formats.MAX_LINES + 1
        for name, text in (
            ("events", SCRIPT + "Dialogue:0,,,A\n" * many),
            ("blank lines", SCRIPT + "\r" * many),
            ("brackets", SCRIPT + "[x\n" * many),
            ("script info", "[Script Info]\n" + "a\r\n" * many + SCRIPT),
        ):
            with (
                self.subTest(name=name),
                mock.patch.object(formats, "_events", side_effect=AssertionError("read")),
                self.assertRaisesRegex(SubtitleError, f"行数太多，最多 {formats.MAX_LINES} 行"),
            ):
                AssFormat().to_ass(text.encode("utf-8"))

    def test_lines_of_embedded_fonts_do_not_count(self) -> None:
        fonts = "[Fonts]\nfontname: a.ttf\n" + "!!!!\n" * 20
        with mock.patch.object(formats, "MAX_LINES", 15):
            self.assertGreater(AssFormat().to_ass((SCRIPT + fonts).encode("utf-8")).info.event_count, 0)

    def test_hiding_styles_removes_only_their_dialogue_lines(self) -> None:
        for ending in ("\n", "\r\n"):
            with self.subTest(ending=ending):
                text = (SCRIPT + FONT_LINES).replace("\n", ending)
                filtered = formats.without_styles(text.encode("utf-8"), {"中文"}).decode("utf-8")
                kept = [line for line in text.split(ending) if not (line.startswith("Dialogue") and "中文" in line)]
                self.assertEqual(filtered, ending.join(kept))
        self.assertEqual(formats.without_styles(SCRIPT.encode("utf-8"), ()), SCRIPT.encode("utf-8"))


SSA_SCRIPT = (
    SCRIPT.replace("[V4+ Styles]", "[V4 Styles]")
    .replace("Format: Layer", "Format: Marked")
    .replace(": 0,", ": Marked=0,")
)


class SsaFormatTest(unittest.TestCase):
    def test_the_script_is_kept_and_its_styles_are_listed(self) -> None:
        track = SsaFormat().to_ass(SSA_SCRIPT.encode("utf-16"))
        self.assertEqual(track.data, SSA_SCRIPT.encode("utf-8"))
        self.assertEqual(track.info, to_ass(SCRIPT).info)
        self.assertEqual(track.start_seconds, {1, 2, 60})

    def test_either_styles_section_fits_either_extension(self) -> None:
        both = SCRIPT.replace("[Events]", "[V4 Styles]\nStyle: Old,Example,30\n[Events]", 1)
        for item in (AssFormat(), SsaFormat()):
            for script, styles in (
                (SCRIPT, ("中文", "Japanese")),
                (SSA_SCRIPT, ("中文", "Japanese")),
                (both, ("中文", "Japanese", "Old")),
            ):
                with self.subTest(format=item.name, script=script):
                    track = item.to_ass(script.encode("utf-8"))
                    self.assertEqual((track.data, track.info.styles), (script.encode("utf-8"), styles))
            with self.assertRaisesRegex(SubtitleError, r"缺少 \[V4\+ Styles\]。"):
                item.to_ass(SCRIPT.replace("[V4+ Styles]", "[Other]").encode("utf-8"))

    def test_a_star_before_the_style_name_does_not_matter(self) -> None:
        text = SSA_SCRIPT.replace(",Japanese,,", ",*Japanese,,")
        kept = formats.without_styles(text.encode("utf-8"), {"Japanese"}).decode("utf-8")
        self.assertNotIn("*Japanese", kept)
        self.assertEqual(kept.count("Dialogue"), 2)


def srt(text: str) -> formats.AssTrack:
    return SrtFormat().to_ass(text.encode("utf-8"))


def vtt(text: str) -> formats.AssTrack:
    return VttFormat().to_ass(text.encode("utf-8"))


def dialogue(track: formats.AssTrack) -> list[str]:
    """返回每条字幕的“开始,结束,文字”。"""
    lines = [line for line in track.data.decode("utf-8").split("\n") if line.startswith("Dialogue: ")]
    return [",".join((*line.split(",", 3)[1:3], line.split(",", 9)[9])) for line in lines]


def srt_text(text: str) -> str:
    track = srt(f"1\n00:00:01,000 --> 00:00:02,000\n{text}\n")
    (line,) = dialogue(track)
    return line.split(",", 2)[2]


def vtt_text(text: str) -> str:
    (line,) = dialogue(vtt(f"WEBVTT\n\n00:01.000 --> 00:02.000\n{text}\n"))
    return line.split(",", 2)[2]


class SrtFormatTest(unittest.TestCase):
    SAMPLE = (
        "1\n00:00:01,500 --> 00:00:03,004\n第一行, 逗号\n第二行\n\n2\n01:02:03.995 --> 01:02:05,000 X1:1 X2:2\n尾\n"
    )

    def test_times_and_line_breaks(self) -> None:
        track = srt(self.SAMPLE)
        self.assertEqual(dialogue(track), ["0:00:01.50,0:00:03.00,第一行, 逗号\\N第二行", "1:02:04.00,1:02:05.00,尾"])
        self.assertEqual(track.info, formats.TrackInfo((1920, 1080), ("Default",), 2, 1.5, 3725.0))
        self.assertEqual(track.start_seconds, {1, 3724})

    def test_encodings_and_line_endings_give_the_same_script(self) -> None:
        expected = srt(self.SAMPLE)
        for encoding in ("utf-8-sig", "utf-16"):
            for ending in ("\n", "\r\n", "\r"):
                with self.subTest(encoding=encoding, ending=ending):
                    data = self.SAMPLE.replace("\n", ending).encode(encoding)
                    self.assertEqual(SrtFormat().to_ass(data), expected)
        for data in (self.SAMPLE.encode("gb18030"), (self.SAMPLE + "\0").encode("utf-8")):
            with self.subTest(data=data[:4]), self.assertRaises(SubtitleError):
                SrtFormat().to_ass(data)

    def test_empty_cues_and_text_outside_cues_are_not_shown(self) -> None:
        text = "说明\n\n1\n00:00:01,000 --> 00:00:02,000\n\n2\n00:00:03,000 --> 00:00:04,000\n字\n \n多余\n"
        self.assertEqual(dialogue(srt(text)), ["0:00:03.00,0:00:04.00,字"])

    def test_basic_tags_are_kept_and_others_dropped(self) -> None:
        for source, expected in (
            ("<i>a</i> <B>b</B> <u>c</u>", r"{\i1}a{\i0} {\b1}b{\b0} {\u1}c{\u0}"),
            ('<font color="red">a</font><br/>b', "ab"),
            (r"{\an8}a", r"{\an8}a"),
            (r"{\an8\pos(1,2)\b1\fnX}a{\i0}", r"{\an8\b1}a{\i0}"),
            (r"{\p1}m 0 0{\t(0,9,\b1)}", "m 0 0"),
            ("1 < 2 > 1 <3", "1 < 2 > 1 <3"),
            ("&amp;", "&amp;"),
        ):
            with self.subTest(source=source):
                self.assertEqual(srt_text(source), expected)

    def test_text_cannot_become_ass_markup_or_lines(self) -> None:
        for source, expected in (
            ("{x}", r"\{x}"),
            ("{\\an8", "\\{\\\u2060an8"),
            ("C:\\Name\\h", "C:\\\u2060Name\\\u2060h"),
            ("\\{\\pos(1,2)}{\\i1}", "\\\u2060{\\i1}"),
            ("a\nDialogue: 0,0:00:01.00,0:00:02.00,x\n[Fonts]", r"a\NDialogue: 0,0:00:01.00,0:00:02.00,x\N[Fonts]"),
            ("a\x0b\u2028[Events]", "a\x0b\u2028[Events]"),
        ):
            with self.subTest(source=source):
                self.assertEqual(srt_text(source), expected)

    def test_other_files_are_rejected(self) -> None:
        for text, message in (
            ("", "没有字幕"),
            ("plain text", "没有字幕"),
            (SCRIPT, "没有字幕"),
            ("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\na\n", "WebVTT"),
        ):
            with self.subTest(text=text[:10]), self.assertRaisesRegex(SubtitleError, message):
                srt(text)

    def test_too_many_lines_are_rejected_before_they_are_read(self) -> None:
        many = formats.MAX_LINES + 1
        for convert, text in ((srt, "\n" * many), (vtt, "WEBVTT\r" + "\r" * many)):
            with (
                mock.patch.object(formats, "_cues", side_effect=AssertionError("read")),
                self.assertRaisesRegex(SubtitleError, "行数太多"),
            ):
                convert(text)

    def test_a_very_long_cue_is_rejected(self) -> None:
        self.assertEqual(srt_text("字" * formats.MAX_CUE_LENGTH), "字" * formats.MAX_CUE_LENGTH)
        for convert in (srt_text, vtt_text):
            with self.assertRaisesRegex(SubtitleError, "太长"):
                convert("<i>" * formats.MAX_CUE_LENGTH)


class VttFormatTest(unittest.TestCase):
    def test_only_cues_are_read(self) -> None:
        text = (
            "WEBVTT - 标题\nKind: captions\n\nSTYLE\n::cue { color: red }\n\nREGION\nid:a\n\n"
            "NOTE 00:00:09.000 --> 00:00:10.000\n00:00:09.000 --> 00:00:10.000\n注释\n\n"
            "编号\n00:01.000 --> 00:02.500 align:start line:0\n甲\n乙\n\n01:00:00.000 --> 01:00:01.000\nNOTE\n"
        )
        self.assertEqual(dialogue(vtt(text)), ["0:00:01.00,0:00:02.50,甲\\N乙", "1:00:00.00,1:00:01.00,NOTE"])

    def test_tags_and_entities(self) -> None:
        for source, expected in (
            ("<i.a>a</i> <b>b</b> <u>c</u>", r"{\i1}a{\i0} {\b1}b{\b0} {\u1}c{\u0}"),
            ("<v Ray>a</v><c.red>b</c><00:00:01.500>c<ruby>d<rt>e</rt></ruby>", "abcde"),
            ("&lt;i&gt; &amp;amp; &#x5B57; &unknown; &", "<i> &amp; 字 &unknown; &"),
            ("&#123;&#92;an8&#125;", "\\{\\\u2060an8}"),
            ("a&#10;Dialogue: 0&#13;b", r"a\NDialogue: 0\Nb"),
            (r"{\an8}a", "\\{\\\u2060an8}a"),
            ("&#" + "9" * 5000 + ";", "&#" + "9" * 5000 + ";"),
        ):
            with self.subTest(source=source[:40]):
                self.assertEqual(vtt_text(source), expected)

    def test_other_files_are_rejected(self) -> None:
        for text, message in (
            (SrtFormatTest.SAMPLE, "第一行不是 WEBVTT"),
            ("WEBVTTX\n\n00:01.000 --> 00:02.000\na\n", "第一行不是 WEBVTT"),
            ("WEBVTT\n\n甲\n", "没有字幕"),
        ):
            with self.subTest(text=text[:10]), self.assertRaisesRegex(SubtitleError, message):
                vtt(text)


class FindFormatTest(unittest.TestCase):
    def test_formats_are_found_by_extension(self) -> None:
        for suffix in ("ass", "ssa", "srt", "vtt"):
            self.assertEqual(formats.find_format(f"show.{suffix}").name, suffix)
        self.assertEqual(formats.find_format("Show.ASS").name, "ass")
        self.assertEqual(formats.find_format("show.ass", "ass").name, "ass")
        for name, format_name in (("a.sub", None), ("a", None), ("a.srt", "ass"), ("a.ass", "srt")):
            with self.subTest(name=name, format=format_name), self.assertRaises(SubtitleError):
                formats.find_format(name, format_name)


if __name__ == "__main__":
    unittest.main()
