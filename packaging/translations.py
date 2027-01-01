#!/usr/bin/env python3
"""Extract, update, and compile gettext catalogs for Kanshasai Subtitle Renderer."""

from __future__ import annotations

import argparse
import io
import json
from datetime import datetime, timezone
from pathlib import Path

from babel import Locale
from babel.messages import extract
from babel.messages.catalog import Catalog
from babel.messages.extract import DEFAULT_KEYWORDS
from babel.messages.frontend import parse_mapping_cfg
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po, write_po

PACKAGING_ROOT = Path(__file__).resolve().parent
PACKAGE_ROOT = PACKAGING_ROOT.parent
SOURCE_ROOT = PACKAGE_ROOT / "kanshasai_subtitle_renderer"
LOCALE_ROOT = SOURCE_ROOT / "locale"
POT_PATH = LOCALE_ROOT / "messages.pot"
CONFIG_PATH = PACKAGE_ROOT / "babel.cfg"
CATALOG_LOCALES = ("zh_TW", "ja", "en", "ko", "vi")
PANEL_SCRIPT = "kanshasai_subtitle_renderer/static/panel/panel.js"
PANEL_MESSAGES_PATH = SOURCE_ROOT / "static" / "panel" / "messages.js"
# 固定输出时间，保证 CI 可以逐字节检查生成结果。
FIXED_DATE = datetime(1970, 1, 1, tzinfo=timezone.utc)
HEADER_COMMENT = (
    "# Kanshasai Subtitle Renderer translation catalog.\n"
    "# This file is distributed under the same license as the kanshasai-subtitle-renderer project.\n"
    "#\n"
)
KEYWORDS = {**DEFAULT_KEYWORDS, "t": None}


class TranslationError(RuntimeError):
    """Raised when a translation catalog cannot be generated safely."""


def _serialize(catalog: Catalog, *, ignore_obsolete: bool = False) -> bytes:
    buffer = io.BytesIO()
    write_po(buffer, catalog, sort_output=True, ignore_obsolete=ignore_obsolete)
    return buffer.getvalue().rstrip(b"\n") + b"\n"


def _read_catalog(data: bytes, locale: str | None = None, *, ignore_obsolete: bool = False) -> Catalog:
    return read_po(
        io.BytesIO(data),
        locale=Locale.parse(locale) if locale else None,
        ignore_obsolete=ignore_obsolete,
    )


def _build_template() -> Catalog:
    if not CONFIG_PATH.is_file():
        raise TranslationError(f"Missing Babel extraction config: {CONFIG_PATH}")
    with CONFIG_PATH.open(encoding="utf-8") as stream:
        method_map, options_map = parse_mapping_cfg(stream, str(CONFIG_PATH))
    catalog = Catalog(
        project="kanshasai-subtitle-renderer",
        copyright_holder="Tsukuyomi Giken",
        msgid_bugs_address="https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/issues",
        creation_date=FIXED_DATE,
        revision_date=FIXED_DATE,
        charset="utf-8",
        fuzzy=False,
        header_comment=HEADER_COMMENT,
    )
    for filename, lineno, message, _comments, context in extract.extract_from_dir(
        SOURCE_ROOT,
        method_map,
        options_map,
        keywords=KEYWORDS,
    ):
        if isinstance(message, tuple):
            raise TranslationError(f"Plural messages are not supported: {filename}:{lineno}")
        if not message:
            continue
        relative = filename.replace("\\", "/")
        reference = relative if relative.startswith(f"{SOURCE_ROOT.name}/") else f"{SOURCE_ROOT.name}/{relative}"
        catalog.add(message, None, [(reference, lineno)], context=context)
    return catalog


def _target_catalog(template: Catalog, locale: str, existing: bytes | None) -> Catalog:
    if existing is None:
        catalog = _read_catalog(_serialize(template), locale)
        catalog.revision_date = FIXED_DATE
        catalog.fuzzy = False
        return catalog
    catalog = _read_catalog(existing, locale, ignore_obsolete=True)
    # 文件头的注释也按模板重写，各语言的 .po 和 HEADER_COMMENT 保持一致。
    catalog.update(template, update_header_comment=True, keep_user_comments=True)
    return catalog


def _compile(catalog: Catalog) -> bytes:
    buffer = io.BytesIO()
    write_mo(buffer, catalog)
    return buffer.getvalue()


def _panel_messages(catalogs: dict[str, Catalog]) -> bytes:
    """“字幕”一栏的元素自带的译文。

    元素也放在其他程序的页面里，那里没有本工具的翻译，所以把 panel.js 用到的文字单独写成一个模块。
    """
    messages = {
        locale.replace("_", "-"): {
            message.id: message.string
            for message in catalog
            if message.id and message.string and not message.fuzzy
            if any(path == PANEL_SCRIPT for path, _line in message.locations)
        }
        for locale, catalog in catalogs.items()
    }
    content = json.dumps(messages, ensure_ascii=False, indent=2, sort_keys=True)
    return f"// 由 packaging/translations.py 生成，不要手动修改。\nexport default {content};\n".encode()


def _build_outputs() -> dict[Path, bytes]:
    template = _build_template()
    pot_bytes = _serialize(template)
    outputs = {POT_PATH: pot_bytes}
    update_template = _read_catalog(pot_bytes)
    catalogs = {}
    for locale in CATALOG_LOCALES:
        po_path = LOCALE_ROOT / locale / "LC_MESSAGES" / "messages.po"
        mo_path = po_path.with_suffix(".mo")
        existing = po_path.read_bytes() if po_path.is_file() else None
        catalog = _target_catalog(update_template, locale, existing)
        po_bytes = _serialize(catalog, ignore_obsolete=True)
        outputs[po_path] = po_bytes
        catalogs[locale] = _read_catalog(po_bytes, locale)
        outputs[mo_path] = _compile(catalogs[locale])
    outputs[PANEL_MESSAGES_PATH] = _panel_messages(catalogs)
    return outputs


def _write(path: Path, content: bytes) -> bool:
    if path.is_file() and path.read_bytes() == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return True


def _relative(path: Path) -> str:
    return path.relative_to(PACKAGE_ROOT).as_posix()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if generated catalogs are out of date.")
    args = parser.parse_args(argv)
    outputs = _build_outputs()
    if args.check:
        stale = []
        for path, expected in outputs.items():
            if not path.is_file() or path.read_bytes() != expected:
                stale.append(_relative(path))
        if stale:
            print("Translation catalogs are out of date: " + ", ".join(stale))
            print("Run: uv run python packaging/translations.py")
            return 1
        print("Translation catalogs are up to date.")
        return 0
    changed = [_relative(path) for path, content in outputs.items() if _write(path, content)]
    if changed:
        print("Wrote " + ", ".join(changed))
    else:
        print("Translation catalogs are already up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
