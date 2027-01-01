"""Persistent UI settings for the local console."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import uuid
from pathlib import Path
from typing import Any, Optional

from .errors import error_summary
from .i18n import LANGUAGES, N_, Message
from .paths import PROJECT_ROOT

CONFIG_FILENAME = "kanshasai-subtitle-renderer.config.json"
# 键是配置里保存的值，名称是页面上的原文，由模板翻译。
COLOR_SCHEMES = {"system": N_("跟随系统"), "light": N_("浅色"), "dark": N_("深色")}
THEMES = {"default": N_("默认"), "film": "CPK!"}
MAX_NAME_LENGTH = 200
DEFAULT_CONFIG: dict[str, Any] = {
    "cache_path": None,
    "language": None,
    "color_scheme": "system",
    "theme": "default",
    "subtitle_pack": None,
    "subtitle_language": None,
}
KNOWN_FIELDS = tuple(DEFAULT_CONFIG)
PREFERENCE_CHOICES = {
    "language": tuple(LANGUAGES),
    "color_scheme": tuple(COLOR_SCHEMES),
    "theme": tuple(THEMES),
}


class SettingsError(RuntimeError):
    pass


def default_config_path() -> Path:
    return PROJECT_ROOT / CONFIG_FILENAME


def _clean_cache_path(value: Any) -> Optional[str]:
    if value is None or not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _clean_name(value: Any) -> Optional[str]:
    """保留原样的短名称。去掉文件名首尾的空格会找不到文件；空名称表示不显示字幕，和没有选过不同。"""
    return value if isinstance(value, str) and len(value) <= MAX_NAME_LENGTH else None


def _choice_field(source: dict[str, Any], key: str, choices: dict[str, str]) -> Any:
    value = source.get(key)
    # 先确认是文字：手工改过的文件里可能是列表，直接用来查字典会报错，控制台就打不开了。
    return value if isinstance(value, str) and value in choices else DEFAULT_CONFIG[key]


def sanitize_config(raw: Any) -> dict[str, Any]:
    """Return a complete config dict with invalid/missing fields reset to defaults."""
    source = raw if isinstance(raw, dict) else {}
    return {
        "cache_path": _clean_cache_path(source.get("cache_path")),
        "language": _choice_field(source, "language", LANGUAGES),
        "color_scheme": _choice_field(source, "color_scheme", COLOR_SCHEMES),
        "theme": _choice_field(source, "theme", THEMES),
        "subtitle_pack": _clean_name(source.get("subtitle_pack")),
        "subtitle_language": _clean_name(source.get("subtitle_language")),
    }


class SettingsStore:
    """JSON settings file with atomic writes and per-field fallback validation."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path).expanduser().resolve() if path is not None else default_config_path().resolve()
        self._lock = threading.Lock()
        self.save_error: Optional[str] = None
        self._data, self.load_error = self._load()

    def _load(self) -> tuple[dict[str, Any], Optional[str]]:
        """返回配置和读取失败的原因；读取失败时配置是默认值。"""
        defaults = dict(DEFAULT_CONFIG)
        if not self.path.is_file():
            return defaults, None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            reason = N_("文件格式无效") if isinstance(exc, ValueError) else error_summary(exc)
            return defaults, Message(N_("配置读取失败，已回退默认值：{0}。"), reason)
        if not isinstance(raw, dict):
            return defaults, N_("配置文件不是 JSON 对象，已回退默认值。")
        return sanitize_config(raw), None

    def retry_load(self) -> bool:
        """上次读取失败时再读一次；读到配置，或文件已经删除时返回 True。"""
        with self._lock:
            if self.load_error is None:
                return False
            # 读完才一起替换：中途清掉 load_error，另一个请求会以为文件正常而覆盖它。
            self._data, self.load_error = self._load()
            return self.load_error is None

    def get(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._data)

    @property
    def revision(self) -> str:
        """由内容算出，不用计数器：重启后计数会从头开始，可能和页面记住的旧版本号相同。"""
        with self._lock:
            content = json.dumps([self._data, self.load_error], sort_keys=True)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]

    def update(self, changes: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(changes, dict):
            raise SettingsError("配置必须是 JSON 对象。")
        # 读文件时不认识的值退回默认；保存时必须拒绝，否则会悄悄清掉已经存好的选择。
        for key, choices in PREFERENCE_CHOICES.items():
            if changes.get(key) is not None and changes[key] not in choices:
                raise SettingsError(Message(N_("设置 {0} 的值无效，这次修改没有保存。\n请刷新页面后重新选择。"), key))
        with self._lock:
            merged = dict(self._data)
            for key in KNOWN_FIELDS:
                if key in changes:
                    merged[key] = changes[key]
            payload = sanitize_config(merged)
            if self.load_error:
                self._backup_unreadable_file()
            self._write(payload)
            self._data = payload
            self.save_error = None
            self.load_error = None
            return dict(payload)

    def _backup_unreadable_file(self) -> None:
        if not self.path.is_file():
            return
        backup = self.path.with_name(f".{self.path.name}.invalid-{uuid.uuid4().hex}.bak")
        try:
            shutil.copy2(self.path, backup)
        except OSError as exc:
            self.save_error = Message(N_("配置备份失败，未覆盖原文件：{0}。"), error_summary(exc))
            raise SettingsError(self.save_error) from exc

    def _write(self, payload: dict[str, Any]) -> None:
        tmp: Optional[Path] = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(f".{self.path.name}.{uuid.uuid4().hex}.tmp")
            text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
            with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except Exception as exc:
            if tmp is not None:
                try:
                    tmp.unlink()
                except OSError:
                    pass
            self.save_error = Message(N_("配置保存失败：{0}。"), error_summary(exc))
            raise SettingsError(self.save_error) from exc
