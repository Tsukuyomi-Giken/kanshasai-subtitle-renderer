import json
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional, cast
from unittest import mock

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer import (  # noqa: E402
    embedded_web,
    live_cache,
    settings,
)
from kanshasai_subtitle_renderer import service as service_module  # noqa: E402
from kanshasai_subtitle_renderer.errors import UNKNOWN_MESSAGE  # noqa: E402
from kanshasai_subtitle_renderer.i18n import CATALOG_LANGUAGES, catalog_for  # noqa: E402
from kanshasai_subtitle_renderer.service import ConsoleService  # noqa: E402
from kanshasai_subtitle_renderer.specs import (  # noqa: E402
    DEFAULT_PORT,
    LIVE_EVENT_DURATION_SECONDS,
)

try:
    from kanshasai_subtitle_renderer import webapp as _webapp

    HAS_FLASK = True
except ModuleNotFoundError:
    _webapp = None
    HAS_FLASK = False

webapp = cast(Any, _webapp)


OVERLAY_BROWSER = "Mozilla/5.0 Chrome/140.0.0.0 Safari/537.36 Kanshasai-Subtitle-Renderer-Overlay"


class FakeService:
    def __init__(self) -> None:
        self.status_payload = {"ok": True, "cache_location_error": None}
        self.cache_location_payload = {"mode": "auto", "path": None}
        self.cache_location_args = None
        self.cache_location_error = None
        self.pick_initial = "unset"
        self.picked_folder = None
        self.pick_error = None
        self.settings_error = None
        self.config_payload: dict[str, Any] = {
            "path": "D:/tmp/kanshasai-subtitle-renderer.config.json",
            "config": {
                "cache_path": None,
                "language": None,
                "color_scheme": "system",
                "theme": "default",
            },
            "cache_path": None,
            "cache_location": {"mode": "auto", "path": None},
            "load_error": None,
            "save_error": None,
        }
        self.config_args = None
        self.config_error = None
        self.schedule_payload: list[dict[str, str]] = []
        self.schedule_args: list[Optional[datetime]] = []

    def language(self) -> Optional[str]:
        return self.config_payload["config"]["language"]

    def status(self) -> dict[str, Any]:
        return self.status_payload

    def set_cache_location(self, path: object) -> dict[str, Any]:
        if self.cache_location_error is not None:
            raise self.cache_location_error
        self.cache_location_args = path
        if path:
            self.cache_location_payload = {"mode": "manual", "path": str(path)}
        else:
            self.cache_location_payload = {"mode": "auto", "path": None}
        return self.cache_location_payload

    def pick_cache_folder(self, path: object = None) -> Optional[str]:
        if self.pick_error is not None:
            raise self.pick_error
        self.pick_initial = path
        return self.picked_folder

    def get_config(self) -> dict[str, Any]:
        return self.config_payload

    def update_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.config_error is not None:
            raise self.config_error
        self.config_args = payload
        return self.config_payload

    def event_schedule(self, now: Optional[datetime] = None) -> list[dict[str, str]]:
        self.schedule_args.append(now)
        return self.schedule_payload


