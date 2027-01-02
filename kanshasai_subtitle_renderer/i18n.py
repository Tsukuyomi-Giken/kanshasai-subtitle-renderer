"""Page languages. Simplified Chinese is the source text; gettext catalogs hold the translations."""

from __future__ import annotations

import io
from gettext import GNUTranslations, NullTranslations
from typing import Any, Optional

from flask import request

from . import embedded_web

LANGUAGES = {
    "zh-CN": "简体中文",
    "zh-TW": "繁體中文",
    "ja": "日本語",
    "en": "English",
    "ko": "한국어",
    "vi": "Tiếng Việt",
}
CATALOG_LANGUAGES = {"zh-TW": "zh_TW", "ja": "ja", "en": "en", "ko": "ko", "vi": "vi"}
# “字幕”一栏的元素用这个请求头写明它所在页面的语言。
LANGUAGE_HEADER = "X-Page-Language"


def N_(message: str) -> str:
    """Mark a source message for extraction without translating it yet."""
    return message


class Message(str):
    """A source message whose slots are already filled. It still knows both parts, so ``localize`` can translate it."""

    source: str
    values: tuple[str, ...]

    def __new__(cls, source: str, *values: str) -> Message:
        message = super().__new__(cls, source.format(*values))
        message.source = source
        message.values = values
        return message


def _extract_messages(translations: NullTranslations) -> dict[str, str]:
    catalog: dict[Any, Any] = getattr(translations, "_catalog", {})
    return {
        source: translated
        for source, translated in catalog.items()
        if isinstance(source, str) and source and isinstance(translated, str) and translated
    }


class MessageCatalog:
    """Translations for one page language, wrapping the standard library gettext runtime."""

    def __init__(self, translations: Optional[NullTranslations] = None) -> None:
        self._translations = translations if translations is not None else NullTranslations()
        self._messages = _extract_messages(self._translations)

    @classmethod
    def from_mo(cls, data: bytes) -> MessageCatalog:
        """Load a compiled gettext catalog from its ``.mo`` bytes."""
        return cls(GNUTranslations(io.BytesIO(data)))

    def gettext(self, message: str) -> str:
        """Translate one message; unknown messages are returned unchanged."""
        # gettext 把空文字翻译成翻译文件的文件头。
        return self._translations.gettext(message) if message else ""

    def messages(self) -> dict[str, str]:
        """Return the source to translation pairs that the page JavaScript needs."""
        return dict(self._messages)


def _load_catalogs() -> dict[str, MessageCatalog]:
    return {
        language: MessageCatalog.from_mo(embedded_web.MESSAGE_CATALOGS[locale])
        for language, locale in CATALOG_LANGUAGES.items()
    }


_CATALOGS = _load_catalogs()
_EMPTY_CATALOG = MessageCatalog()


def catalog_for(language: str) -> MessageCatalog:
    """Return the catalog for a page language; Simplified Chinese and unknown languages stay untranslated."""
    return _CATALOGS.get(language, _EMPTY_CATALOG)


def messages_for(language: str) -> dict[str, str]:
    """Return the gettext translations that the page's JavaScript needs."""
    return catalog_for(language).messages()


def browser_language() -> str:
    """Return the browser's first supported language."""
    accepted = request.accept_languages
    for tag in accepted.values():
        if accepted.quality(tag) <= 0:
            continue
        language, _, region = tag.lower().partition("-")
        if language == "zh":
            return "zh-TW" if region.startswith(("hant", "tw", "hk", "mo")) else "zh-CN"
        if language in LANGUAGES:
            return language
    return "en" if accepted else "zh-CN"


def page_language(saved_language: Optional[str]) -> str:
    """Return the saved language, or the browser's language when none is saved."""
    return saved_language if saved_language in LANGUAGES else browser_language()


def request_language() -> Optional[str]:
    """返回请求写明的页面语言，没有写或不认识时为 None。

    元素放在其他程序的页面里时，那个页面的语言和这里保存的语言无关；
    浏览器自己发的 Accept-Language 是浏览器的偏好，也不一定是页面的语言。
    """
    language = request.headers.get(LANGUAGE_HEADER)
    return language if language in LANGUAGES else None


def localize(message: str, saved_language: Optional[str]) -> str:
    """Translate an error or warning for the page that sent the current request."""
    gettext = catalog_for(request_language() or page_language(saved_language)).gettext
    if isinstance(message, Message):
        return gettext(message.source).format(*map(gettext, message.values))
    return gettext(message)


def page_context(saved_language: Optional[str]) -> dict[str, Any]:
    """Return template variables; ``t("原文 {0}", value)`` translates and fills slots."""
    language = page_language(saved_language)
    catalog = catalog_for(language)
    return {
        "language": language,
        "languages": LANGUAGES,
        "messages": catalog.messages(),
        "t": lambda text, *values: catalog.gettext(text).format(*values),
    }
