import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer import (  # noqa: E402
    paths,
    settings,
)
from kanshasai_subtitle_renderer.settings import SettingsError, SettingsStore  # noqa: E402


class SettingsStoreTest(unittest.TestCase):
    def test_revision_changes_with_the_settings_and_survives_a_restart(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "settings.json"
            store = SettingsStore(config_path)
            revisions = [store.revision]
            for changes in ({"theme": "film"}, {"language": "ja"}, {"cache_path": "D:/VRChatCache"}):
                store.update(changes)
                self.assertNotIn(store.revision, revisions)
                revisions.append(store.revision)
            store.update({"theme": "film"})
            self.assertEqual(store.revision, revisions[-1])
            self.assertEqual(SettingsStore(config_path).revision, revisions[-1])

            # 配置值相同，但又能保存了，页面也要能发现。
            config_path.write_text("{", encoding="utf-8")
            unreadable = SettingsStore(config_path)
            self.assertNotEqual(unreadable.revision, revisions[0])
            unreadable.update({})
            self.assertEqual(unreadable.revision, revisions[0])

    def test_default_path_is_in_run_directory(self) -> None:
        self.assertEqual(
            settings.default_config_path(),
            paths.PROJECT_ROOT / "kanshasai-subtitle-renderer.config.json",
        )
        self.assertEqual(
            SettingsStore().path, (paths.PROJECT_ROOT / "kanshasai-subtitle-renderer.config.json").resolve()
        )

    def test_defaults_match_ui_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SettingsStore(Path(tmp) / "settings.json")
        self.assertIsNone(store.get()["cache_path"])
        self.assertIsNone(store.get()["language"])
        self.assertEqual(store.get()["color_scheme"], "system")
        self.assertEqual(store.get()["theme"], "default")
        self.assertIsNone(store.load_error)
        self.assertIsNone(store.save_error)

    def test_write_and_read_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "nested" / "kanshasai-subtitle-renderer.config.json"
            store = SettingsStore(config_path)
            updated = store.update(
                {
                    "cache_path": "D:/cache",
                    "language": "ja",
                    "color_scheme": "dark",
                    "theme": "film",
                }
            )
            self.assertTrue(config_path.is_file())
            saved = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(saved, updated)
            self.assertEqual(set(saved), set(settings.KNOWN_FIELDS))
            leftovers = [path.name for path in config_path.parent.iterdir() if path.name != config_path.name]
            self.assertEqual(leftovers, [])
            reloaded = SettingsStore(config_path)
            self.assertEqual(reloaded.get(), updated)
            self.assertIsNone(reloaded.load_error)

    def test_unknown_keys_are_not_persisted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"
            SettingsStore(config_path).update({"cache_path": "D:/cache", "unknown": 1})
            saved = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved, {**settings.DEFAULT_CONFIG, "cache_path": "D:/cache"})

    def test_corrupt_or_non_object_file_falls_back(self) -> None:
        for content in ("{bad", "[]", "null"):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as tmp:
                config_path = Path(tmp) / "config.json"
                config_path.write_text(content, encoding="utf-8")
                store = SettingsStore(config_path)
                self.assertEqual(store.get(), settings.DEFAULT_CONFIG)
                self.assertIsNotNone(store.load_error)

    def test_invalid_values_fall_back_per_field(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"
            config_path.write_text(
                json.dumps(
                    {
                        "cache_path": "  ",
                        "language": "fr",
                        "color_scheme": ["dark"],
                        "theme": "../film",
                    }
                ),
                encoding="utf-8",
            )
            store = SettingsStore(config_path)
            data = store.get()
            self.assertIsNone(data["cache_path"])
            self.assertIsNone(data["language"])
            self.assertEqual(data["color_scheme"], "system")
            self.assertEqual(data["theme"], "default")

    def test_saving_after_corrupt_load_backs_up_original_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "config.json"
            config_path.write_text("{bad", encoding="utf-8")
            store = SettingsStore(config_path)
            self.assertIsNotNone(store.load_error)
            store.update({"language": "ja"})
            self.assertIsNone(store.load_error)
            self.assertIsNone(store.save_error)
            backups = [path for path in root.iterdir() if path.name.startswith(".config.json.invalid-")]
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "{bad")
            self.assertEqual(json.loads(config_path.read_text(encoding="utf-8"))["language"], "ja")

    def test_partial_update_preserves_other_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SettingsStore(Path(tmp) / "config.json")
            store.update({"language": "ja", "theme": "film"})
            store.update({"color_scheme": "dark"})
            data = store.get()
            self.assertEqual((data["language"], data["theme"], data["color_scheme"]), ("ja", "film", "dark"))

    def test_invalid_preferences_are_refused_and_nothing_is_saved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"
            store = SettingsStore(config_path)
            store.update({"language": "ja", "color_scheme": "dark", "theme": "film", "cache_path": "D:/cache"})
            before = config_path.read_bytes()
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
                {"theme": "film ", "cache_path": "D:/other"},
                {"language": "en", "color_scheme": "x", "theme": "bogus"},
            ):
                with self.subTest(change=change):
                    with self.assertRaises(SettingsError) as caught:
                        store.update(change)
                    self.assertIn("的值无效，这次修改没有保存。\n", str(caught.exception))
                    self.assertEqual(config_path.read_bytes(), before)
            data = store.get()
            self.assertEqual(
                (data["language"], data["color_scheme"], data["theme"], data["cache_path"]),
                ("ja", "dark", "film", "D:/cache"),
            )
            cleared = store.update({"language": None, "color_scheme": None, "theme": None})
            self.assertIsNone(cleared["language"])
            self.assertEqual(cleared["color_scheme"], "system")
            self.assertEqual(cleared["theme"], "default")

    def test_write_failure_keeps_old_data_and_reports_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "config.json"
            store = SettingsStore(config_path)
            store.update({"language": "ja"})
            with mock.patch.object(settings.os, "replace", side_effect=OSError("disk full")):
                with self.assertRaises(SettingsError):
                    store.update({"language": "en"})
            self.assertEqual(store.get()["language"], "ja")
            self.assertIn("配置保存失败", store.save_error or "")
            self.assertEqual([path.name for path in root.iterdir()], ["config.json"])

    def test_corrupt_file_reports_short_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"
            config_path.write_text("{bad", encoding="utf-8")
            store = SettingsStore(config_path)
        self.assertEqual(store.load_error, "配置读取失败，已回退默认值：文件格式无效。")
        for leak in ("Expecting", "JSONDecodeError", "json", str(config_path)):
            self.assertNotIn(leak, store.load_error or "")

    def test_write_permission_error_reports_short_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"
            store = SettingsStore(config_path)
            store.update({"language": "ja"})
            temporary = config_path.with_name(f".{config_path.name}.deadbeef.tmp")
            with mock.patch.object(
                settings.os,
                "replace",
                side_effect=PermissionError(13, "Permission denied", str(temporary)),
            ):
                with self.assertRaises(SettingsError) as caught:
                    store.update({"language": "en"})
        expected = "配置保存失败：权限不足。"
        self.assertEqual(store.save_error, expected)
        self.assertEqual(str(caught.exception), expected)
        for leak in ("Errno", "Permission denied", "deadbeef", str(temporary)):
            self.assertNotIn(leak, store.save_error or "")

    def test_backup_permission_error_reports_short_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"
            config_path.write_text("{bad", encoding="utf-8")
            store = SettingsStore(config_path)
            self.assertIsNotNone(store.load_error)
            with mock.patch.object(
                settings.shutil,
                "copy2",
                side_effect=PermissionError(13, "Permission denied", str(config_path)),
            ):
                with self.assertRaises(SettingsError) as caught:
                    store.update({"language": "ja"})
        expected = "配置备份失败，未覆盖原文件：权限不足。"
        self.assertEqual(store.save_error, expected)
        self.assertEqual(str(caught.exception), expected)

    def test_subtitle_choice_is_kept_as_written_or_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"
            store = SettingsStore(config_path)
            self.assertEqual((store.get()["subtitle_pack"], store.get()["subtitle_language"]), (None, None))
            store.update({"subtitle_pack": "字幕 v2", "subtitle_language": "zh-CN"})
            saved = SettingsStore(config_path).get()
            self.assertEqual((saved["subtitle_pack"], saved["subtitle_language"]), ("字幕 v2", "zh-CN"))
            # 空名称表示不显示字幕。
            self.assertEqual(store.update({"subtitle_pack": ""})["subtitle_pack"], "")
            self.assertEqual(SettingsStore(config_path).get()["subtitle_pack"], "")
            for value in (5, ["pack"], "a" * (settings.MAX_NAME_LENGTH + 1)):
                with self.subTest(value=value):
                    self.assertIsNone(store.update({"subtitle_pack": value})["subtitle_pack"])


if __name__ == "__main__":
    unittest.main()