@unittest.skipUnless(HAS_FLASK, "需要 Flask")
class WebConsoleRouteTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.service = ConsoleService(
            port=DEFAULT_PORT,
            config_path=self.root / "kanshasai-subtitle-renderer.config.json",
            run_dir=self.root,
        )
        self.app = webapp.create_app(self.service)
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_embedded_web_module_matches_source_files(self) -> None:
        source_root = PACKAGE_ROOT / "kanshasai_subtitle_renderer"
        self.assertEqual(set(embedded_web.TEMPLATES), {"base.html", "index.html", "about.html", "subtitles.html"})
        static_root = source_root / "static"
        expected_static = {
            path.relative_to(static_root).as_posix()
            for path in static_root.rglob("*")
            if path.is_file() and path.relative_to(static_root).as_posix() != "favicon.ico"
        }
        self.assertEqual(set(embedded_web.STATIC_FILES), expected_static)
        self.assertEqual(set(embedded_web.STATIC_MIMETYPES), expected_static)
        self.assertNotIn("favicon.ico", embedded_web.STATIC_FILES)
        self.assertEqual(embedded_web.STATIC_MIMETYPES["app.js"], "application/javascript")
        self.assertEqual(embedded_web.STATIC_MIMETYPES["style.css"], "text/css")
        self.assertEqual(embedded_web.STATIC_MIMETYPES["fonts/KaguyaPopSans-title.woff2"], "font/woff2")
        self.assertEqual(embedded_web.STATIC_MIMETYPES["fonts/OFL.txt"], "text/plain")
        for name, content in embedded_web.TEMPLATES.items():
            self.assertEqual(content, (source_root / "templates" / name).read_text(encoding="utf-8"))
        for name, content in embedded_web.STATIC_FILES.items():
            source = source_root / "static" / name
            expected = source.read_bytes() if isinstance(content, bytes) else source.read_text(encoding="utf-8")
            self.assertEqual(content, expected)
        self.assertEqual(set(embedded_web.MESSAGE_CATALOGS), set(CATALOG_LANGUAGES.values()))
        for locale, content in embedded_web.MESSAGE_CATALOGS.items():
            self.assertEqual(
                content,
                (source_root / "locale" / locale / "LC_MESSAGES" / "messages.mo").read_bytes(),
            )
        self.assertEqual(embedded_web.FAVICON_ICO, (source_root / "static" / "favicon.ico").read_bytes())

    def test_static_assets_are_served_from_embedded_module(self) -> None:
        self.assertIsNone(self.app.static_folder)
        for name, mimetype in (
            ("app.js", "application/javascript"),
            ("ui-helpers.js", "application/javascript"),
            ("panel/panel.js", "application/javascript"),
            ("panel/messages.js", "application/javascript"),
            ("panel/panel.css", "text/css"),
            ("fonts/KaguyaPopSans-title.woff2", "font/woff2"),
            ("fonts/OFL.txt", "text/plain"),
            ("style.css", "text/css"),
        ):
            with self.subTest(name=name):
                response = self.client.get(f"/static/{name}")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, webapp.static_bytes(name))
                self.assertTrue(response.headers.get("Content-Type", "").startswith(mimetype))
                self.assertEqual(response.mimetype, embedded_web.STATIC_MIMETYPES[name])
                self.assertEqual(response.headers.get("Cache-Control"), "no-cache")
                self.assertTrue(response.headers.get("ETag"))
                cached = self.client.get(f"/static/{name}", headers={"If-None-Match": response.headers["ETag"]})
                self.assertEqual(cached.status_code, 304)
        for name in embedded_web.STATIC_FILES:
            with self.subTest(name=name):
                response = self.client.get(f"/static/{name}")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, embedded_web.STATIC_MIMETYPES[name])
                self.assertEqual(response.headers.get("Cache-Control"), "no-cache")
        favicon = self.client.get("/favicon.ico")
        self.assertEqual(favicon.status_code, 200)
        self.assertEqual(favicon.get_data(), embedded_web.FAVICON_ICO)
        self.assertTrue(favicon.headers.get("Content-Type", "").startswith("image/x-icon"))
        self.assertEqual(favicon.headers.get("Cache-Control"), "no-cache")
        self.assertTrue(favicon.headers.get("ETag"))
        cached_favicon = self.client.get("/favicon.ico", headers={"If-None-Match": favicon.headers["ETag"]})
        self.assertEqual(cached_favicon.status_code, 304)
        for page in ("/", "/about"):
            with self.subTest(page=page):
                text = self.client.get(page).get_data(as_text=True)
                self.assertIn('<link rel="icon" href="/favicon.ico" type="image/x-icon">', text)
        self.assertEqual(self.client.get("/static/missing.js").status_code, 404)
        self.assertEqual(self.client.get("/static/sub/app.js").status_code, 404)
        self.assertEqual(self.client.get("/static/favicon.ico").status_code, 404)

    def test_static_route_uses_generated_metadata_for_unknown_suffixes(self) -> None:
        with (
            mock.patch.dict(embedded_web.STATIC_FILES, {"extra/notes.bin": b"\x00\x01"}),
            mock.patch.dict(embedded_web.STATIC_MIMETYPES, {"extra/notes.bin": "application/x-test"}),
        ):
            response = self.client.get("/static/extra/notes.bin")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b"\x00\x01")
        self.assertEqual(response.mimetype, "application/x-test")
        self.assertEqual(response.headers.get("Cache-Control"), "no-cache")

    def test_pages_have_nothing_the_security_policy_blocks(self) -> None:
        for path in ("/", "/about"):
            with self.subTest(path=path):
                text = self.client.get(path).get_data(as_text=True)
                self.assertNotRegex(text, r'<style|\sstyle="|\son\w+="')
                for tag in re.findall(r"<(?:script|link)\b[^>]*>", text):
                    self.assertRegex(tag, r'\s(?:src|href)="/')

    def test_page_ids_are_unique_and_references_exist(self) -> None:
        for path in ("/", "/about"):
            with self.subTest(path=path):
                text = self.client.get(path).get_data(as_text=True)
                ids = re.findall(r'\sid="([^"]+)"', text)
                self.assertEqual(len(ids), len(set(ids)))
                references = r'\s(?:for|popovertarget|aria-labelledby|aria-describedby)="([^"]+)"'
                self.assertLessEqual(set(" ".join(re.findall(references, text)).split()), set(ids))

    def test_page_has_every_element_the_script_uses(self) -> None:
        # frontend.test.js 用假元素运行脚本，页面上少了元素只有这里能发现。
        text = self.client.get("/").get_data(as_text=True)
        script = (PACKAGE_ROOT / "kanshasai_subtitle_renderer" / "static" / "app.js").read_text(encoding="utf-8")
        ids = set(re.findall(r'\$\("#([\w-]+)', script))
        self.assertTrue(ids)
        self.assertLessEqual(ids, set(re.findall(r'\sid="([^"]+)"', text)))
        # “字幕”一栏是一个自定义元素，内容由 panel/panel.js 写入；控制台的脚本从它读取状态行的文字。
        self.assertIn('$("kanshasai-subtitle-renderer-panel")', script)
        self.assertEqual(text.count("<kanshasai-subtitle-renderer-panel "), 1)
        self.assertIn('<link rel="stylesheet" href="/static/panel/panel.css">', text)
        self.assertIn('<script type="module" src="/static/panel/panel.js"></script>', text)

    def test_subtitles_are_on_the_first_screen(self) -> None:
        text = self.client.get("/").get_data(as_text=True)
        panel = re.search(r"<kanshasai-subtitle-renderer-panel [^>]*>", text)
        assert panel is not None
        # 状态已经在页面顶部，元素带 no-status，不再显示一次。缓存位置由页面自己的输入框管，不交给元素。
        self.assertEqual(panel.group(), '<kanshasai-subtitle-renderer-panel lang="zh-CN" api-base="/api/" no-status>')
        self.assertLess(text.index('id="status-summary"'), panel.start())
        self.assertLess(panel.start(), text.index("<details"))

    def test_about_page_shows_credits_and_event_times(self) -> None:
        event = {
            "text": "2026/12/26 20:00:00",
            "start": "2026-12-26T12:00:00Z",
            "status": "upcoming",
            "label": "未开始",
        }
        schedule = [event]
        with mock.patch.object(self.service, "event_schedule", return_value=schedule):
            text = self.client.get("/about").get_data(as_text=True)
        for shown in (webapp.__version__, "MPL-2.0", "1126560377", "TsukijinH", "归雁又回"):
            self.assertIn(shown, text)
        # about.js 从这几处读取开演时间和演出时长，再更新倒计时。
        self.assertRegex(text, rf'<ol class="events[^>]*data-live-duration="{LIVE_EVENT_DURATION_SECONDS}"')
        self.assertRegex(text, r'<time datetime="2026-12-26T12:00:00Z">[^<]*</time><span class="event-state">')

    def test_overlay_page_has_nothing_that_opens_on_the_desktop(self) -> None:
        for path in ("/", "/about"):
            for user_agent, on_desktop in ((OVERLAY_BROWSER, False), ("Mozilla/5.0", True)):
                with self.subTest(path=path, user_agent=user_agent):
                    text = self.client.get(path, headers={"User-Agent": user_agent}).get_data(as_text=True)
                    self.assertEqual('target="_blank"' in text, on_desktop)
                    # style.css 靠这个标记只在面板里禁止选中文字。
                    self.assertEqual(" data-overlay>" in text, not on_desktop)
                    if not on_desktop:
                        # 面板里没有后退按钮，所以链接只能指向能点回来的页面。
                        self.assertLessEqual(set(re.findall(r'<a\b[^>]*href="([^"]*)"', text)), {"/", "/about"})
                    if path == "/":
                        # “字幕”一栏的元素靠 overlay 属性去掉选择文件和文件夹的按钮。
                        self.assertEqual(" no-status overlay>" in text, not on_desktop)
                        self.assertEqual('id="cache-location-browse"' in text, on_desktop)
                        self.assertIn('id="cache-path"', text)

    def test_laser_movement_does_not_drag_links_or_select_text(self) -> None:
        css = webapp.static_bytes("style.css").decode("utf-8")
        self.assertRegex(css, r"(?m)^a \{[^}]*-webkit-user-drag: none;")
        self.assertIn("[data-overlay] { user-select: none; }", css)
        self.assertIn("[data-overlay] input { user-select: text; }", css)

    def test_steamvr_autostart_starts_hidden(self) -> None:
        text = self.client.get("/").get_data(as_text=True)
        self.assertRegex(
            text, r'<div id="steamvr-settings" hidden>\s*<label[^>]*><input type="checkbox" id="steamvr-autolaunch"'
        )
        self.assertIn('<p id="steamvr-hint" class="small" hidden>', text)
        self.assertIn('<p class="small">移动或删除工具的文件夹前，请先取消勾选。</p>', text)

    def test_pages_use_the_saved_language_and_color_scheme(self) -> None:
        for language, scheme in (("zh-CN", "system"), ("ja", "light"), ("en", "dark")):
            response = self.client.post("/api/config", json={"language": language, "color_scheme": scheme})
            self.assertEqual(response.status_code, 200)
            for path in ("/", "/about"):
                with self.subTest(path=path, language=language, scheme=scheme):
                    response = self.client.get(path)
                    self.assertEqual(response.headers.get("Cache-Control"), "no-store")
                    text = response.get_data(as_text=True)
                    fixed = "" if scheme == "system" else f' data-color-scheme="{scheme}"'
                    self.assertIn(f'<html lang="{language}"{fixed}>', text)
                    colors = "light dark" if scheme == "system" else scheme
                    self.assertIn(f'<meta name="color-scheme" content="{colors}">', text)
                    pressed = re.findall(r'<button\b[^>]*\svalue="([^"]+)"[^>]*aria-pressed="true"', text)
                    self.assertEqual(pressed, [language, scheme] + (["default"] if path == "/about" else []))

    def test_film_theme_is_loaded_only_when_chosen(self) -> None:
        response = self.client.get("/static/theme-film.css")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/css")
        for theme, loaded in (("default", False), ("film", True)):
            self.assertEqual(self.client.post("/api/config", json={"theme": theme}).status_code, 200)
            for path in ("/", "/about"):
                with self.subTest(theme=theme, path=path):
                    text = self.client.get(path).get_data(as_text=True)
                    self.assertEqual("/static/theme-film.css" in text, loaded)
                    if path == "/about":
                        self.assertRegex(text, rf'value="{theme}" aria-pressed="true"')

    def test_running_console_is_recognized_by_its_health_answer(self) -> None:
        response = self.client.get(webapp.HEALTH_PATH)
        self.assertEqual((response.status_code, response.data), (200, webapp.HEALTH_BODY))
        for status, body, expected in (
            (200, response.data, True),
            (404, response.data, False),
            (200, b"another program", False),
        ):
            with (
                self.subTest(status=status, body=body),
                mock.patch.object(webapp.http.client, "HTTPConnection") as connection,
            ):
                answer = connection.return_value.getresponse.return_value
                answer.status = status
                answer.read.return_value = body
                self.assertIs(webapp._existing_console(DEFAULT_PORT), expected)

    def test_pages_are_not_translated_by_the_browser(self) -> None:
        for path in ("/", "/about"):
            self.assertIn('<meta name="google" content="notranslate">', self.client.get(path).get_data(as_text=True))


