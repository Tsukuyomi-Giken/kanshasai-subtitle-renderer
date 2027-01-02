import errno
import sys
import unittest
from pathlib import Path
from typing import Any, Optional, cast

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer import errors  # noqa: E402
from kanshasai_subtitle_renderer.live_cache import ToolError  # noqa: E402

try:
    from kanshasai_subtitle_renderer import webapp as _webapp

    HAS_FLASK = True
except ModuleNotFoundError:
    _webapp = None
    HAS_FLASK = False

webapp = cast(Any, _webapp)

CACHE_PATH = r"D:\VRChat\Cache-WindowsPlayer\ABCD\__data"


def _permission_error() -> PermissionError:
    return PermissionError(errno.EACCES, "Permission denied", CACHE_PATH)


class FriendlyErrorTest(unittest.TestCase):
    def test_permission_error_hides_internals(self) -> None:
        message = errors.friendly_error(_permission_error())
        self.assertEqual(message, errors.PERMISSION_MESSAGE)
        self.assertIn("权限不足", message)
        self.assertIn("请检查文件夹的权限", message)
        for leak in ("Errno", "Permission denied", "PermissionError", "__data", "D:\\"):
            self.assertNotIn(leak, message)

    def test_errno_mappings(self) -> None:
        cases = [
            (OSError(errno.EACCES, "Permission denied"), errors.PERMISSION_MESSAGE),
            (OSError(errno.EPERM, "Operation not permitted"), errors.PERMISSION_MESSAGE),
            (FileNotFoundError(errno.ENOENT, "No such file or directory"), errors.NOT_FOUND_MESSAGE),
            (OSError(errno.ENOENT, "No such file or directory"), errors.NOT_FOUND_MESSAGE),
            (OSError(errno.ENOSPC, "No space left on device"), errors.DISK_FULL_MESSAGE),
            (OSError(errno.EROFS, "Read-only file system"), errors.READ_ONLY_MESSAGE),
            (OSError(errno.EBUSY, "Device or resource busy"), errors.BUSY_MESSAGE),
            (OSError(errno.EADDRINUSE, "Address already in use"), errors.PORT_IN_USE_MESSAGE),
        ]
        for exc, expected in cases:
            with self.subTest(errno=exc.errno):
                self.assertEqual(errors.friendly_error(exc), expected)

    def test_winerror_mappings(self) -> None:
        permission = OSError("access denied")
        setattr(permission, "winerror", 5)  # noqa: B010
        self.assertEqual(errors.friendly_error(permission), errors.PERMISSION_MESSAGE)
        busy = OSError("sharing violation")
        setattr(busy, "winerror", 32)  # noqa: B010
        self.assertEqual(errors.friendly_error(busy), errors.BUSY_MESSAGE)
        busy.errno = errno.EACCES
        self.assertEqual(errors.friendly_error(busy), errors.BUSY_MESSAGE)

    def test_english_message_without_errno_attributes_is_translated(self) -> None:
        exc = RuntimeError(f"[Errno 13] Permission denied: '{CACHE_PATH}'")
        message = errors.friendly_error(exc)
        self.assertEqual(message, errors.PERMISSION_MESSAGE)
        for leak in ("Errno", "Permission denied", "__data", "D:\\"):
            self.assertNotIn(leak, message)

    def test_unknown_error_is_generic(self) -> None:
        self.assertEqual(
            errors.friendly_error(RuntimeError(r"boom at C:\Users\someone\secret")),
            errors.UNKNOWN_MESSAGE,
        )

    def test_cause_chain_is_translated(self) -> None:
        try:
            try:
                raise _permission_error()
            except OSError as cause:
                raise RuntimeError("copy failed") from cause
        except RuntimeError as exc:
            self.assertEqual(errors.friendly_error(exc), errors.PERMISSION_MESSAGE)
            self.assertEqual(errors.error_summary(exc), "权限不足")

    def test_error_summary_hides_internals(self) -> None:
        cases = [
            (_permission_error(), "权限不足"),
            (OSError(errno.ENOSPC, "No space left on device"), "磁盘空间不足"),
            (OSError(errno.EROFS, "Read-only file system"), "目录只读"),
            (OSError(errno.EBUSY, "Device or resource busy"), "文件被占用"),
            (OSError(errno.EADDRINUSE, "Address already in use"), "端口被占用"),
            (FileNotFoundError(errno.ENOENT, "No such file or directory", CACHE_PATH), "找不到文件"),
            (RuntimeError("boom"), "未知错误"),
        ]
        for exc, expected in cases:
            with self.subTest(expected=expected):
                summary = errors.error_summary(exc)
                self.assertEqual(summary, expected)
                for leak in ("Errno", "Permission", "__data", "D:\\", "RuntimeError"):
                    self.assertNotIn(leak, summary)


