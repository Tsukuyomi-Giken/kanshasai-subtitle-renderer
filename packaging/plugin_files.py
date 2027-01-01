"""发布包里让其他程序把本工具当作插件加载的文件：plugin.json 和“字幕”一栏的页面组件。"""

from __future__ import annotations

import json
import shutil
from gettext import GNUTranslations
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SOURCE_ROOT = PACKAGE_ROOT / "kanshasai_subtitle_renderer"
APP_NAME = "kanshasai-subtitle-renderer"
PLUGIN_MANIFEST_NAME = "plugin.json"
PANEL_DIR_NAME = "panel"
# 组件只有这一份源文件。控制台从内嵌的副本提供它；加载本工具的程序直接读磁盘上的文件，所以发布包里另放一份。
PANEL_SOURCE = SOURCE_ROOT / "static" / PANEL_DIR_NAME
PANEL_TITLE = "字幕"
PANEL_TITLE_LOCALES = {"zh-TW": "zh_TW", "ja": "ja", "en": "en", "ko": "ko", "vi": "vi"}


def _panel_title() -> dict[str, str]:
    """折叠项的标题，译文取自翻译目录。"""
    titles = {"zh-CN": PANEL_TITLE}
    for language, locale in PANEL_TITLE_LOCALES.items():
        with open(SOURCE_ROOT / "locale" / locale / "LC_MESSAGES" / "messages.mo", "rb") as stream:
            titles[language] = GNUTranslations(stream).gettext(PANEL_TITLE)
    return titles


def plugin_manifest(version: str) -> bytes:
    """plugin.json 的内容。它只在打包时生成，版本取自正在打包的程序，所以两者总是相同。"""
    manifest = {
        "api": 1,
        "id": APP_NAME,
        "name": "Kanshasai Subtitle Renderer",
        "version": version,
        "process": {
            "command": [
                f"{APP_NAME}.exe",
                "--parent-pid",
                "{host_pid}",
                "--status-file",
                "{status_file}",
                "--no-browser",
            ]
        },
        "panel": {
            "title": _panel_title(),
            "element": f"{APP_NAME}-panel",
            "module": f"{PANEL_DIR_NAME}/panel.js",
            "style": f"{PANEL_DIR_NAME}/panel.css",
        },
    }
    return (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def plugin_files(version: str) -> dict[str, bytes]:
    """发布包里的路径和内容。"""
    files = {PLUGIN_MANIFEST_NAME: plugin_manifest(version)}
    for path in sorted(PANEL_SOURCE.iterdir()):
        files[f"{PANEL_DIR_NAME}/{path.name}"] = path.read_bytes()
    return files


def stage_plugin_files(run_dir: Path, version: str) -> None:
    """把 plugin.json 和组件放到 exe 旁边。"""
    shutil.rmtree(run_dir / PANEL_DIR_NAME, ignore_errors=True)
    (run_dir / PANEL_DIR_NAME).mkdir()
    for name, content in plugin_files(version).items():
        (run_dir / name).write_bytes(content)


def wrong_plugin_files(run_dir: Path, version: str) -> list[str]:
    """返回缺少的、内容不对的和多出来的文件。"""
    expected = plugin_files(version)
    wrong = {name for name, content in expected.items() if not _has_content(run_dir / name, content)}
    panel = run_dir / PANEL_DIR_NAME
    if panel.is_dir():
        wrong.update(
            name for name in (path.relative_to(run_dir).as_posix() for path in panel.rglob("*")) if name not in expected
        )
    return sorted(wrong)


def _has_content(path: Path, content: bytes) -> bool:
    return path.is_file() and path.read_bytes() == content