@unittest.skipUnless(HAS_FLASK, "需要 Flask")
class WebConsoleApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.service = FakeService()
        self.app = webapp.create_app(self.service)
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()

    def test_status_passthrough_is_no_store(self) -> None:
        response = self.client.get("/api/status")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["ok"], True)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_config_can_be_read(self) -> None:
        response = self.client.get("/api/config")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["config"], self.service.config_payload["config"])
        self.assertIn("cache_location", payload)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_config_update_maps_payload(self) -> None:
        payload = {"language": "ja", "cache_path": None}
        response = self.client.post("/api/config", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])
        self.assertEqual(self.service.config_args, payload)

    def test_config_errors_are_json(self) -> None:
        self.service.config_error = live_cache.ToolError("配置保存测试错误")
        response = self.client.post("/api/config", json={"language": "ja"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"ok": False, "error": "配置保存测试错误"})
        response = self.client.post("/api/config", data="not json", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.get_json()["ok"])

    def test_non_json_request_is_rejected(self) -> None:
        response = self.client.post("/api/cache-location", data="not json", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.get_json()["ok"])
        self.assertEqual(response.get_json(), {"ok": False, "error": "请求体必须是 JSON 对象。"})
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_api_errors_are_json_and_no_store(self) -> None:
        self.service.cache_location_error = live_cache.ToolError("缓存位置测试错误")
        response = self.client.post("/api/cache-location", json={"path": "D:/cache"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"ok": False, "error": "缓存位置测试错误"})
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")

        self.service.cache_location_error = RuntimeError("boom")
        with self.assertLogs(self.app.logger, level="ERROR") as captured:
            response = self.client.post("/api/cache-location", json={"path": "D:/cache"})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json(), {"ok": False, "error": UNKNOWN_MESSAGE})
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertTrue(any("cache location update failed" in line for line in captured.output))

    def test_cache_location_can_be_set_and_reset(self) -> None:
        response = self.client.post("/api/cache-location", json={"path": "D:/VRChatCache"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "ok": True,
                "cache_location": {"mode": "manual", "path": "D:/VRChatCache"},
            },
        )
        self.assertEqual(self.service.cache_location_args, "D:/VRChatCache")

        response = self.client.post("/api/cache-location", json={"path": None})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "ok": True,
                "cache_location": {"mode": "auto", "path": None},
            },
        )
        self.assertIsNone(self.service.cache_location_args)

    def test_cache_location_error_is_json(self) -> None:
        self.service.cache_location_error = live_cache.ToolError("找不到这个缓存位置")
        response = self.client.post("/api/cache-location", json={"path": "D:/bad"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json(),
            {"ok": False, "error": "找不到这个缓存位置"},
        )

    def test_cache_location_browse_cancelled_leaves_location_unchanged(self) -> None:
        response = self.client.post(
            "/api/cache-location",
            json={"browse": True, "path": "D:/current-cache"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"ok": True, "cancelled": True})
        self.assertEqual(self.service.pick_initial, "D:/current-cache")
        self.assertIsNone(self.service.cache_location_args)

    def test_cache_location_browse_uses_selected_folder(self) -> None:
        self.service.picked_folder = "D:/PickedCache"
        response = self.client.post(
            "/api/cache-location",
            json={"browse": True, "path": "D:/current-cache"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "ok": True,
                "cache_location": {"mode": "manual", "path": "D:/PickedCache"},
            },
        )
        self.assertEqual(self.service.pick_initial, "D:/current-cache")
        self.assertEqual(self.service.cache_location_args, "D:/PickedCache")

    def test_cache_location_browse_is_refused_in_the_overlay(self) -> None:
        for language, expected in (
            ("zh-CN", "SteamVR 面板里不能选择文件夹，请直接填写缓存位置。"),
            ("en", "You can't choose a folder in the SteamVR panel. Type the cache location instead."),
        ):
            with self.subTest(language=language):
                response = self.client.post(
                    "/api/cache-location",
                    json={"browse": True, "path": "D:/current-cache"},
                    headers={"User-Agent": OVERLAY_BROWSER, "Accept-Language": language},
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.get_json(), {"ok": False, "error": expected})
        self.assertEqual(self.service.pick_initial, "unset")
        response = self.client.post(
            "/api/cache-location", json={"path": "D:/VRChatCache"}, headers={"User-Agent": OVERLAY_BROWSER}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.service.cache_location_args, "D:/VRChatCache")

    def test_answers_use_the_page_language_the_request_names(self) -> None:
        # “字幕”一栏的元素放在其他程序的页面里时，那个页面的语言和这里保存的、浏览器偏好的都无关。
        source = "SteamVR 面板里不能选择文件夹，请直接填写缓存位置。"
        self.service.config_payload["config"]["language"] = "ja"
        for named, used in (("en", "en"), ("zh-CN", "zh-CN"), ("ko", "ko"), ("fr", "ja"), (None, "ja")):
            with self.subTest(named=named):
                headers = {"User-Agent": OVERLAY_BROWSER, "Accept-Language": "vi"}
                if named is not None:
                    headers["X-Page-Language"] = named
                response = self.client.post("/api/cache-location", json={"browse": True}, headers=headers)
                self.assertEqual(response.get_json(), {"ok": False, "error": catalog_for(used).gettext(source)})
        answer = {"ok": True, "cache_location_error": "请填写完整的缓存路径。"}
        with mock.patch.object(self.service, "status", return_value=answer):
            status = self.client.get("/api/status", headers={"X-Page-Language": "en"}).get_json()
        self.assertEqual(status["cache_location_error"], catalog_for("en").gettext("请填写完整的缓存路径。"))
        self.assertNotEqual(status["cache_location_error"], "请填写完整的缓存路径。")

    def test_cache_location_browse_error_is_json(self) -> None:
        self.service.pick_error = live_cache.ToolError("无法打开文件夹选择窗口：boom")
        response = self.client.post(
            "/api/cache-location",
            json={"browse": True},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json(),
            {"ok": False, "error": "无法打开文件夹选择窗口：boom"},
        )


@unittest.skipUnless(HAS_FLASK, "需要 Flask")
class WebConsoleSecurityTest(unittest.TestCase):
    def setUp(self) -> None:
        self.service = FakeService()
        self.app = webapp.create_app(self.service)
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()

    def test_loopback_hosts_are_allowed(self) -> None:
        for base_url in (
            "http://localhost",
            "http://localhost:17842",
            "http://127.0.0.1",
            "http://127.0.0.1:17842",
            "http://[::1]",
            "http://[::1]:17842",
        ):
            with self.subTest(base_url=base_url):
                response = self.client.get("/api/status", base_url=base_url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_responses_include_strict_security_headers(self) -> None:
        for path in ("/", "/about", "/api/status", "/static/app.js"):
            with self.subTest(path=path):
                response = self.client.get(path)
                csp = response.headers.get("Content-Security-Policy", "")
                self.assertIn("default-src 'self'", csp)
                self.assertIn("script-src 'self'", csp)
                self.assertNotIn("unsafe-inline", csp)
                self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
                self.assertEqual(response.headers.get("Permissions-Policy"), "camera=(), geolocation=(), microphone=()")

    def test_untrusted_hosts_are_rejected_before_routes_run(self) -> None:
        for base_url in (
            "http://evil.example",
            "http://evil.example:17842",
            "http://192.168.1.20:17842",
            "http://localhost.evil.example",
            "http://127.0.0.1.evil.example",
        ):
            for path in ("/", "/about", "/api/status", "/static/app.js", "/favicon.ico", webapp.HEALTH_PATH):
                with self.subTest(base_url=base_url, path=path):
                    response = self.client.get(path, base_url=base_url)
                    self.assertEqual(response.status_code, 400)
        self.assertEqual(self.service.schedule_args, [])

    def test_untrusted_host_json_api_response_is_json(self) -> None:
        response = self.client.post(
            "/api/cache-location",
            json={"path": "D:/cache"},
            base_url="http://evil.example",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"ok": False, "error": "Host 不在允许列表内。"})
        self.assertIsNone(self.service.cache_location_args)

    def test_subtitle_routes_follow_the_same_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = ConsoleService(run_dir=Path(tmp), config_path=Path(tmp) / "config.json")
            client = webapp.create_app(service).test_client()
            response = client.get("/api/subtitles")
            self.assertEqual((response.status_code, response.get_json()["packs"]), (200, []))
            self.assertEqual(response.headers.get("Cache-Control"), "no-store")
            response = client.get("/api/subtitles", base_url="http://evil.example")
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.get_json(), {"ok": False, "error": "Host 不在允许列表内。"})
            for origin, status in (("http://evil.example", 403), ("http://localhost", 200)):
                response = client.post("/api/subtitles/selection", json={"pack": None}, headers={"Origin": origin})
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_extra_allowed_hosts_are_accepted(self) -> None:
        app = webapp.create_app(
            self.service,
            extra_allowed_hosts=["192.168.1.20", "console.lan:17842", "0.0.0.0", "::"],
        )
        app.config.update(TESTING=True)
        client = app.test_client()
        for base_url in ("http://192.168.1.20:17842", "http://console.lan:17842"):
            with self.subTest(base_url=base_url):
                self.assertEqual(client.get("/api/status", base_url=base_url).status_code, 200)
        for base_url in ("http://192.168.1.21:17842", "http://0.0.0.0:17842", "http://[::]:17842"):
            with self.subTest(base_url=base_url):
                self.assertEqual(client.get("/api/status", base_url=base_url).status_code, 400)

    def test_write_requests_without_origin_stay_available(self) -> None:
        response = self.client.post("/api/cache-location", json={"path": "D:/cache"}, base_url="http://localhost:17842")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.service.cache_location_args, "D:/cache")

        self.service.cache_location_args = None
        response = self.client.post(
            "/api/cache-location",
            json={"path": "D:/cache"},
            headers={"Origin": ""},
            base_url="http://localhost:17842",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.service.cache_location_args, "D:/cache")

    def test_write_requests_accept_same_origin(self) -> None:
        for origin, base_url in (
            ("http://localhost", "http://localhost"),
            ("http://localhost:17842", "http://localhost:17842"),
            ("http://127.0.0.1:17842", "http://127.0.0.1:17842"),
            ("http://[::1]:17842", "http://[::1]:17842"),
            ("https://localhost:17842", "https://localhost:17842"),
        ):
            self.service.cache_location_args = None
            with self.subTest(origin=origin, base_url=base_url):
                response = self.client.post(
                    "/api/cache-location",
                    json={"path": "D:/cache"},
                    headers={"Origin": origin},
                    base_url=base_url,
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.service.cache_location_args, "D:/cache")

    def test_write_requests_reject_cross_origin_requests(self) -> None:
        for origin, base_url in (
            ("http://evil.example", "http://localhost"),
            ("http://localhost:9999", "http://localhost:17842"),
            ("https://localhost:17842", "http://localhost:17842"),
            ("http://localhost", "http://localhost:17842"),
            ("http://127.0.0.1:17842", "http://localhost:17842"),
            ("null", "http://localhost"),
        ):
            self.service.cache_location_args = None
            with self.subTest(origin=origin, base_url=base_url):
                response = self.client.post(
                    "/api/cache-location",
                    json={"path": "D:/cache"},
                    headers={"Origin": origin},
                    base_url=base_url,
                )
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.get_json(), {"ok": False, "error": "Origin 与当前站点不一致。"})
                self.assertEqual(response.headers.get("Cache-Control"), "no-store")
                self.assertIsNone(self.service.cache_location_args)

    def test_all_write_routes_reject_cross_origin_requests(self) -> None:
        for path, payload in (
            ("/api/cache-location", {"path": "D:/cache"}),
            ("/api/config", {"language": "ja"}),
            ("/api/steamvr", {"autolaunch": True}),
        ):
            with self.subTest(path=path):
                response = self.client.post(
                    path,
                    json=payload,
                    headers={"Origin": "http://evil.example"},
                    base_url="http://localhost",
                )
                self.assertEqual(response.status_code, 403)
                self.assertFalse(response.get_json()["ok"])
        self.assertIsNone(self.service.cache_location_args)
        self.assertIsNone(self.service.config_args)
        self.assertIsNone(self.service.cache_location_args)

    def test_read_requests_ignore_origin(self) -> None:
        response = self.client.get(
            "/api/status",
            headers={"Origin": "http://evil.example"},
            base_url="http://localhost",
        )
        self.assertEqual(response.status_code, 200)


