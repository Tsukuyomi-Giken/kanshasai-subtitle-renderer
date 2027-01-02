from __future__ import annotations

import html
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from babel.messages.pofile import read_po
from flask.testing import FlaskClient
from fontTools.ttLib import TTFont
from kanshasai_subtitle_renderer import embedded_web, i18n, settings
from kanshasai_subtitle_renderer.webapp import create_app

SOURCE = Path(i18n.__file__).resolve().parent
LOCALE_ROOT = SOURCE / "locale"
POT_PATH = LOCALE_ROOT / "messages.pot"


def _read_po(locale: str | None = None) -> dict[str, str]:
    if locale is None:
        path = POT_PATH
    else:
        path = LOCALE_ROOT / locale / "LC_MESSAGES" / "messages.po"
    with path.open("rb") as stream:
        catalog = read_po(stream, locale=locale, ignore_obsolete=True)
    messages: dict[str, str] = {}
    for message in catalog:
        if not message.id:
            continue
        if not isinstance(message.id, str) or not isinstance(message.string, str):
            raise AssertionError(f"Unexpected plural message in catalog: {message.id!r}")
        messages[message.id] = message.string
    return messages


def _marked_texts(script: Path) -> set[str]:
    """脚本里写成 t("原文") 的文字。"""
    source = re.sub(r"^\s*//.*$", "", script.read_text(encoding="utf-8"), flags=re.M)
    return {json.loads(f'"{text}"') for text in re.findall(r'(?<![\w.$])t\(\s*"([^"]+)"', source)}


def _client(language: str | None = None) -> FlaskClient:
    service = mock.Mock()
    service.get_config.return_value = {"config": {**settings.DEFAULT_CONFIG, "language": language}}
    service.event_schedule.return_value = []
    return create_app(service).test_client()


