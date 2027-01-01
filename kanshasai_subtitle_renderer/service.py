"""控制台的服务层：缓存位置、设置、状态和官方场次。"""

from __future__ import annotations

import os
import struct
import threading
from dataclasses import replace
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any, Optional

from . import live_cache
from .folder_picker import pick_folder
from .i18n import N_
from .live_cache import InstalledShow, ToolError
from .paths import PROJECT_ROOT
from .processes import vrchat_running
from .settings import KNOWN_FIELDS, SettingsError, SettingsStore
from .specs import DEFAULT_PORT, LIVE_EVENT_DURATION_SECONDS


def loopback_base_url(port: int = DEFAULT_PORT) -> str:
    return f"http://127.0.0.1:{int(port)}/"


class ConsoleService:
    """为控制台页面提供状态和设置。只读取 VRChat 的缓存，不改动它。"""

    def __init__(
        self,
        port: int = DEFAULT_PORT,
        local_tz: Optional[tzinfo] = None,
        config_path: Optional[Path] = None,
        run_dir: Optional[Path] = None,
    ) -> None:
        self.url = loopback_base_url(port)
        self.local_tz = local_tz
        self.run_dir = Path(run_dir or PROJECT_ROOT).resolve()
        # 可重入：切换缓存位置时，检查、保存配置和读取新位置要连在一起完成。
        self._cache_lock = threading.RLock()
        self._manual_cache_data: Optional[Path] = None
        self._manual_cache_root: Optional[Path] = None
        self._installed_show: Optional[tuple[Optional[str], tuple[str, int, int], InstalledShow]] = None
        self.settings = SettingsStore(config_path)
        self._cache_location_error: Optional[str] = None
        self._restore_saved_cache_location()

    @property
    def settings_error(self) -> Optional[str]:
        if self.settings.save_error:
            return self.settings.save_error
        if self.settings.load_error:
            return N_(
                "配置读取失败，这个缓存位置只在本次运行有效。\n"
                "请检查或删除运行目录下的 kanshasai-subtitle-renderer.config.json，然后刷新页面。"
            )
        return None

    def cache_location(self) -> dict:
        with self._cache_lock:
            manual = self._manual_cache_data or self._manual_cache_root
        return {
            "mode": "manual" if manual is not None else "auto",
            "path": str(manual) if manual is not None else None,
        }

    def _restore_saved_cache_location(self) -> None:
        saved = self.settings.get().get("cache_path")
        if not isinstance(saved, str) or not saved.strip():
            return
        try:
            cache_data, cache_root = self._resolve_cache_location(saved)
        except ToolError:
            self._cache_location_error = N_(
                "上次保存的缓存位置不可用，已改用自动检测。\n请在“VRChat 缓存位置”里清空或重新填写有效路径。"
            )
            return
        with self._cache_lock:
            self._manual_cache_data = cache_data
            self._manual_cache_root = cache_root

    def _persist_cache_path(self, value: Optional[str]) -> None:
        if self.settings.load_error:
            # 读取失败时保存会把整份默认配置写回去，只在内存里切换。
            return
        try:
            self.settings.update({"cache_path": value})
        except SettingsError:
            # 内存里的位置照常使用，没存成的原因由 settings_error 返回。
            pass

    def _resolve_cache_location(self, path_text: str) -> tuple[Optional[Path], Optional[Path]]:
        value = str(path_text).strip().strip('"').strip("'")
        if not value:
            return None, None
        candidate = Path(os.path.expandvars(os.path.expanduser(value)))
        if not candidate.is_absolute():
            raise ToolError(N_("请填写完整的缓存路径。"))
        try:
            resolved = candidate.resolve()
        except OSError as exc:
            raise ToolError(N_("无法使用这个缓存路径。\n请检查路径是否正确。")) from exc

        cache_data = None
        cache_root = None
        if resolved.is_file():
            if resolved.name.lower() == "config.json":
                cache_root = live_cache.read_config_cache_root(resolved)
                if cache_root is None:
                    raise ToolError(N_("config.json 里没有指定缓存目录。\n请改选 Cache-WindowsPlayer 文件夹。"))
                cache_root = cache_root.resolve()
                if cache_root.name.lower() != "cache-windowsplayer":
                    raise ToolError(N_("所选位置不是 Cache-WindowsPlayer 目录。\n请选择正确的缓存文件夹。"))
                if not cache_root.is_dir():
                    raise ToolError(N_("找不到这个缓存目录。\n请确认路径后重试。"))
            elif self._is_live_cache_data(resolved):
                cache_data = self._require_target_cache(resolved)
            else:
                raise ToolError(N_("请选择 Cache-WindowsPlayer 目录或其中的 __data 文件。"))
        elif resolved.is_dir():
            if (resolved / "__data").is_file() and self._is_live_cache_data(resolved / "__data"):
                cache_data = self._require_target_cache(resolved / "__data")
            else:
                config_path = resolved / "config.json"
                if config_path.is_file():
                    cache_root = live_cache.read_config_cache_root(config_path)
                    if cache_root is None:
                        raise ToolError(N_("config.json 里没有指定缓存目录。\n请改选 Cache-WindowsPlayer 文件夹。"))
                    cache_root = cache_root.resolve()
                elif resolved.name.lower() == "cache-windowsplayer":
                    cache_root = resolved
                elif (resolved / "Cache-WindowsPlayer").is_dir():
                    cache_root = (resolved / "Cache-WindowsPlayer").resolve()
                else:
                    raise ToolError(
                        N_("这个文件夹里没有 Cache-WindowsPlayer 或 config.json。\n请选择 VRChat 缓存文件夹。")
                    )
                if cache_root.name.lower() != "cache-windowsplayer":
                    raise ToolError(N_("所选位置不是 Cache-WindowsPlayer 目录。\n请选择正确的缓存文件夹。"))
                if not cache_root.is_dir():
                    raise ToolError(N_("找不到这个缓存目录。\n请确认路径后重试。"))
        else:
            raise ToolError(N_("找不到这个缓存位置。\n请检查路径后重试。"))
        return cache_data, cache_root

    @staticmethod
    def _require_target_cache(path: Path) -> Path:
        if not live_cache.is_target_cache(path):
            raise ToolError(N_("指定的缓存文件不是感谢祭 Live 地图缓存。\n请确认 VRChat 缓存位置后重试。"))
        return path

    def set_cache_location(self, path_text: Optional[str]) -> dict[str, Any]:
        if path_text is not None and not isinstance(path_text, str):
            raise ToolError("缓存路径必须是字符串。")
        with self._cache_lock:
            cache_data, cache_root = self._resolve_cache_location(path_text or "")
            self._manual_cache_data = cache_data
            self._manual_cache_root = cache_root
            self._cache_location_error = None
            location = self.cache_location()
            self._persist_cache_path(location["path"])
            return location

    @staticmethod
    def _detected_cache_root() -> Optional[Path]:
        """返回自动检测到的 Cache-WindowsPlayer 文件夹，不存在时返回 None。"""
        root = live_cache.default_cache_root()
        return root if root.is_dir() else None

    def _cache_dialog_initial_dir(self, path_text: Optional[str]) -> Optional[str]:
        candidates: list[str] = []
        if isinstance(path_text, str) and path_text.strip():
            candidates.append(path_text.strip())
        with self._cache_lock:
            manual = self._manual_cache_data or self._manual_cache_root
        if manual is not None:
            candidates.append(str(manual))
        detected = self._detected_cache_root()
        if detected is not None:
            candidates.append(str(detected))
        for raw in candidates:
            value = str(raw).strip().strip('"').strip("'")
            if not value:
                continue
            try:
                candidate = Path(os.path.expandvars(os.path.expanduser(value)))
                if candidate.is_file():
                    candidate = candidate.parent
                if not candidate.exists():
                    continue
                parts = candidate.parts
                for index, part in enumerate(parts):
                    if part.lower() == "cache-windowsplayer":
                        cache_root = Path(*parts[: index + 1])
                        if cache_root.is_dir():
                            return str(cache_root)
                if candidate.is_dir():
                    return str(candidate)
            except OSError:
                continue
        return None

    def pick_cache_folder(self, path_text: Optional[str] = None) -> Optional[str]:
        initial = self._cache_dialog_initial_dir(path_text)
        try:
            return pick_folder(initial)
        except RuntimeError as exc:
            raise ToolError(*exc.args) from exc

    @staticmethod
    def _is_live_cache_data(path: Path) -> bool:
        parts = [part.lower() for part in path.parts]
        return path.name.lower() == "__data" and "cache-windowsplayer" in parts

    def get_config(self) -> dict:
        # 每次打开页面都会用到这里：用户修好或删除读不出来的配置文件后，刷新页面就行，不用重启控制台。
        if self.settings.load_error and self.settings.retry_load():
            self._restore_saved_cache_location()
        # 先取版本号，再取配置。中间有改动时版本号偏旧，页面下次检查就会重新取；反过来会漏掉这次改动。
        revision = self.settings.revision
        config = self.settings.get()
        return {
            "revision": revision,
            "path": str(self.settings.path),
            "config": config,
            "cache_path": config.get("cache_path"),
            "cache_location": self.cache_location(),
            "load_error": self.settings.load_error,
            "save_error": self.settings.save_error,
        }

    def language(self) -> Optional[str]:
        """返回保存的页面语言，没有选过时为 None。"""
        return self.settings.get()["language"]

    def require_readable_settings(self) -> None:
        """配置文件读不出来时，拒绝保存单项设置。"""
        if self.settings.load_error:
            # 内存里是默认值，保存会覆盖文件里的其他设置。
            # 单独设置缓存位置不受影响：读取失败时，set_cache_location() 只在内存里切换。
            raise ToolError(
                N_(
                    "配置读取失败，这次修改没有保存。\n请检查或删除运行目录下的 kanshasai-subtitle-renderer.config.json，然后刷新页面。"
                )
            )

    def update_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.require_readable_settings()
        changes = {key: payload[key] for key in KNOWN_FIELDS if key in payload}
        if "cache_path" in changes:
            new_cache_path = changes["cache_path"]
            if new_cache_path is not None and not isinstance(new_cache_path, str):
                raise ToolError("缓存路径必须是字符串。")
            with self._cache_lock:
                cache_data, cache_root = self._resolve_cache_location(new_cache_path or "")
                manual_path = cache_data or cache_root
                changes["cache_path"] = str(manual_path) if manual_path is not None else None
                self._save_settings(changes)
                self._manual_cache_data = cache_data
                self._manual_cache_root = cache_root
                self._cache_location_error = None
        elif changes:
            self._save_settings(changes)
        return self.get_config()

    def _save_settings(self, changes: dict[str, Any]) -> None:
        try:
            self.settings.update(changes)
        except SettingsError as exc:
            raise ToolError(*exc.args) from exc

    def _find_live_cache(self) -> Path:
        with self._cache_lock:
            cache_data = self._manual_cache_data
            cache_root = self._manual_cache_root
        return live_cache.find_live_cache(cache_data=cache_data, cache_root=cache_root)

    def installed_show(self) -> Optional[InstalledShow]:
        """返回缓存里的地图用哪种方式开演。没有缓存或读不出来时返回 None。"""
        location = self.cache_location()["path"]
        known = self._installed_show
        try:
            if known is not None and known[0] == location and self._show_stamp(Path(known[1][0])) == known[1]:
                return known[2]
        except OSError:
            pass
        try:
            path = self._find_live_cache()
            stamp = self._show_stamp(path)
            show = live_cache.read_installed_show(path)
        except (ToolError, OSError, ValueError, struct.error):
            return None
        if show.mode != "official":
            show = replace(show, replaced_at=stamp[2] / 1e9)
        self._installed_show = (location, stamp, show)
        return show

    @staticmethod
    def _show_stamp(path: Path) -> tuple[str, int, int]:
        info = path.stat()
        return str(path), info.st_size, info.st_mtime_ns

    def _live_cache_status(self) -> dict[str, Any]:
        show = self.installed_show()
        known = self._installed_show
        if show is not None and known is not None:
            return {"path": known[1][0], "label": N_("官方原版") if show.mode == "official" else N_("已修补")}
        try:
            return {"path": str(self._find_live_cache()), "label": N_("未识别版本")}
        except ToolError:
            return {"path": None, "label": N_("未找到")}

    def status(self) -> dict[str, Any]:
        detected = self._detected_cache_root()
        return {
            "ok": True,
            "config_revision": self.settings.revision,
            "vrchat_running": vrchat_running(),
            "live_cache": self._live_cache_status(),
            "cache_location": self.cache_location(),
            "cache_location_error": self._cache_location_error,
            "detected_cache_root": str(detected) if detected is not None else None,
            "console_url": self.url,
        }

    def event_schedule(self, now: Optional[datetime] = None) -> list[dict[str, str]]:
        """返回官方场次。start 是 UTC 时刻，页面用它按浏览器时区显示并倒计时。"""
        current = now or datetime.now(timezone.utc)
        events = []
        for text in live_cache.OFFICIAL_EVENTS:
            start = datetime.strptime(text, live_cache.EVENT_FORMAT).replace(tzinfo=live_cache.JST)
            if current < start:
                status, label = "upcoming", N_("未开始")
            elif current < start + timedelta(seconds=LIVE_EVENT_DURATION_SECONDS):
                status, label = "ongoing", N_("进行中")
            else:
                status, label = "ended", N_("已结束")
            events.append(
                {
                    "text": live_cache.event_text_to_local(text, self.local_tz),
                    "start": start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "status": status,
                    "label": label,
                }
            )
        return events