class FailingService:
    def __init__(self) -> None:
        self.status_error: Optional[BaseException] = None
        self.cache_location_error: Optional[BaseException] = None
        self.config_get_error: Optional[BaseException] = None
        self.config_update_error: Optional[BaseException] = None
        self.settings_error: Optional[str] = None

    def language(self) -> Optional[str]:
        return None

    def status(self) -> dict[str, Any]:
        if self.status_error is not None:
            raise self.status_error
        return {"ok": True}

    def set_cache_location(self, path: object) -> dict[str, Any]:
        if self.cache_location_error is not None:
            raise self.cache_location_error
        return {"mode": "auto", "path": None}

    def pick_cache_folder(self, path: object = None) -> Optional[str]:
        if self.cache_location_error is not None:
            raise self.cache_location_error
        return None

    def get_config(self) -> dict[str, Any]:
        if self.config_get_error is not None:
            raise self.config_get_error
        return {"config": {}}

    def update_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.config_update_error is not None:
            raise self.config_update_error
        return {"config": {}}


@unittest.skipUnless(HAS_FLASK, "需要 Flask")
class WebAppErrorMessageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.service = FailingService()
        self.app = webapp.create_app(self.service)
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()

    def test_permission_error_has_no_internals(self) -> None:
        self.service.cache_location_error = _permission_error()
        with self.assertLogs(self.app.logger, level="ERROR") as captured:
            response = self.client.post("/api/cache-location", json={"path": "D:/cache"})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json(), {"ok": False, "error": errors.PERMISSION_MESSAGE})
        self.assertTrue(any("Permission denied" in line for line in captured.output))

    def test_status_fallback_is_friendly(self) -> None:
        self.service.status_error = RuntimeError("boom")
        with self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.get("/api/status")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json(), {"ok": False, "error": errors.UNKNOWN_MESSAGE})

    def test_errors_use_the_page_language(self) -> None:
        self.service.config_update_error = _permission_error()
        for language, expected in (
            ("en", "Could not save the settings: no permission."),
            ("ja", "設定を保存できません：権限がありません。"),
            ("zh-TW", "設定儲存失敗：權限不足。"),
            ("zh-CN", "配置保存失败：权限不足。"),
        ):
            with self.subTest(language=language), self.assertLogs(self.app.logger, level="ERROR"):
                response = self.client.post("/api/config", json={}, headers={"Accept-Language": language})
                self.assertEqual(response.get_json()["error"], expected)

    def test_config_fallbacks_use_short_reason(self) -> None:
        self.service.config_get_error = RuntimeError("boom")
        with self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.get("/api/config")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json(), {"ok": False, "error": "配置读取失败：未知错误。"})

        self.service.config_get_error = None
        self.service.config_update_error = _permission_error()
        with self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.post("/api/config", json={"language": "ja"})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json(), {"ok": False, "error": "配置保存失败：权限不足。"})

    def test_tool_errors_are_returned_unchanged(self) -> None:
        error = ToolError("找不到这个缓存位置。\n请检查路径后重试。")
        self.service.cache_location_error = error
        response = self.client.post("/api/cache-location", json={})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"ok": False, "error": str(error)})


if __name__ == "__main__":
    unittest.main()