class I18nTest(unittest.TestCase):
    def test_every_message_has_all_translations_and_slots(self) -> None:
        sources = _read_po()
        self.assertTrue(sources)
        for locale in i18n.CATALOG_LANGUAGES.values():
            with self.subTest(locale=locale):
                catalog = _read_po(locale)
                self.assertEqual(set(catalog), set(sources))
                for source, translated in catalog.items():
                    self.assertTrue(translated, source)
                    self.assertEqual(
                        sorted(re.findall(r"{\d+}", translated)), sorted(re.findall(r"{\d+}", source)), source
                    )
                    values = [str(index) for index in range(10)]
                    translated.format(*values)

    def test_every_text_marked_in_the_scripts_is_in_the_catalog(self) -> None:
        # Babel 会漏掉写在模板字符串里的 ${t("…")}，不报错，页面上就一直是中文。
        sources = _read_po()
        for path in sorted((SOURCE / "static").rglob("*.js")):
            for text in _marked_texts(path):
                with self.subTest(script=path.name, text=text):
                    self.assertIn(text, sources)

    def test_the_subtitle_element_carries_the_translations_of_its_own_text(self) -> None:
        # 元素也放在其他程序的页面里，那里没有这里的翻译目录。少一条，那个页面上就一直是中文。
        module = (SOURCE / "static" / "panel" / "messages.js").read_text(encoding="utf-8")
        messages = json.loads(module[module.index("{") : module.rindex("}") + 1])
        texts = _marked_texts(SOURCE / "static" / "panel" / "panel.js")
        self.assertTrue(texts)
        self.assertEqual(set(messages), set(i18n.CATALOG_LANGUAGES))
        for language, locale in i18n.CATALOG_LANGUAGES.items():
            with self.subTest(language=language):
                catalog = _read_po(locale)
                self.assertEqual(messages[language], {text: catalog[text] for text in texts})

    def test_embedded_gettext_catalogs_match_po_files(self) -> None:
        self.assertEqual(i18n.messages_for("zh-CN"), {})
        for language, locale in i18n.CATALOG_LANGUAGES.items():
            with self.subTest(language=language):
                self.assertEqual(i18n.messages_for(language), _read_po(locale))

    def test_message_catalog_wraps_gettext_runtime(self) -> None:
        self.assertEqual(i18n.catalog_for("zh-CN").messages(), {})
        self.assertEqual(i18n.catalog_for("zh-CN").gettext("关于此软件"), "关于此软件")
        self.assertEqual(i18n.catalog_for("unknown").messages(), {})
        self.assertEqual(i18n.catalog_for("unknown").gettext("关于此软件"), "关于此软件")
        for language, locale in i18n.CATALOG_LANGUAGES.items():
            with self.subTest(language=language):
                catalog = i18n.catalog_for(language)
                self.assertIsInstance(catalog, i18n.MessageCatalog)
                expected = _read_po(locale)
                self.assertEqual(catalog.messages(), expected)
                self.assertEqual(catalog.gettext("关于此软件"), expected["关于此软件"])
                self.assertEqual(catalog.gettext("不存在的原文"), "不存在的原文")
                loaded = i18n.MessageCatalog.from_mo(embedded_web.MESSAGE_CATALOGS[locale])
                self.assertEqual(loaded.messages(), expected)
                self.assertEqual(loaded.gettext("关于此软件"), expected["关于此软件"])
                self.assertIsNot(catalog.messages(), catalog.messages())

    def test_empty_values_stay_empty(self) -> None:
        source = "{0}：{1}"
        with create_app(mock.Mock()).test_request_context():
            self.assertEqual(i18n.localize("", "en"), "")
            self.assertEqual(i18n.localize(i18n.Message(source, "未找到", ""), "en"), "Not found: ")

    def test_gettext_private_catalog_is_only_read_inside_i18n(self) -> None:
        offenders = []
        for path in sorted(SOURCE.rglob("*.py")):
            if path.name == "i18n.py":
                continue
            text = path.read_text(encoding="utf-8")
            if any(token in text for token in ("._catalog", '"_catalog"', "'_catalog'")):
                offenders.append(path.relative_to(SOURCE).as_posix())
        self.assertEqual(offenders, [])

    def test_no_fuzzy_messages(self) -> None:
        for locale in i18n.CATALOG_LANGUAGES.values():
            with self.subTest(locale=locale):
                path = LOCALE_ROOT / locale / "LC_MESSAGES" / "messages.po"
                with path.open("rb") as stream:
                    catalog = read_po(stream, locale=locale, ignore_obsolete=True)
                self.assertEqual([message.id for message in catalog if message.id and message.fuzzy], [])

    def test_page_language(self) -> None:
        cases = (
            (None, None, "zh-CN"),
            (None, "zh-HK,zh;q=0.9,en;q=0.8", "zh-TW"),
            (None, "zh-Hans-SG,en;q=0.8", "zh-CN"),
            (None, "fr,ja-JP;q=0.9,en;q=0.8", "ja"),
            (None, "fr", "en"),
            (None, "ko-KR,en;q=0.8", "ko"),
            (None, "vi-VN,en;q=0.8", "vi"),
            ("ja", "en-US", "ja"),
            ("unknown", "en-US", "en"),
            (None, "fr,zh-TW;q=0", "en"),
            (None, "fr,ja;q=0,en;q=0", "en"),
        )
        for chosen, browser, expected in cases:
            with self.subTest(chosen=chosen, browser=browser):
                client = _client(language=chosen)
                headers = {"Accept-Language": browser} if browser else {}
                messages = i18n.messages_for(expected)
                for path, title in (("/", "感谢祭字幕渲染器！"), ("/about", "关于此软件")):
                    with self.subTest(path=path):
                        page = client.get(path, headers=headers).get_data(as_text=True)
                        self.assertIn(f'<html lang="{expected}">', page)
                        # 首页标题末尾的感叹号由样式画出，文字里没有。
                        self.assertIn(f"<h1>{messages.get(title, title).rstrip('！')}</h1>", page)
                        for label in ("跟随系统", "浅色", "深色"):
                            self.assertIn(f">{messages.get(label, label)}<", page)

    def test_page_embeds_gettext_messages_without_inline_script(self) -> None:
        client = _client()
        page = client.get("/", headers={"Accept-Language": "en"}).get_data(as_text=True)
        self.assertNotIn('<script id="messages"', page)
        match = re.search(r'<body[^>]*data-messages="([^"]*)"', page)
        self.assertIsNotNone(match)
        assert match is not None
        messages = json.loads(html.unescape(match.group(1)))
        self.assertEqual(messages["语言"], "Language")
        self.assertEqual(messages["未找到"], "Not found")

    def test_joined_text_uses_the_separator_of_the_page_language(self) -> None:
        for language in ("en", "ko", "vi"):
            self.assertEqual(i18n.messages_for(language)["{0}：{1}"], "{0}: {1}")
        for language in ("zh-TW", "ja"):
            self.assertEqual(i18n.messages_for(language)["{0}：{1}"], "{0}：{1}")

    def test_durations_are_translated(self) -> None:
        english = i18n.messages_for("en")
        self.assertEqual(english["{0} 小时 {1} 分"], "{0} h {1} min")
        self.assertEqual(english["{0} 分 {1} 秒"], "{0} min {1} s")
        for language in i18n.CATALOG_LANGUAGES:
            for source in ("{0} 天 {1} 小时", "{0} 小时 {1} 分", "{0} 分 {1} 秒", "{0} 秒"):
                with self.subTest(language=language, source=source):
                    self.assertIn(source, i18n.messages_for(language))

    def test_title_font_covers_every_title(self) -> None:
        style = (SOURCE / "static" / "style.css").read_text(encoding="utf-8")
        ranges = re.findall(r"U\+([0-9A-F]+)(?:-([0-9A-F]+))?", style.split("unicode-range:", 1)[1].split(";", 1)[0])
        covered = {code for first, last in ranges for code in range(int(first, 16), int(last or first, 16) + 1)}
        # 缺一个字，浏览器就只把那个字换成普通字体，同一个标题里会斜体和直立混排。
        in_font = set(TTFont(SOURCE / "static" / "fonts" / "KaguyaPopSans-title.woff2").getBestCmap() or ())
        self.assertEqual([chr(code) for code in sorted(covered - in_font)], [])
        # 标题字体没有韩文，韩语的标题整行用普通字体。
        self.assertIn(":lang(ko) h1 { font-family: var(--sans); }", style)
        titles = {"感谢祭字幕渲染器", "MENU", "关于此软件"}
        for language in i18n.CATALOG_LANGUAGES:
            if language == "ko":
                continue
            messages = i18n.messages_for(language)
            titles.update(messages[title].rstrip("！") for title in ("感谢祭字幕渲染器！", "关于此软件"))
        for text in titles:
            self.assertEqual([char for char in text if ord(char) not in covered], [], text)
        # 标题里没有的字不放进字体。
        self.assertEqual({chr(code) for code in covered if code > 0x7E} - set("".join(titles)), set())


if __name__ == "__main__":
    unittest.main()