@unittest.skipUnless(HAS_FLASK, "需要 Flask")
class WebAppPortTest(unittest.TestCase):
    def test_default_port(self) -> None:
        self.assertEqual(DEFAULT_PORT, 17842)

    def test_find_available_port_prefers_free_start(self) -> None:
        with mock.patch.object(webapp, "_can_bind", return_value=True):
            self.assertEqual(
                webapp._find_available_port("127.0.0.1", DEFAULT_PORT),
                DEFAULT_PORT,
            )

    def test_find_available_port_increments_conflicts(self) -> None:
        with mock.patch.object(
            webapp,
            "_can_bind",
            side_effect=lambda host, port: port >= DEFAULT_PORT + 2,
        ):
            self.assertEqual(
                webapp._find_available_port("127.0.0.1", DEFAULT_PORT),
                DEFAULT_PORT + 2,
            )

    def test_find_available_port_returns_none_when_exhausted(self) -> None:
        with mock.patch.object(webapp, "_can_bind", return_value=False):
            self.assertIsNone(webapp._find_available_port("127.0.0.1", 65535))

    def test_find_existing_console_reuses_occupied_fallback_port(self) -> None:
        with (
            mock.patch.object(
                webapp,
                "_can_bind",
                side_effect=lambda host, port: port >= DEFAULT_PORT + 2,
            ),
            mock.patch.object(
                webapp,
                "_existing_console",
                side_effect=lambda port: port == DEFAULT_PORT + 1,
            ),
        ):
            self.assertEqual(
                webapp._find_existing_console("127.0.0.1", DEFAULT_PORT),
                DEFAULT_PORT + 1,
            )

    def test_find_existing_console_stops_at_first_free_port(self) -> None:
        with (
            mock.patch.object(webapp, "_can_bind", return_value=True),
            mock.patch.object(webapp, "_existing_console") as existing,
        ):
            self.assertIsNone(webapp._find_existing_console("127.0.0.1", DEFAULT_PORT))
        existing.assert_not_called()

    def test_pause_before_close_waits_for_enter(self) -> None:
        with (
            mock.patch("builtins.print") as print_mock,
            mock.patch("builtins.input", return_value="") as input_mock,
        ):
            webapp._pause_before_close()
        input_mock.assert_called_once_with()
        self.assertIn("按 Enter 键关闭此窗口", print_mock.call_args.args[0])

    def test_parse_host_accepts_ports_and_bracketed_ipv6(self) -> None:
        self.assertEqual(webapp._parse_host("localhost:17842"), ("localhost", 17842))
        self.assertEqual(webapp._parse_host("127.0.0.1"), ("127.0.0.1", None))
        self.assertEqual(webapp._parse_host("[::1]:17842"), ("::1", 17842))
        self.assertEqual(webapp._parse_host("Example.COM."), ("example.com", None))
        self.assertIsNone(webapp._parse_host("localhost:abc"))
        self.assertIsNone(webapp._parse_host("localhost:0"))
        self.assertIsNone(webapp._parse_host(""))

    def test_bind_extra_allowed_hosts_only_for_concrete_addresses(self) -> None:
        self.assertEqual(webapp._bind_extra_allowed_hosts("192.168.1.20"), ("192.168.1.20",))
        self.assertEqual(webapp._bind_extra_allowed_hosts("console.lan"), ("console.lan",))
        for host in ("127.0.0.1", "::1", "localhost", "0.0.0.0", "::", ""):
            with self.subTest(host=host):
                self.assertEqual(webapp._bind_extra_allowed_hosts(host), ())

    def test_main_passes_concrete_bind_host_to_create_app(self) -> None:
        app = mock.MagicMock()
        with (
            mock.patch.dict(
                os.environ,
                {
                    "KANSHASAI_SUBTITLE_RENDERER_HOST": "192.168.1.20",
                    "KANSHASAI_SUBTITLE_RENDERER_PORT": str(DEFAULT_PORT),
                    "KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "1",
                },
            ),
            mock.patch.object(webapp, "_can_bind", return_value=True),
            mock.patch.object(webapp, "ConsoleService"),
            mock.patch.object(webapp, "create_app", return_value=app) as create_app,
            mock.patch("builtins.print"),
        ):
            exit_code = webapp.main()
        self.assertEqual(exit_code, 0)
        self.assertEqual(create_app.call_args.kwargs.get("extra_allowed_hosts"), ("192.168.1.20",))
        self.assertEqual(app.run.call_args.kwargs["host"], "192.168.1.20")

    def test_main_does_not_allow_wildcard_bind_hosts(self) -> None:
        app = mock.MagicMock()
        with (
            mock.patch.dict(
                os.environ,
                {
                    "KANSHASAI_SUBTITLE_RENDERER_HOST": "0.0.0.0",
                    "KANSHASAI_SUBTITLE_RENDERER_PORT": str(DEFAULT_PORT),
                    "KANSHASAI_SUBTITLE_RENDERER_ALLOWED_HOSTS": "",
                    "KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "1",
                },
            ),
            mock.patch.object(webapp, "_can_bind", return_value=True),
            mock.patch.object(webapp, "ConsoleService"),
            mock.patch.object(webapp, "create_app", return_value=app) as create_app,
            mock.patch("builtins.print"),
        ):
            exit_code = webapp.main()
        self.assertEqual(exit_code, 0)
        self.assertEqual(create_app.call_args.kwargs.get("extra_allowed_hosts"), ())
        self.assertEqual(app.run.call_args.kwargs["host"], "0.0.0.0")

    def test_main_passes_configured_allowed_hosts_for_wildcard_bind(self) -> None:
        app = mock.MagicMock()
        with (
            mock.patch.dict(
                os.environ,
                {
                    "KANSHASAI_SUBTITLE_RENDERER_HOST": "0.0.0.0",
                    "KANSHASAI_SUBTITLE_RENDERER_PORT": str(DEFAULT_PORT),
                    "KANSHASAI_SUBTITLE_RENDERER_ALLOWED_HOSTS": "vrc.lan, console.local:17842, vrc.lan",
                    "KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "1",
                },
            ),
            mock.patch.object(webapp, "_can_bind", return_value=True),
            mock.patch.object(webapp, "ConsoleService"),
            mock.patch.object(webapp, "create_app", return_value=app) as create_app,
            mock.patch("builtins.print"),
        ):
            exit_code = webapp.main()
        self.assertEqual(exit_code, 0)
        self.assertEqual(
            create_app.call_args.kwargs.get("extra_allowed_hosts"),
            ("vrc.lan", "console.local:17842"),
        )

    def test_main_uses_incremented_port_for_service(self) -> None:
        app = mock.MagicMock()
        with (
            mock.patch.dict(
                os.environ,
                {
                    "KANSHASAI_SUBTITLE_RENDERER_PORT": str(DEFAULT_PORT),
                    "KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "1",
                },
            ),
            mock.patch.object(
                webapp,
                "_can_bind",
                side_effect=lambda host, port: port >= DEFAULT_PORT + 1,
            ),
            mock.patch.object(webapp, "_existing_console", return_value=False),
            mock.patch.object(webapp, "ConsoleService") as service_cls,
            mock.patch.object(webapp, "create_app", return_value=app),
            mock.patch("builtins.print"),
        ):
            exit_code = webapp.main()
        self.assertEqual(exit_code, 0)
        service_cls.assert_called_once_with(port=DEFAULT_PORT + 1)
        self.assertEqual(app.run.call_args.kwargs["port"], DEFAULT_PORT + 1)

    def test_main_prints_startup_reminder_before_serving(self) -> None:
        app = mock.MagicMock()
        with (
            mock.patch.dict(
                os.environ,
                {
                    "KANSHASAI_SUBTITLE_RENDERER_PORT": str(DEFAULT_PORT),
                    "KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "1",
                },
            ),
            mock.patch.object(webapp, "_can_bind", return_value=True),
            mock.patch.object(webapp, "ConsoleService"),
            mock.patch.object(webapp, "create_app", return_value=app),
            mock.patch("builtins.print") as print_mock,
        ):
            exit_code = webapp.main()
        self.assertEqual(exit_code, 0)
        output = "\n".join(str(call.args[0]) for call in print_mock.call_args_list if call.args)
        self.assertIn("“感谢祭字幕渲染器！”控制台", output)
        self.assertIn("演出结束前请保持这个窗口打开", output)
        self.assertIn("按 Ctrl+C 停止", output)
        app.run.assert_called_once()
        self.assertIs(app.run.call_args.kwargs["request_handler"], webapp.ConsoleRequestHandler)

    def test_main_existing_console_does_not_start_second_service(self) -> None:
        with (
            mock.patch.dict(
                os.environ,
                {
                    "KANSHASAI_SUBTITLE_RENDERER_PORT": str(DEFAULT_PORT),
                    "KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "0",
                },
            ),
            mock.patch.object(webapp, "_can_bind", return_value=False),
            mock.patch.object(webapp, "_existing_console", return_value=True),
            mock.patch.object(webapp, "ConsoleService") as service_cls,
            mock.patch.object(webapp.webbrowser, "open") as open_window,
            mock.patch("builtins.input", return_value="") as input_mock,
            mock.patch("builtins.print") as print_mock,
        ):
            exit_code = webapp.main()
        self.assertEqual(exit_code, 0)
        service_cls.assert_not_called()
        open_window.assert_called_once_with(f"http://127.0.0.1:{DEFAULT_PORT}/")
        input_mock.assert_called_once_with()
        output = "\n".join(str(call.args[0]) for call in print_mock.call_args_list if call.args)
        self.assertIn("本次启动不会重复开启服务", output)
        self.assertIn("按 Enter 键关闭此窗口", output)

    def test_main_existing_console_on_fallback_port_does_not_start_second_service(self) -> None:
        with (
            mock.patch.dict(
                os.environ,
                {
                    "KANSHASAI_SUBTITLE_RENDERER_PORT": str(DEFAULT_PORT),
                    "KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "0",
                },
            ),
            mock.patch.object(
                webapp,
                "_can_bind",
                side_effect=lambda host, port: port >= DEFAULT_PORT + 2,
            ),
            mock.patch.object(
                webapp,
                "_existing_console",
                side_effect=lambda port: port == DEFAULT_PORT + 1,
            ),
            mock.patch.object(webapp, "ConsoleService") as service_cls,
            mock.patch.object(webapp.webbrowser, "open") as open_window,
            mock.patch("builtins.input", return_value=""),
            mock.patch("builtins.print"),
        ):
            exit_code = webapp.main()
        self.assertEqual(exit_code, 0)
        service_cls.assert_not_called()
        open_window.assert_called_once_with(f"http://127.0.0.1:{DEFAULT_PORT + 1}/")

    def test_main_start_failure_is_translated(self) -> None:
        app = mock.MagicMock()
        app.run.side_effect = PermissionError(13, "Permission denied", "port")
        with (
            mock.patch.dict(
                os.environ,
                {
                    "KANSHASAI_SUBTITLE_RENDERER_PORT": str(DEFAULT_PORT),
                    "KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER": "1",
                },
            ),
            mock.patch.object(webapp, "_can_bind", return_value=True),
            mock.patch.object(webapp, "ConsoleService"),
            mock.patch.object(webapp, "create_app", return_value=app),
            mock.patch("builtins.print") as print_mock,
        ):
            exit_code = webapp.main()
        self.assertEqual(exit_code, 1)
        output = "\n".join(str(call.args[0]) for call in print_mock.call_args_list if call.args)
        self.assertIn("权限不足", output)
        self.assertNotIn("Errno", output)
        self.assertNotIn("Permission denied", output)


class EventScheduleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.service = ConsoleService(
            port=DEFAULT_PORT,
            local_tz=timezone.utc,
            config_path=self.root / "kanshasai-subtitle-renderer.config.json",
            run_dir=self.root,
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_event_schedule_marks_upcoming_ongoing_and_ended(self) -> None:
        self.assertEqual(LIVE_EVENT_DURATION_SECONDS, 3337.967)
        self.service.local_tz = timezone(timedelta(hours=8))
        start = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
        duration = timedelta(seconds=LIVE_EVENT_DURATION_SECONDS)
        cases = [
            (start - timedelta(seconds=1), "upcoming", "未开始"),
            (start, "ongoing", "进行中"),
            (datetime(2026, 12, 26, 20, 0, tzinfo=timezone(timedelta(hours=8))), "ongoing", "进行中"),
            (start + duration - timedelta(seconds=1), "ongoing", "进行中"),
            (start + duration, "ended", "已结束"),
            (start + timedelta(days=1), "ended", "已结束"),
        ]
        with mock.patch.object(live_cache, "OFFICIAL_EVENTS", ("2026/12/26 21:00:00",)):
            for now, status, label in cases:
                with self.subTest(now=now):
                    data = self.service.event_schedule(now=now)
                    self.assertEqual(
                        data,
                        [
                            {
                                "text": "2026/12/26 20:00:00",
                                "start": "2026-12-26T12:00:00Z",
                                "status": status,
                                "label": label,
                            }
                        ],
                    )


class ConsoleServiceStatusTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache_root = self.root / "Cache-WindowsPlayer"
        self.cache_file = self.cache_root / "AAAA" / "BBBB" / "__data"
        for target, name, value in (
            (live_cache, "default_cache_root", self.cache_root),
            (live_cache, "is_target_cache", True),
            (service_module, "vrchat_running", False),
        ):
            patcher = mock.patch.object(target, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.service = self.new_service()

    def new_service(self) -> ConsoleService:
        return ConsoleService(config_path=self.root / "config.json", run_dir=self.root)

    def test_status_without_a_cache_is_ok(self) -> None:
        response = webapp.create_app(self.service).test_client().get("/api/status")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "ok": True,
                "config_revision": self.service.settings.revision,
                "vrchat_running": False,
                "live_cache": {"path": None, "label": "未找到"},
                "cache_location": {"mode": "auto", "path": None},
                "cache_location_error": None,
                "detected_cache_root": None,
                "console_url": f"http://127.0.0.1:{DEFAULT_PORT}/",
            },
        )

    def test_live_cache_state_comes_from_the_show_settings(self) -> None:
        self.cache_file.parent.mkdir(parents=True)
        self.cache_file.write_bytes(b"cache")
        path = str(self.cache_file.resolve())
        self.assertEqual(self.service.status()["live_cache"], {"path": path, "label": "未识别版本"})
        self.assertEqual(self.service.status()["detected_cache_root"], str(self.cache_root))
        for mode, label in (("official", "官方原版"), ("schedule", "已修补"), ("debug", "已修补")):
            with self.subTest(mode=mode):
                show = live_cache.InstalledShow(mode, None, None)
                with mock.patch.object(live_cache, "read_installed_show", return_value=show):
                    self.assertEqual(self.new_service().status()["live_cache"], {"path": path, "label": label})


class ConsoleServiceCacheLocationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cache_root = self.root / "Cache-WindowsPlayer"
        self.cache_file = self.cache_root / "AAAA" / "BBBB" / "__data"
        self.cache_file.parent.mkdir(parents=True)
        self.cache_file.write_bytes(b"cache")
        self.service = ConsoleService(
            port=DEFAULT_PORT,
            local_tz=timezone.utc,
            config_path=self.root / "kanshasai-subtitle-renderer.config.json",
            run_dir=self.root,
        )
        self.target_patch = mock.patch.object(
            live_cache, "is_target_cache", side_effect=lambda path: path.name == "__data"
        )
        self.target_patch.start()
        self.addCleanup(self.target_patch.stop)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_cache_directory_is_selected_and_used(self) -> None:
        result = self.service.set_cache_location(str(self.root))
        self.assertEqual(
            result,
            {"mode": "manual", "path": str(self.cache_root.resolve())},
        )
        self.assertEqual(self.service._find_live_cache(), self.cache_file.resolve())

    def test_direct_cache_data_file_and_clear(self) -> None:
        result = self.service.set_cache_location(str(self.cache_file))
        self.assertEqual(
            result,
            {"mode": "manual", "path": str(self.cache_file.resolve())},
        )
        self.assertEqual(self.service._find_live_cache(), self.cache_file.resolve())

        result = self.service.set_cache_location(None)
        self.assertEqual(result, {"mode": "auto", "path": None})
        self.assertEqual(self.service.cache_location(), {"mode": "auto", "path": None})

    def test_manual_cache_location_is_persisted_and_restored(self) -> None:
        result = self.service.set_cache_location(str(self.root))
        config_path = self.root / "kanshasai-subtitle-renderer.config.json"
        stored = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(stored["cache_path"], str(self.cache_root.resolve()))
        restored = ConsoleService(
            port=DEFAULT_PORT,
            local_tz=timezone.utc,
            config_path=config_path,
            run_dir=self.root,
        )
        self.assertEqual(restored.cache_location(), result)
        self.assertEqual(restored._find_live_cache(), self.cache_file.resolve())

    def test_clear_cache_location_persists_auto_detection(self) -> None:
        self.service.set_cache_location(str(self.cache_root))
        result = self.service.set_cache_location(None)
        self.assertEqual(result, {"mode": "auto", "path": None})
        config_path = self.root / "kanshasai-subtitle-renderer.config.json"
        stored = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertIsNone(stored["cache_path"])
        restored = ConsoleService(
            port=DEFAULT_PORT,
            local_tz=timezone.utc,
            config_path=config_path,
            run_dir=self.root,
        )
        self.assertEqual(restored.cache_location(), {"mode": "auto", "path": None})

    def test_invalid_persisted_cache_location_falls_back_to_auto(self) -> None:
        config_path = self.root / "kanshasai-subtitle-renderer.config.json"
        missing = str(self.root / "missing-cache")
        config_path.write_text(
            json.dumps({"language": "ja", "cache_path": missing}),
            encoding="utf-8",
        )
        service = ConsoleService(
            port=DEFAULT_PORT,
            local_tz=timezone.utc,
            config_path=config_path,
            run_dir=self.root,
        )
        self.assertEqual(service.cache_location(), {"mode": "auto", "path": None})
        self.assertIn("清空或重新填写有效路径", service.status()["cache_location_error"])
        config = service.get_config()["config"]
        self.assertEqual((config["cache_path"], config["language"]), (missing, "ja"))
        # 接口里的提示用页面的语言写。
        client = webapp.create_app(service).test_client()
        warning = client.get("/api/status").get_json()["cache_location_error"]
        self.assertIn("自動検出に切り替えました", warning)
        service.set_cache_location(None)
        self.assertIsNone(service.status()["cache_location_error"])

    def test_pick_cache_folder_uses_current_cache_as_initial_directory(self) -> None:
        self.service.set_cache_location(str(self.root))
        with mock.patch.object(service_module, "pick_folder", return_value=str(self.cache_root)) as picker:
            selected = self.service.pick_cache_folder(None)
        self.assertEqual(selected, str(self.cache_root))
        picker.assert_called_once_with(str(self.cache_root.resolve()))

    def test_pick_cache_folder_starts_at_cache_windows_player_root(self) -> None:
        with mock.patch.object(service_module, "pick_folder", return_value=None) as picker:
            selected = self.service.pick_cache_folder(str(self.cache_file))
        self.assertIsNone(selected)
        picker.assert_called_once_with(str(self.cache_root.resolve()))

    def test_pick_cache_folder_starts_at_parent_when_input_contains_cache_root(self) -> None:
        with mock.patch.object(service_module, "pick_folder", return_value=None) as picker:
            selected = self.service.pick_cache_folder(str(self.root))
        self.assertIsNone(selected)
        picker.assert_called_once_with(str(self.root.resolve()))

    def test_pick_cache_folder_wraps_picker_errors(self) -> None:
        with mock.patch.object(
            service_module,
            "pick_folder",
            side_effect=RuntimeError("无法打开文件夹选择窗口：boom"),
        ):
            with self.assertRaisesRegex(live_cache.ToolError, "无法打开文件夹选择窗口：boom"):
                self.service.pick_cache_folder()

    def test_config_json_is_read(self) -> None:
        config = self.root / "config.json"
        config.write_text(json.dumps({"cache_directory": str(self.cache_root)}), encoding="utf-8")
        result = self.service.set_cache_location(str(config))
        self.assertEqual(
            result,
            {"mode": "manual", "path": str(self.cache_root.resolve())},
        )
        self.assertEqual(self.service._find_live_cache(), self.cache_file.resolve())

    def test_config_directory_prefers_config_over_default_cache(self) -> None:
        data_dir = self.root / "VRChat"
        (data_dir / "Cache-WindowsPlayer" / "OLD" / "CACHE").mkdir(parents=True)
        (data_dir / "Cache-WindowsPlayer" / "OLD" / "CACHE" / "__data").write_bytes(b"old")
        (data_dir / "config.json").write_text(json.dumps({"cache_directory": str(self.cache_root)}), encoding="utf-8")
        result = self.service.set_cache_location(str(data_dir))
        self.assertEqual(
            result,
            {"mode": "manual", "path": str(self.cache_root.resolve())},
        )
        self.assertEqual(self.service._find_live_cache(), self.cache_file.resolve())

    def test_invalid_or_relative_path_is_rejected(self) -> None:
        with self.assertRaises(live_cache.ToolError):
            self.service.set_cache_location(str(self.root / "missing"))
        with self.assertRaises(live_cache.ToolError):
            self.service.set_cache_location("relative/cache")
        with self.assertRaises(live_cache.ToolError):
            self.service.set_cache_location(cast(Any, 123))
        loose = self.root / "loose" / "__data"
        loose.parent.mkdir()
        loose.write_bytes(b"loose")
        with self.assertRaises(live_cache.ToolError):
            self.service.set_cache_location(str(loose))
        self.assertEqual(self.service.cache_location(), {"mode": "auto", "path": None})


