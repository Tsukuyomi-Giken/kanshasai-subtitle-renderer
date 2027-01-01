import itertools
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "kanshasai_subtitle_renderer" / "static"
SCHEMES = ("light", "dark")

# 页面上会叠在一起的文字和底色。
TEXT_PAIRS = [
    *((text, back) for text in ("text", "muted") for back in ("bg", "field", "soft")),
    *(("text", back) for back in ("hover", "pick", "ok-bg", "warn-bg", "error-bg")),
    *(("text-soft", back) for back in ("bg", "field", "soft", "hover")),
    ("link", "bg"),
    ("muted", "pick"),
    ("off-text", "off"),
    ("off-text", "bg"),
    ("error", "field"),
    *((kind, back) for kind in ("ok", "warn", "error") for back in ("bg", f"{kind}-bg")),
]
# 只在一种主题里出现的组合。
THEME_TEXT_PAIRS = {
    "film": [
        *((text, "bg-end") for text in ("text", "muted", "link", "ok", "warn", "error")),
        *((text, "panel") for text in ("text", "muted", "ok", "warn", "error")),
        ("text", "scan"),
        ("main-text", "main"),
    ],
}
# 按 WCAG 2 AA：文字 4.5:1，图形 3:1。禁用的文字标准里不要求，这里也查。
# 看得出控件边界和状态所需的线条、焦点框和选中色。
SHAPE_PAIRS = [("edge", "bg"), ("edge", "field"), ("focus", "bg"), ("accent", "bg"), ("accent", "pick")]


def _root_variables(name: str) -> dict[str, str]:
    source = re.sub(r"/\*.*?\*/", "", (STATIC / name).read_text(encoding="utf-8"), flags=re.S)
    block = source.split(":root {", 1)[1].split("\n}", 1)[0]
    return dict(re.findall(r"^\s*--([\w-]+):\s*(.+);$", block, flags=re.M))


def _color(variables: dict[str, str], name: str, scheme: str) -> str:
    value = variables[name]
    pair = re.fullmatch(r"light-dark\((#\w+), (#\w+)\)", value)
    if pair:
        return pair.group(1 + SCHEMES.index(scheme))
    reference = re.fullmatch(r"var\(--([\w-]+)\)", value)
    return _color(variables, reference.group(1), scheme) if reference else value


def _luminance(color: str) -> float:
    digits = color.removeprefix("#")
    if len(digits) == 3:
        digits = "".join(digit * 2 for digit in digits)
    channels = [int(digits[index : index + 2], 16) / 255 for index in (0, 2, 4)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    """返回两个十六进制颜色的 WCAG 2 对比度。"""
    darker, lighter = sorted((_luminance(first), _luminance(second)))
    return (lighter + 0.05) / (darker + 0.05)


class ContrastTest(unittest.TestCase):
    def test_contrast_formula(self) -> None:
        self.assertAlmostEqual(contrast("#000", "#ffffff"), 21)
        self.assertAlmostEqual(contrast("#767676", "#fff"), 4.54, places=2)

    def test_text_and_controls_meet_aa_in_both_themes_and_schemes(self) -> None:
        default = _root_variables("style.css")
        themes = {"default": default, "film": {**default, **_root_variables("theme-film.css")}}
        for (theme, variables), scheme in itertools.product(themes.items(), SCHEMES):
            for pairs, minimum in ((TEXT_PAIRS + THEME_TEXT_PAIRS.get(theme, []), 4.5), (SHAPE_PAIRS, 3)):
                for front, back in pairs:
                    with self.subTest(theme=theme, scheme=scheme, front=front, back=back):
                        colors = [_color(variables, name, scheme) for name in (front, back)]
                        self.assertGreaterEqual(round(contrast(*colors), 2), minimum, colors)


if __name__ == "__main__":
    unittest.main()
