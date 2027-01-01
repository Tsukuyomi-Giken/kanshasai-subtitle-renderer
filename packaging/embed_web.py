"""Regenerate kanshasai_subtitle_renderer/embedded_web.py from the console sources and compiled catalogs."""

from __future__ import annotations

import argparse
import base64
from collections.abc import Mapping
from pathlib import Path
from typing import Optional

PACKAGING_ROOT = Path(__file__).resolve().parent
PACKAGE_ROOT = PACKAGING_ROOT.parent
SOURCE_ROOT = PACKAGE_ROOT / "kanshasai_subtitle_renderer"
OUTPUT_PATH = SOURCE_ROOT / "embedded_web.py"
TEMPLATE_NAMES = ("base.html", "index.html", "about.html", "subtitles.html")
CATALOG_LOCALES = ("zh_TW", "ja", "en", "ko", "vi")
FAVICON_NAME = "favicon.ico"
STATIC_MIMETYPES = {
    ".css": "text/css",
    ".gif": "image/gif",
    ".html": "text/html",
    ".ico": "image/x-icon",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".js": "application/javascript",
    ".json": "application/json",
    ".map": "application/json",
    ".mjs": "application/javascript",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".txt": "text/plain",
    ".webmanifest": "application/manifest+json",
    ".webp": "image/webp",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}
DEFAULT_STATIC_MIMETYPE = "application/octet-stream"
TEXT_MIMETYPES = frozenset(
    {
        "application/javascript",
        "application/json",
        "application/manifest+json",
        "image/svg+xml",
        "text/css",
        "text/html",
        "text/plain",
    }
)


def static_names(package_root: Optional[Path] = None) -> list[str]:
    """Return every static asset path relative to ``static/`` except the favicon, in sorted order."""
    root = PACKAGE_ROOT if package_root is None else package_root
    static_root = root / "kanshasai_subtitle_renderer" / "static"
    names = [
        path.relative_to(static_root).as_posix()
        for path in static_root.rglob("*")
        if path.is_file() and path.relative_to(static_root).as_posix() != FAVICON_NAME
    ]
    return sorted(names)


def static_mimetype(name: str) -> str:
    """Return the MIME type recorded for a static asset."""
    return STATIC_MIMETYPES.get(Path(name).suffix.lower(), DEFAULT_STATIC_MIMETYPE)


def _read_static(path: Path, mimetype: str) -> str | bytes:
    return path.read_text(encoding="utf-8") if mimetype in TEXT_MIMETYPES else path.read_bytes()


def _literal_map(name: str, entries: Mapping[str, str | bytes]) -> list[str]:
    lines = [f"{name} = {{"]
    for filename, content in entries.items():
        lines.append(f"    {filename!r}: {content!r},")
    lines.append("}")
    return lines


def render_module(package_root: Optional[Path] = None) -> str:
    root = PACKAGE_ROOT if package_root is None else package_root
    source_root = root / "kanshasai_subtitle_renderer"
    templates = {name: (source_root / "templates" / name).read_text(encoding="utf-8") for name in TEMPLATE_NAMES}
    names = static_names(root)
    mimetypes = {name: static_mimetype(name) for name in names}
    static_files = {name: _read_static(source_root / "static" / name, mimetypes[name]) for name in names}
    catalogs = {
        locale: (source_root / "locale" / locale / "LC_MESSAGES" / "messages.mo").read_bytes()
        for locale in CATALOG_LOCALES
    }
    favicon_base64 = base64.b64encode((source_root / "static" / FAVICON_NAME).read_bytes()).decode("ascii")
    lines = [
        '"""Embedded Flask templates and static files for the Kanshasai Subtitle Renderer console.',
        "",
        "Generated from kanshasai_subtitle_renderer/templates/, kanshasai_subtitle_renderer/static/ and compiled",
        "kanshasai_subtitle_renderer/locale/ catalogs by packaging/embed_web.py. Do not edit by hand;",
        "change the source files and run: python packaging/embed_web.py",
        '"""',
        "",
        "import base64",
        "",
        "# fmt: off",
        "# ruff: noqa",
        "",
    ]
    lines.extend(_literal_map("TEMPLATES", templates))
    lines.append("")
    lines.extend(_literal_map("STATIC_FILES", static_files))
    lines.append("")
    lines.extend(_literal_map("STATIC_MIMETYPES", mimetypes))
    lines.append("")
    lines.extend(_literal_map("MESSAGE_CATALOGS", catalogs))
    lines.append("")
    lines.append(f"FAVICON_ICO = base64.b64decode({favicon_base64!r})")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate kanshasai_subtitle_renderer/embedded_web.py from page sources."
    )
    parser.add_argument("--check", action="store_true", help="Check that embedded_web.py is up to date.")
    args = parser.parse_args()
    rendered = render_module()
    if args.check:
        current = OUTPUT_PATH.read_text(encoding="utf-8") if OUTPUT_PATH.is_file() else None
        if current != rendered:
            print("kanshasai_subtitle_renderer/embedded_web.py is out of date; run: python packaging/embed_web.py")
            return 1
        return 0
    OUTPUT_PATH.write_bytes(rendered.encode("utf-8"))
    print(f"Wrote {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