@unittest.skipUnless(HAS_FLASK, "需要 Flask")
class ConsoleServiceConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.config_path = self.root / "kanshasai-subtitle-renderer.config.json"
        self.service = self._make_service()
        self.app = webapp.create_app(self.service)
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()

    def _make_service(self) -> ConsoleService:
        return ConsoleService(
            port=DEFAULT_PORT,
            local_tz=timezone.utc,
            config_path=self.config_path,
            run_dir=self.root,
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_status_and_config_share_a_revision_that_follows_every_change(self) -> None:
        def revision() -> str:
            shown = self.service.status()["config_revision"]
            self.assertEqual(self.service.get_config()["revision"], shown)
            return shown

        first = revision()
        self.assertEqual(self.service.update_config({"language": "ja"})["revision"], revision())
        second = revision()
        self.assertNotEqual(first, second)
        (self.root / "Cache-WindowsPlayer").mkdir()
        self.service.set_cache_location(str(self.root))
        self.assertNotIn(revision(), (first, second))

    def test_config_defaults_and_persistence(self) -> None:
        payload = self.client.get("/api/config").get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["config"], settings.DEFAULT_CONFIG)
        self.assertEqual(payload["path"], str(self.config_path.resolve()))
        self.assertEqual(payload["cache_location"], {"mode": "auto", "path": None})

        response = self.client.post("/api/config", json={"language": "ja", "theme": "film", "unknown_key": "x"})
        self.assertEqual(response.status_code, 200)
        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved, {**settings.DEFAULT_CONFIG, "language": "ja", "theme": "film"})
        self.assertEqual(self._make_service().get_config()["config"], saved)

    def test_unreadable_config_is_kept_until_repaired_or_deleted(self) -> None:
        cache_root = self.root / "Cache-WindowsPlayer"
        cache_root.mkdir()
        repaired = json.dumps({"theme": "film", "cache_path": str(cache_root)})
        for content, theme, mode in ((repaired, "film", "manual"), (None, "default", "auto")):
            with self.subTest(content=content):
                self.config_path.write_text("{not json", encoding="utf-8")
                client = webapp.create_app(self._make_service()).test_client()
                response = client.post("/api/config", json={"language": "ja"})
                self.assertEqual(response.status_code, 400)
                self.assertIn("配置读取失败，这次修改没有保存。\n", response.get_json()["error"])
                self.assertEqual(self.config_path.read_text(encoding="utf-8"), "{not json")

                if content is None:
                    self.config_path.unlink()
                else:
                    self.config_path.write_text(content, encoding="utf-8")
                client.get("/")
                payload = client.post("/api/config", json={"language": "ja"}).get_json()
                self.assertIsNone(payload["load_error"])
                self.assertEqual(payload["cache_location"]["mode"], mode)
                saved = json.loads(self.config_path.read_text(encoding="utf-8"))
                self.assertEqual((saved["theme"], saved["language"]), (theme, "ja"))

    def test_cache_location_does_not_replace_unreadable_config(self) -> None:
        cache_root = self.root / "Cache-WindowsPlayer"
        cache_root.mkdir()
        self.config_path.write_text("{not json", encoding="utf-8")
        service = self._make_service()
        app = webapp.create_app(service)
        app.config.update(TESTING=True)
        client = app.test_client()

        response = client.post("/api/cache-location", json={"path": str(cache_root)})

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["cache_location"], {"mode": "manual", "path": str(cache_root.resolve())})
        self.assertIn("只在本次运行有效", payload["warning"])
        self.assertEqual(self.config_path.read_text(encoding="utf-8"), "{not json")
        backups = [
            path
            for path in self.root.iterdir()
            if path.name.startswith(".kanshasai-subtitle-renderer.config.json.invalid-")
        ]
        self.assertEqual(backups, [])
        config_payload = client.get("/api/config").get_json()
        self.assertIn("读取失败", config_payload["load_error"])
        self.assertIsNone(config_payload["config"]["cache_path"])

    def test_corrupt_config_falls_back_to_defaults(self) -> None:
        self.config_path.write_text("{not json", encoding="utf-8")
        service = self._make_service()
        payload = service.get_config()
        self.assertEqual(payload["config"], settings.DEFAULT_CONFIG)
        self.assertIn("读取失败", payload["load_error"])
        app = webapp.create_app(service)
        app.config.update(TESTING=True)
        response = app.test_client().get("/api/config")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])

    def test_config_save_failure_is_reported_without_crashing(self) -> None:
        blocked = self.root / "blocked"
        blocked.write_text("not a directory", encoding="utf-8")
        service = ConsoleService(
            port=DEFAULT_PORT,
            local_tz=timezone.utc,
            config_path=blocked / "kanshasai-subtitle-renderer.config.json",
            run_dir=self.root,
        )
        app = webapp.create_app(service)
        app.config.update(TESTING=True)
        client = app.test_client()
        response = client.post("/api/config", json={"language": "ja"})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.get_json()["ok"])
        self.assertIn("配置保存失败", response.get_json()["error"])
        self.assertIn("配置保存失败", service.settings_error or "")
        response = client.get("/api/config")
        self.assertEqual(response.status_code, 200)
        self.assertIn("配置保存失败", response.get_json()["save_error"])
        self.assertIsNone(response.get_json()["config"]["language"])

    def test_a_failed_save_can_be_tried_again(self) -> None:
        with mock.patch("kanshasai_subtitle_renderer.settings.os.replace", side_effect=PermissionError()):
            self.assertEqual(self.client.post("/api/config", json={"language": "ja"}).status_code, 400)
        self.assertFalse(self.config_path.exists())
        response = self.client.post("/api/config", json={"language": "ja"})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.get_json()["save_error"])
        self.assertTrue(self.config_path.is_file())

    def test_invalid_preference_is_refused_and_nothing_is_saved(self) -> None:
        response = self.client.post("/api/config", json={"language": "ja", "color_scheme": "dark", "theme": "film"})
        self.assertEqual(response.status_code, 200)
        before = self.config_path.read_bytes()
        for change in (
            {"language": "fr"},
            {"color_scheme": "x"},
            {"theme": "bogus"},
            {"language": ["ja"]},
            {"theme": ["film"]},
            {"language": ""},
            {"color_scheme": False},
            {"theme": False},
            {"theme": ""},
            {"theme": "film ", "language": "en"},
            {"language": "en", "color_scheme": "x", "theme": "bogus"},
            {"language": "fr", "cache_path": None},
            {"theme": "bogus", "cache_path": None},
        ):
            with self.subTest(change=change):
                response = self.client.post("/api/config", json=change)
                self.assertEqual(response.status_code, 400)
                self.assertIn("この変更は保存されませんでした。\n", response.get_json()["error"])
                self.assertEqual(self.config_path.read_bytes(), before)
        payload = self.client.get("/api/config").get_json()
        self.assertEqual(
            (payload["config"]["language"], payload["config"]["color_scheme"], payload["config"]["theme"]),
            ("ja", "dark", "film"),
        )
        self.assertIsNone(payload["save_error"])

        response = self.client.post("/api/config", json={"language": None, "theme": None, "unknown_key": "x"})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.get_json()["config"]["language"])
        self.assertEqual(response.get_json()["config"]["theme"], "default")
        self.assertEqual(response.get_json()["config"]["color_scheme"], "dark")

    def test_config_api_can_persist_manual_cache_location(self) -> None:
        cache_root = self.root / "Cache-WindowsPlayer"
        cache_file = cache_root / "AAAA" / "BBBB" / "__data"
        cache_file.parent.mkdir(parents=True)
        cache_file.write_bytes(b"cache")
        with mock.patch.object(live_cache, "is_target_cache", side_effect=lambda path: path.name == "__data"):
            response = self.client.post("/api/config", json={"cache_path": str(self.root)})
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["cache_location"], {"mode": "manual", "path": str(cache_root.resolve())})
        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["cache_path"], str(cache_root.resolve()))


class PackageEntryTest(unittest.TestCase):
    def test_uv_is_the_only_source_entry(self) -> None:
        self.assertTrue((PACKAGE_ROOT / "pyproject.toml").is_file())
        self.assertTrue((PACKAGE_ROOT / "uv.lock").is_file())
        self.assertFalse((PACKAGE_ROOT / "requirements.txt").exists())
        readme = (PACKAGE_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("uv run python -m kanshasai_subtitle_renderer", readme)


if __name__ == "__main__":
    unittest.main()
