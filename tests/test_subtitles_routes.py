import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import Any, Optional
from unittest import mock

from flask import Flask
from flask.testing import FlaskClient

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer.service import ConsoleService  # noqa: E402
from kanshasai_subtitle_renderer.subtitles import SubtitleState, create_subtitle_blueprint, renderer, routes  # noqa: E402
from kanshasai_subtitle_renderer.subtitles.packs import MAX_PACKS  # noqa: E402
from kanshasai_subtitle_renderer.subtitles.system_font import SystemFont  # noqa: E402
from kanshasai_subtitle_renderer.webapp import create_app  # noqa: E402

SCRIPT = """[Script Info]
PlayResX: 1280
PlayResY: 720
[V4+ Styles]
Style: CN,Example
Style: JP,Example
[Events]
Dialogue: 0,0:30:00.00,0:30:02.00,CN,,0,0,0,,甲
Dialogue: 0,0:30:01.00,0:30:03.00,JP,,0,0,0,,乙
"""
CLOCK = {"state": "running", "position": 10.5, "duration": 3337.967, "in_world": True}


class SubtitleRoutesTest(unittest.TestCase):
    system_font: Optional[SystemFont] = None

    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run_dir = Path(temp.name)
        self.service = ConsoleService(run_dir=self.run_dir, config_path=self.run_dir / "config.json")

    def state(self) -> SubtitleState:
        """返回演出进度固定的字幕状态，避免读取这台电脑上真实的 VRChat 日志和字体。"""
        state = SubtitleState(self.service)
        state.clock = mock.Mock(describe=lambda: dict(CLOCK))
        state.system_font = self.system_font
        return state

    def client(self) -> FlaskClient:
        app = Flask(__name__)
        app.register_blueprint(create_subtitle_blueprint(self.state()))
        return app.test_client()

    def console_client(self) -> FlaskClient:
        return create_app(self.service, subtitle_state=self.state()).test_client()

    def write_file(self, name: str, text: str = SCRIPT) -> None:
        folder = self.run_dir / "subtitles"
        folder.mkdir(exist_ok=True)
        # Windows 写文本时会把换行改成 \r\n，而这里要逐字节比较。
        (folder / name).write_bytes(text.encode("utf-8"))

    def selection(self, client: FlaskClient) -> Optional[dict[str, Any]]:
        return self.choice(client.get("/api/subtitles/clock").get_json())

    def choice(self, answer: dict[str, Any]) -> Optional[dict[str, Any]]:
        """取出回答里的当前选择，去掉其中的版本。"""
        selection = answer["selection"]
        if selection is not None:
            self.assertRegex(selection.pop("version"), r"\A[0-9a-f]{8}\Z")
        return selection

    def write_pack(self, name: str, **changes: Any) -> Path:
        folder = self.run_dir / "subtitles" / name
        folder.mkdir(parents=True)
        (folder / "show.ass").write_bytes(SCRIPT.encode("utf-8"))
        manifest = {"title": "示例", "language": "zh-CN", "file": "show.ass", **changes}
        (folder / "subtitles.json").write_text(json.dumps(manifest), encoding="utf-8")
        return folder

    def test_no_packs(self) -> None:
        response = self.client().get("/api/subtitles")
        self.assertEqual(
            (response.status_code, response.get_json()),
            (
                200,
                {
                    "ok": True,
                    "packs": [],
                    "skipped": 0,
                    "upload": {
                        "suffixes": [".ass", ".ssa", ".srt", ".vtt", ".ttf", ".otf", ".ttc", ".woff2", ".zip"],
                        "names": ["subtitles.json"],
                        "max_bytes": 512 * 1024 * 1024,
                        "max_files": 1000,
                    },
                    "renderer": "missing",
                    "system_font": None,
                    "selection": None,
                },
            ),
        )

    def test_the_system_font_is_the_only_file_of_its_route(self) -> None:
        url = "/api/subtitles/system-font"
        self.assertEqual(self.client().get(url).status_code, 404)
        path = self.run_dir / "msyh.TTC"
        path.write_bytes(b"font")
        self.system_font = SystemFont("Microsoft YaHei UI", path)
        client = self.console_client()
        self.assertEqual(
            client.get("/api/subtitles").get_json()["system_font"], {"name": "Microsoft YaHei UI", "url": url}
        )
        for query in ("", "?path=config.json&name=Arial"):
            response = client.get(url + query)
            self.assertEqual((response.data, response.headers["Content-Type"]), (b"font", "font/collection"))
        self.assertEqual(client.get(url + "/config.json").status_code, 404)

    def test_a_system_font_that_cannot_be_read_is_not_offered(self) -> None:
        self.system_font = SystemFont("Microsoft YaHei UI", self.run_dir / "missing.ttc")
        client = self.console_client()
        self.assertIsNone(client.get("/api/subtitles").get_json()["system_font"])
        response = client.get("/api/subtitles/system-font")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json(), {"ok": False, "error": "找不到电脑的默认字体。"})

    def test_every_format_is_served_as_ass(self) -> None:
        self.write_file("a.srt", "1\n00:30:00,000 --> 00:30:02,000\n甲\n")
        self.write_file("b.vtt", "WEBVTT\n\n30:00.000 --> 30:02.000\n乙\n")
        client = self.client()
        packs = client.get("/api/subtitles").get_json()["packs"]
        self.assertEqual([pack["format"] for pack in packs], ["srt", "vtt"])
        for pack, text in zip(packs, "甲乙"):
            self.assertEqual(pack["track"]["play_res"], [1920, 1080])
            self.assertIn(
                f"Dialogue: 0,0:30:00.00,0:30:02.00,Default,,0,0,0,,{text}", client.get(pack["track"]["url"]).text
            )

    def test_list_track_and_font(self) -> None:
        folder = self.write_pack("双语 #1", fonts=["a.ttf"], styles={"zh-CN": ["CN"], "ja": ["JP"]}, time_base=1792.36)
        (folder / "a.ttf").write_bytes(b"font")
        self.write_file("broken.ass", "text")
        client = self.client()
        with self.assertLogs("kanshasai_subtitle_renderer.subtitles.state", "WARNING") as logs:
            broken, pack = client.get("/api/subtitles").get_json()["packs"]
            client.get("/api/subtitles")
        self.assertEqual((broken["id"], broken["ok"]), ("broken.ass", False))
        # 原因只在命令窗口里写一次。
        self.assertEqual(len(logs.output), 1)
        self.assertIn(broken["error"], logs.output[0])
        track, fonts = pack.pop("track"), pack.pop("fonts")
        self.assertEqual(
            pack,
            {
                "id": "双语 #1",
                "ok": True,
                "title": "示例",
                "file": "show.ass",
                "languages": ["zh-CN", "ja"],
                "author": None,
                "license": None,
                "format": "ass",
                "time_base": 1792.36,
            },
        )
        url = track.pop("url")
        self.assertEqual(
            track,
            {"play_res": [1280, 720], "styles": ["CN", "JP"], "events": 2, "first_time": 1800.0, "last_time": 1803.0},
        )
        response = client.get(url)
        self.assertEqual(response.data, SCRIPT.encode("utf-8"))
        self.assertEqual(response.headers["Content-Type"], "text/x-ssa; charset=utf-8")
        self.assertNotIn("甲".encode(), client.get(url + "?language=ja").data)
        self.assertEqual((fonts[0]["name"], fonts[0]["size"]), ("a.ttf", 4))
        response = client.get(fonts[0]["url"])
        self.assertEqual((response.data, response.headers["Content-Type"]), (b"font", "font/ttf"))

    def test_unknown_targets_give_json_errors(self) -> None:
        self.write_pack("pack")
        (self.run_dir / "show.ass").write_text(SCRIPT, encoding="utf-8")
        client = self.client()
        for path in ("missing/track", "../track", "%2e%2e/track", "..%5Cpack/track", "PACK/track", "pack/fonts/0"):
            with self.subTest(path=path):
                response = client.get("/api/subtitles/packs/" + path)
                self.assertEqual(response.status_code, 404)
        for path in ("missing/track", "pack/fonts/0", "pack/track?language=en"):
            with self.subTest(path=path):
                payload = client.get("/api/subtitles/packs/" + path).get_json()
                self.assertIs(payload["ok"], False)
                self.assertTrue(payload["error"])

    def test_choice_does_not_overwrite_an_unreadable_config(self) -> None:
        self.write_file("live.ass")
        config_path = self.run_dir / "config.json"
        config_path.write_text("{not json", encoding="utf-8")
        self.service = ConsoleService(run_dir=self.run_dir, config_path=config_path)
        client = self.console_client()
        response = client.post("/api/subtitles/selection", json={"pack": None})
        self.assertEqual(response.status_code, 400)
        self.assertIn("配置读取失败，这次修改没有保存。", response.get_json()["error"])
        self.assertEqual(config_path.read_text(encoding="utf-8"), "{not json")

    def test_pack_count_is_limited(self) -> None:
        for index in range(MAX_PACKS + 2):
            (self.run_dir / "subtitles" / f"p{index:03}").mkdir(parents=True)
        payload = self.client().get("/api/subtitles").get_json()
        self.assertEqual((len(payload["packs"]), payload["skipped"]), (MAX_PACKS, 2))

    def test_a_plain_file_is_shown_without_any_setting(self) -> None:
        client = self.client()
        self.assertIsNone(self.selection(client))
        self.write_file("字幕.ass")
        answer = client.get("/api/subtitles").get_json()
        self.assertEqual((answer["packs"][0]["title"], answer["packs"][0]["languages"]), ("字幕", []))
        self.assertEqual(self.choice(answer), {"pack": "字幕.ass", "language": None})
        self.assertEqual(client.get(answer["packs"][0]["track"]["url"]).data, SCRIPT.encode("utf-8"))

    def test_an_unusable_or_missing_choice_falls_back_to_the_first_usable_pack(self) -> None:
        self.write_file("a.ass", "text")
        self.write_file("b.ass")
        self.write_file("c.ass")
        client = self.client()
        self.assertEqual(self.selection(client), {"pack": "b.ass", "language": None})
        client.post("/api/subtitles/selection", json={"pack": "c.ass"})
        self.assertEqual(self.selection(client), {"pack": "c.ass", "language": None})
        (self.run_dir / "subtitles" / "c.ass").unlink()
        self.assertEqual(self.selection(client), {"pack": "b.ass", "language": None})

    def test_the_version_follows_the_files_of_the_pack(self) -> None:
        def version() -> str:
            return client.get("/api/subtitles/clock").get_json()["selection"]["version"]

        folder = self.write_pack("pack")
        client = self.client()
        versions = [version()]
        self.assertEqual(version(), versions[0])
        (folder / "show.ass").write_text(SCRIPT + "\n", encoding="utf-8")
        versions.append(version())
        manifest = {"title": "示例", "language": "zh-CN", "file": "show.ass", "time_base": 5}
        (folder / "subtitles.json").write_text(json.dumps(manifest), encoding="utf-8")
        versions.append(version())
        self.assertEqual(len(set(versions)), 3)

    def test_another_pack_does_not_inherit_the_language(self) -> None:
        styles = {"zh-CN": ["CN"], "ja": ["JP"]}
        self.write_pack("a", styles=styles)
        folder = self.write_pack("b", styles=styles)
        client = self.client()
        client.post("/api/subtitles/selection", json={"pack": "b", "language": "ja"})
        (folder / "subtitles.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.selection(client), {"pack": "a", "language": None})

    def test_only_listed_packs_can_be_opened(self) -> None:
        for index in range(MAX_PACKS + 1):
            self.write_file(f"p{index:03}.ass")
        client = self.client()
        for index, status in ((MAX_PACKS - 1, 200), (MAX_PACKS, 404)):
            response = client.get(f"/api/subtitles/packs/p{index:03}.ass/track")
            self.assertEqual(response.status_code, status)

    def test_long_names_are_reported_once_each(self) -> None:
        for end in "ab":
            self.write_file("x" * 60 + end + ".ass", "text")
        client = self.client()
        with self.assertLogs("kanshasai_subtitle_renderer.subtitles.state", "WARNING") as logs:
            client.get("/api/subtitles")
            client.get("/api/subtitles")
        self.assertEqual(len(logs.output), 2)

    def test_subtitles_stay_off_after_a_restart(self) -> None:
        self.write_file("a.ass")
        self.client().post("/api/subtitles/selection", json={"pack": None})
        self.service = ConsoleService(run_dir=self.run_dir, config_path=self.run_dir / "config.json")
        self.assertIsNone(self.selection(self.client()))

    def test_active_needs_the_renderer_and_a_pack(self) -> None:
        state = self.state()
        self.write_file("a.ass")
        for renderer_state, active in (("missing", False), ("damaged", False), ("ready", True)):
            with mock.patch.object(state.renderer, "state", return_value=renderer_state):
                self.assertIs(state.active(), active)
        with mock.patch.object(state.renderer, "state", return_value="ready"):
            state.select(None, None)
            self.assertIs(state.active(), False)

    def test_clock_is_read_only(self) -> None:
        client = self.client()
        self.assertEqual(client.get("/api/subtitles/clock").get_json(), {"ok": True, "clock": CLOCK, "selection": None})
        self.assertEqual(client.post("/api/subtitles/clock", json={"offset": 1}).status_code, 405)

    def test_the_choice_is_saved_and_every_page_sees_it(self) -> None:
        self.write_pack("双语", styles={"zh-CN": ["CN"], "ja": ["JP"]})
        chosen = {"pack": "双语", "language": "ja"}
        response = self.client().post("/api/subtitles/selection", json=chosen)
        self.assertEqual(self.choice(response.get_json()), chosen)
        self.service = ConsoleService(run_dir=self.run_dir, config_path=self.run_dir / "config.json")
        client = self.client()
        for path in ("/api/subtitles", "/api/subtitles/clock"):
            self.assertEqual(self.choice(client.get(path).get_json()), chosen)
        for payload in ({"pack": "双语"}, {"pack": "双语", "language": None}):
            answer = client.post("/api/subtitles/selection", json=payload).get_json()
            self.assertEqual(self.choice(answer), {"pack": "双语", "language": None})
        answer = client.post("/api/subtitles/selection", json={"pack": None, "language": "ja"}).get_json()
        self.assertIsNone(answer["selection"])
        self.assertIsNone(client.get("/api/subtitles/clock").get_json()["selection"])

    def test_invalid_choices_change_nothing(self) -> None:
        self.write_pack("pack")
        client = self.client()
        client.post("/api/subtitles/selection", json={"pack": "pack"})
        for payload, status in (
            ([], 400),
            ({}, 400),
            ({"language": "ja"}, 400),
            ({"pack": "pack", "offset": 1}, 400),
            ({"pack": "missing"}, 404),
            ({"pack": "../pack"}, 404),
            ({"pack": ["pack"]}, 404),
            ({"pack": "pack", "language": "en"}, 404),
        ):
            with self.subTest(payload=payload):
                response = client.post("/api/subtitles/selection", json=payload)
                self.assertEqual((response.status_code, response.get_json()["ok"]), (status, False))
        self.assertEqual(self.selection(client), {"pack": "pack", "language": None})

    def test_renderer_files_are_served_only_when_all_of_them_are_intact(self) -> None:
        contents = {"jassub.js": b"script", "wasm/a.wasm": b"\0asm"}
        specs = [(name, len(data), hashlib.sha256(data).hexdigest()) for name, data in contents.items()]
        folder = self.run_dir / "subtitle-renderer"
        with mock.patch.object(renderer, "RENDERER_SPECS", specs):
            client = self.console_client()

            def state() -> str:
                return client.get("/api/subtitles").get_json()["renderer"]

            self.assertEqual(state(), "missing")
            (folder / "wasm").mkdir(parents=True)
            (folder / "jassub.js").write_bytes(contents["jassub.js"])
            self.assertEqual(state(), "damaged")
            for changed in (b"\0asn", b"\0asm!"):
                (folder / "wasm" / "a.wasm").write_bytes(changed)
                self.assertEqual(state(), "damaged")
                self.assertEqual(client.get("/api/subtitles/renderer/jassub.js").status_code, 404)
            (folder / "wasm" / "a.wasm").write_bytes(contents["wasm/a.wasm"])
            self.assertEqual(state(), "ready")
            (folder / "README.txt").write_bytes(b"text")
            types = {"jassub.js": "text/javascript; charset=utf-8", "wasm/a.wasm": "application/wasm"}
            for name, data in contents.items():
                response = client.get("/api/subtitles/renderer/" + name)
                self.assertEqual((response.data, response.headers["Content-Type"]), (data, types[name]))
                self.assertIn("'wasm-unsafe-eval'", response.headers["Content-Security-Policy"])
            for name in ("README.txt", "../config.json", "wasm", "wasm/../jassub.js"):
                self.assertEqual(client.get("/api/subtitles/renderer/" + name).status_code, 404)

    def test_subtitle_page(self) -> None:
        client = self.console_client()
        response = client.get("/subtitles")
        self.assertEqual((response.status_code, response.headers["Cache-Control"]), (200, "no-store"))
        policy = response.headers["Content-Security-Policy"]
        self.assertIn("script-src 'self' 'wasm-unsafe-eval';", policy)
        self.assertNotIn("'wasm-unsafe-eval'", client.get("/").headers["Content-Security-Policy"])
        self.assertNotIn("data-transparent", response.text)
        self.assertIn("data-off", response.text)
        self.assertIn('data-missing="缺少字幕组件"', response.text)
        # 再次启动控制台时，按这个名称查找已打开的窗口。
        for title in ("感谢祭字幕渲染器！", "感謝祭字幕渲染器！", "Kanshasai Subtitle Renderer"):
            self.assertNotIn(title, response.text.partition("</title>")[0])
        overlay = client.get("/subtitles", headers={"User-Agent": "Edge Kanshasai-Subtitle-Renderer-Overlay"})
        for page in (overlay.text, client.get("/subtitles?transparent=1").text):
            self.assertIn("data-transparent", page)
            self.assertIn("data-error", page)
            self.assertNotIn("data-off", page)
            self.assertNotIn("data-missing", page)

    def test_console_protections_apply(self) -> None:
        self.write_pack("pack")
        client = self.console_client()
        for path in ("/api/subtitles", "/api/subtitles/packs/pack/track", "/api/subtitles/clock"):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
                self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
                self.assertEqual(client.get(path, headers={"Host": "evil.example"}).status_code, 400)
        response = client.post(
            "/api/subtitles/selection", json={"pack": None}, headers={"Origin": "http://evil.example"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertIsNotNone(self.selection(client))

    def import_file(self, client: FlaskClient, payload: object, **headers: str) -> tuple[int, dict[str, Any]]:
        response = client.post("/api/subtitles/import", json=payload, headers=headers)
        return response.status_code, response.get_json()

    def test_import_copies_the_file_and_lists_it(self) -> None:
        path = self.run_dir / "live.ass"
        path.write_text(SCRIPT, encoding="utf-8")
        client = self.console_client()
        self.assertEqual(
            self.import_file(client, {"path": str(path)}, Origin="http://localhost"),
            (200, {"ok": True, "imported": ["live.ass"]}),
        )
        self.assertEqual([pack["id"] for pack in client.get("/api/subtitles").get_json()["packs"]], ["live.ass"])

    def test_import_has_the_same_protections_as_other_changes(self) -> None:
        path = self.run_dir / "live.ass"
        path.write_text(SCRIPT, encoding="utf-8")
        client = self.console_client()
        for headers, status in (({"Origin": "http://evil.example"}, 403), ({"Host": "evil.example"}, 400)):
            self.assertEqual(self.import_file(client, {"path": str(path)}, **headers)[0], status)
        self.assertEqual(client.get("/api/subtitles/import").status_code, 405)
        # 别的网站不用询问就能提交的表单，不是 JSON。
        response = client.post("/api/subtitles/import", data=json.dumps({"path": str(path)}), content_type="text/plain")
        self.assertEqual(response.status_code, 400)
        self.assertFalse((self.run_dir / "subtitles").exists())

    def test_import_opens_the_chosen_window(self) -> None:
        path = self.run_dir / "live.ass"
        path.write_text(SCRIPT, encoding="utf-8")
        client = self.console_client()
        other = self.run_dir / "other.srt"
        other.write_text("1\n00:30:00,000 --> 00:30:02,000\n甲\n", encoding="utf-8")
        with mock.patch.object(routes, "pick_files", return_value=[str(path), str(other)]) as picker:
            answer = self.import_file(client, {"path": None, "browse": "file"})
        self.assertEqual(answer, (200, {"ok": True, "imported": ["live.ass", "other.srt"]}))
        picker.assert_called_once_with(
            "选择字幕文件", "字幕、字体和压缩包|*.ass;*.ssa;*.srt;*.vtt;*.ttf;*.otf;*.ttc;*.woff2;*.zip", None
        )
        with mock.patch.object(routes, "pick_files", return_value=[]):
            answer = self.import_file(client, {"path": None, "browse": "file"})
        self.assertEqual(answer, (200, {"ok": True, "cancelled": True}))
        with mock.patch.object(routes, "pick_folder", return_value=None) as picker:
            answer = self.import_file(client, {"path": "D:/x", "browse": "folder"})
        self.assertEqual(answer, (200, {"ok": True, "cancelled": True}))
        picker.assert_called_once_with("D:/x", "选择放着字幕的文件夹")

    def test_import_opens_no_window_from_the_overlay(self) -> None:
        client = self.console_client()
        with mock.patch.object(routes, "pick_files") as picker:
            status, answer = self.import_file(
                client, {"path": None, "browse": "file"}, **{"User-Agent": "Edge Kanshasai-Subtitle-Renderer-Overlay"}
            )
        self.assertEqual((status, answer["ok"]), (400, False))
        picker.assert_not_called()

    def test_a_failed_import_says_why_only_in_the_command_window(self) -> None:
        self.service.settings.update({"language": "en"})
        client = self.console_client()
        shown = (
            "The reason is shown in the console's command window.\n"
            "Check the path and “Subtitle file requirements”, then try again."
        )
        with self.assertLogs("kanshasai_subtitle_renderer.subtitles", "WARNING") as logs:
            self.assertEqual(
                self.import_file(client, {"path": str(self.run_dir / "missing.ass")}),
                (400, {"ok": False, "error": shown}),
            )
            with mock.patch.object(routes, "pick_folder", side_effect=RuntimeError("无法打开选择窗口：boom")):
                answer = self.import_file(client, {"path": None, "browse": "folder"})
            self.assertEqual(answer, (400, {"ok": False, "error": shown}))
        self.assertIn("找不到文件", logs.output[0])
        self.assertIn("boom", logs.output[1])

    def test_invalid_import_requests(self) -> None:
        client = self.console_client()
        for payload in (
            [],
            {},
            {"path": None},
            {"path": 1},
            {"path": "D:/x", "browse": True},
            {"path": 1, "browse": "file"},
            {"paths": []},
            {"paths": "D:/x"},
            {"paths": ["D:/x", 1]},
        ):
            with self.subTest(payload=payload):
                self.assertEqual(self.import_file(client, payload)[0], 400)

    def test_the_list_keeps_the_file_name_with_its_extension(self) -> None:
        self.write_file("Festival-CN.ass")
        self.write_pack("with-manifest")
        plain = self.run_dir / "subtitles" / "plain"
        plain.mkdir()
        (plain / "Festival-JP.srt").write_text("1\n00:30:00,000 --> 00:30:02,000\n甲\n", encoding="utf-8")
        packs = self.client().get("/api/subtitles").get_json()["packs"]
        self.assertEqual(
            [(pack["id"], pack["title"], pack["file"]) for pack in packs],
            [
                ("Festival-CN.ass", "Festival-CN", "Festival-CN.ass"),
                ("plain", "plain", "Festival-JP.srt"),
                ("with-manifest", "示例", "show.ass"),
            ],
        )

    def test_import_takes_several_paths(self) -> None:
        for name in ("a.ass", "b.ass"):
            (self.run_dir / name).write_text(SCRIPT, encoding="utf-8")
        with zipfile.ZipFile(self.run_dir / "zipped.zip", "w") as archive:
            archive.writestr("zipped/show.ass", SCRIPT)
            archive.writestr("zipped/title.ttf", "font")
        paths = [str(self.run_dir / name) for name in ("b.ass", "zipped.zip", "a.ass")]
        client = self.console_client()
        self.assertEqual(
            self.import_file(client, {"paths": paths}), (200, {"ok": True, "imported": ["a.ass", "b.ass", "zipped"]})
        )
        packs = client.get("/api/subtitles").get_json()["packs"]
        self.assertEqual([pack["file"] for pack in packs], ["a.ass", "b.ass", "show.ass"])
        self.assertEqual([font["name"] for font in packs[2]["fonts"]], ["title.ttf"])

    def upload(self, client: FlaskClient, files: dict[str, bytes], **headers: str) -> tuple[int, dict[str, Any]]:
        data = {"files": [(io.BytesIO(content), name) for name, content in files.items()]}
        response = client.post("/api/subtitles/upload", data=data, content_type="multipart/form-data", headers=headers)
        return response.status_code, response.get_json()

    def test_upload_keeps_the_folders_of_the_files(self) -> None:
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as packed:
            packed.writestr("show.ass", SCRIPT)
        manifest = json.dumps({"title": "示例", "file": "show.ass", "fonts": ["a.ttf"]}).encode()
        files = {
            "字幕组/subtitles.json": manifest,
            "字幕组/show.ass": SCRIPT.encode(),
            "字幕组/a.ttf": b"font",
            "字幕组/更多/other.ass": SCRIPT.encode(),
            "Festival-CN.ass": SCRIPT.encode(),
            "zipped.zip": archive.getvalue(),
        }
        client = self.console_client()
        # 转发来的请求不带 Origin、Referer 和 Cookie。
        self.assertEqual(
            self.upload(client, files, **{"User-Agent": "forwarder"}),
            (200, {"ok": True, "imported": ["Festival-CN.ass", "zipped", "字幕组"]}),
        )
        packs = client.get("/api/subtitles").get_json()["packs"]
        self.assertEqual([(pack["id"], pack["file"]) for pack in packs][2], ("字幕组", "show.ass"))
        root = self.run_dir / "subtitles"
        self.assertEqual(
            sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()),
            ["Festival-CN.ass", "zipped/show.ass", "字幕组/a.ttf", "字幕组/show.ass", "字幕组/subtitles.json"],
        )

    def test_upload_has_the_same_protections_as_other_changes(self) -> None:
        client = self.console_client()
        files = {"live.ass": SCRIPT.encode()}
        for headers, status in (({"Origin": "http://evil.example"}, 403), ({"Host": "evil.example"}, 400)):
            self.assertEqual(self.upload(client, files, **headers)[0], status)
        self.assertEqual(client.get("/api/subtitles/upload").status_code, 405)
        self.assertFalse((self.run_dir / "subtitles").exists())
        self.assertEqual(
            self.upload(client, files, Origin="http://localhost"), (200, {"ok": True, "imported": ["live.ass"]})
        )

    def assert_upload_refused(self, answer: tuple[int, dict[str, Any]], status: int = 400) -> None:
        self.assertEqual((answer[0], answer[1]["ok"]), (status, False))
        self.assertIn("具体原因", answer[1]["error"])
        root = self.run_dir / "subtitles"
        self.assertEqual(list(root.iterdir()) if root.exists() else [], [])

    def test_upload_cannot_write_outside_the_subtitles_folder(self) -> None:
        client = self.console_client()
        for name in ("../evil.ass", "/evil.ass", "a/../../evil.ass", "C:/evil.ass", "a//evil.ass", ""):
            with self.subTest(name=name), self.assertLogs("kanshasai_subtitle_renderer.subtitles", "WARNING"):
                self.assert_upload_refused(self.upload(client, {"live.ass": SCRIPT.encode(), name: SCRIPT.encode()}))
            self.assertEqual(list(self.run_dir.rglob("evil.ass")), [])

    def test_uploads_over_the_limits_are_refused(self) -> None:
        client = self.console_client()
        files = {name: SCRIPT.encode() for name in ("a.ass", "b.ass", "c.ass")}
        for name, value in (("MAX_IMPORT_BYTES", 300), ("MAX_IMPORT_FILES", 2)):
            with (
                self.subTest(limit=name),
                mock.patch.object(routes, name, value),
                self.assertLogs("kanshasai_subtitle_renderer.subtitles", "WARNING") as logs,
            ):
                self.assert_upload_refused(self.upload(client, files), 413)
                self.assertIn("上传的内容太多", logs.output[0])
        # 没有写明长度的正文，读到上限为止。
        body = b"--x\r\nContent-Disposition: form-data; name=files; filename=a.ass\r\n\r\n" + b"a" * 1000
        with (
            mock.patch.object(routes, "MAX_IMPORT_BYTES", 300),
            self.assertLogs("kanshasai_subtitle_renderer.subtitles", "WARNING"),
        ):
            response = client.post(
                "/api/subtitles/upload",
                input_stream=io.BytesIO(body),
                content_type="multipart/form-data; boundary=x",
                environ_overrides={"wsgi.input_terminated": True},
            )
        self.assert_upload_refused((response.status_code, response.get_json()), 413)

    def test_uploads_that_are_not_files_are_refused(self) -> None:
        client = self.console_client()
        for data, content_type in (
            ({"path": "D:/x"}, "multipart/form-data"),
            (json.dumps({"path": "D:/x"}), "application/json"),
            (b"broken", "multipart/form-data"),
        ):
            with self.subTest(content_type=content_type, data=data):
                with self.assertLogs("kanshasai_subtitle_renderer.subtitles", "WARNING"):
                    response = client.post("/api/subtitles/upload", data=data, content_type=content_type)
                self.assert_upload_refused((response.status_code, response.get_json()))

    def test_the_subtitles_folder_is_opened_on_the_desktop(self) -> None:
        client = self.console_client()
        with mock.patch.object(routes, "open_folder") as opener:
            # 转发来的请求不带 Origin、Referer 和 Cookie，也没有正文。
            response = client.post("/api/subtitles/open-folder", headers={"User-Agent": "forwarder"})
            self.assertEqual((response.status_code, response.get_json()), (200, {"ok": True}))
            opener.assert_called_once_with(self.run_dir / "subtitles")
            self.assertTrue((self.run_dir / "subtitles").is_dir())
            opener.reset_mock()
            for headers, status in (
                ({"User-Agent": "Edge Kanshasai-Subtitle-Renderer-Overlay"}, 400),
                ({"Origin": "http://evil.example"}, 403),
                ({"Host": "evil.example"}, 400),
            ):
                response = client.post("/api/subtitles/open-folder", headers=headers)
                self.assertEqual((response.status_code, response.get_json()["ok"]), (status, False))
            self.assertEqual(client.get("/api/subtitles/open-folder").status_code, 405)
            opener.assert_not_called()

    def test_a_folder_that_cannot_be_opened_gives_a_json_error(self) -> None:
        client = self.console_client()
        with (
            mock.patch.object(routes, "open_folder", side_effect=PermissionError(13, "denied")),
            self.assertLogs("kanshasai_subtitle_renderer.webapp", "ERROR"),
        ):
            response = client.post("/api/subtitles/open-folder")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json()["ok"], False)
        self.assertIn("权限不足", response.get_json()["error"])

    def test_import_buttons_are_hidden_in_the_overlay(self) -> None:
        client = self.console_client()
        # “字幕”一栏的元素带 overlay 属性时不显示导入的按钮，只留输入框。
        for user_agent, overlay in (("Mozilla/5.0", 0), ("Edge Kanshasai-Subtitle-Renderer-Overlay", 1)):
            text = client.get("/", headers={"User-Agent": user_agent}).text
            self.assertEqual(text.count(" no-status overlay>"), overlay)
            self.assertEqual(text.count("<kanshasai-subtitle-renderer-panel "), 1)

    def test_the_manifest_example_on_the_page_works(self) -> None:
        text = self.console_client().get("/static/panel/panel.js").text
        example = re.search(r"""el\("code", "", '(\{.*?\})'\)""", text)
        fonts = re.search(r"""el\("code", "", '("fonts".*?)'\)""", text)
        assert example is not None and fonts is not None
        folder = self.run_dir / "subtitles" / "pack"
        folder.mkdir(parents=True)
        (folder / "live.ass").write_text(SCRIPT, encoding="utf-8")
        (folder / "title.ttf").write_bytes(b"font")
        (folder / "subtitles.json").write_text(f"{example[1][:-1]}, {fonts[1]}}}", encoding="utf-8")
        (pack,) = self.client().get("/api/subtitles").get_json()["packs"]
        self.assertEqual((pack["time_base"], [font["name"] for font in pack["fonts"]]), (36000, ["title.ttf"]))


if __name__ == "__main__":
    unittest.main()
