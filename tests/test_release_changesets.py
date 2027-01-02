import contextlib
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from typing import Optional
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import release_changesets as rc  # noqa: E402

NOW = "2026-12-30T01:40:12.345+08:00"
NOW_TS = "20261230014012345"

PYPROJECT_TEMPLATE = """[project]
name = "kanshasai-subtitle-renderer"
version = "{version}"
description = "测试用"
requires-python = ">=3.9"

[tool.other]
version = "9.9.9"
"""

INIT_TEMPLATE = '"""Kanshasai Subtitle Renderer."""\n\n__version__ = "{version}"\n'

LOCK_TEMPLATE = """version = 1
requires-python = ">=3.9"

[[package]]
name = "alpha"
version = "0.1.0"
source = {{ registry = "https://pypi.org/simple" }}

[[package]]
name = "kanshasai-subtitle-renderer"
version = "{version}"
source = {{ virtual = "." }}
dependencies = [
    {{ name = "alpha" }},
]

[package.dev-dependencies]
dev = [
    {{ name = "beta" }},
]

[package.metadata]
requires-dist = [
    {{ name = "alpha" }},
]

[[package]]
name = "beta"
version = "1.0.0"
source = {{ registry = "https://pypi.org/simple" }}
"""


def write_lf(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def read_text(path: pathlib.Path) -> str:
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def tree(root: pathlib.Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def make_temp_dir(test: unittest.TestCase, prefix: str) -> pathlib.Path:
    directory = pathlib.Path(tempfile.mkdtemp(prefix=prefix))
    test.addCleanup(shutil.rmtree, directory, ignore_errors=True)
    return directory


def run_cli(args: Sequence[str], env: Optional[Mapping[str, str]] = None) -> tuple[int, str, str]:
    merged = os.environ.copy()
    merged.pop("GITHUB_OUTPUT", None)
    if env:
        merged.update(env)
    stdout = io.StringIO()
    stderr = io.StringIO()
    with mock.patch.dict(os.environ, merged, clear=True):
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = rc.main(args)
    return code, stdout.getvalue(), stderr.getvalue()


class RepoFixture:
    def __init__(self, test: unittest.TestCase, version: str = "1.0.0") -> None:
        self.root = make_temp_dir(test, "kanshasai-subtitle-renderer-changesets-")
        self.pyproject = self.root / "pyproject.toml"
        self.init = self.root / "kanshasai_subtitle_renderer" / "__init__.py"
        self.lock = self.root / "uv.lock"
        self.changelog = self.root / "CHANGELOG.md"
        self.changeset = self.root / ".changeset"
        write_lf(self.pyproject, PYPROJECT_TEMPLATE.format(version=version))
        write_lf(self.init, INIT_TEMPLATE.format(version=version))
        write_lf(self.lock, LOCK_TEMPLATE.format(version=version))
        write_lf(self.changeset / "README.md", "# Changesets\n\n只读说明，不是片段。\n")

    def add_fragment(self, name: str, bump: str, notes: str) -> None:
        write_lf(self.changeset / name, f'---\n"kanshasai-subtitle-renderer": {bump}\n---\n{notes}\n')

    def add_changelog(self, text: str) -> None:
        write_lf(self.changelog, text)

    def read(self, path: pathlib.Path) -> str:
        return read_text(path)


class ChangesetParsingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoFixture(self)

    def test_valid_fragment_is_parsed_and_auxiliary_files_are_ignored(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。\n\n- 条目一")
        write_lf(self.repo.changeset / "config.json", '{"baseBranch": "main"}')
        write_lf(self.repo.changeset / ".gitkeep", "")
        fragments = rc.read_changesets(self.repo.root)
        self.assertEqual(len(fragments), 1)
        self.assertEqual(fragments[0].path.name, "add-feature.md")
        self.assertEqual(fragments[0].bump, "minor")
        self.assertEqual(fragments[0].notes, "新增功能。\n\n- 条目一")

    def test_quoted_and_unquoted_frontmatter_are_accepted(self) -> None:
        write_lf(self.repo.changeset / "a.md", "---\nkanshasai-subtitle-renderer: patch\n---\n说明\n")
        write_lf(self.repo.changeset / "b.md", "---\n'kanshasai-subtitle-renderer': major\n---\n说明\n")
        fragments = rc.read_changesets(self.repo.root)
        self.assertEqual([fragment.bump for fragment in fragments], ["patch", "major"])

    def test_unknown_package_is_rejected(self) -> None:
        write_lf(self.repo.changeset / "bad.md", '---\n"other-package": patch\n---\n说明\n')
        with self.assertRaisesRegex(rc.ReleaseError, "未知包"):
            rc.read_changesets(self.repo.root)

    def test_invalid_bump_is_rejected(self) -> None:
        write_lf(self.repo.changeset / "bad.md", '---\n"kanshasai-subtitle-renderer": huge\n---\n说明\n')
        with self.assertRaisesRegex(rc.ReleaseError, "无效的 bump"):
            rc.read_changesets(self.repo.root)

    def test_empty_notes_are_rejected(self) -> None:
        write_lf(self.repo.changeset / "empty.md", '---\n"kanshasai-subtitle-renderer": patch\n---\n  \n\t\n')
        with self.assertRaisesRegex(rc.ReleaseError, "发布说明不能为空"):
            rc.read_changesets(self.repo.root)

    def test_multiple_packages_in_one_fragment_are_rejected(self) -> None:
        write_lf(
            self.repo.changeset / "multi.md",
            '---\n"kanshasai-subtitle-renderer": patch\n"other": minor\n---\n说明\n',
        )
        with self.assertRaisesRegex(rc.ReleaseError, "只能包含一个包"):
            rc.read_changesets(self.repo.root)

    def test_missing_or_unclosed_frontmatter_is_rejected(self) -> None:
        write_lf(self.repo.changeset / "plain.md", "没有 frontmatter\n")
        with self.assertRaisesRegex(rc.ReleaseError, "frontmatter"):
            rc.read_changesets(self.repo.root)
        (self.repo.changeset / "plain.md").unlink()
        write_lf(self.repo.changeset / "open.md", '---\n"kanshasai-subtitle-renderer": patch\n说明\n')
        with self.assertRaisesRegex(rc.ReleaseError, "frontmatter"):
            rc.read_changesets(self.repo.root)

    def test_highest_bump_wins(self) -> None:
        self.repo.add_fragment("a.md", "patch", "补丁")
        self.repo.add_fragment("b.md", "major", "重大")
        self.repo.add_fragment("c.md", "minor", "次要")
        fragments = rc.read_changesets(self.repo.root)
        self.assertEqual(rc.highest_bump(fragments), "major")
        self.assertEqual([fragment.path.name for fragment in fragments], ["a.md", "b.md", "c.md"])


class VersionRuleTests(unittest.TestCase):
    def test_stable_versions_increment_and_reset_lower_parts(self) -> None:
        self.assertEqual(rc.next_base_version("1.2.3", "patch"), "1.2.4")
        self.assertEqual(rc.next_base_version("1.2.3", "minor"), "1.3.0")
        self.assertEqual(rc.next_base_version("1.2.3", "major"), "2.0.0")
        self.assertEqual(rc.next_base_version("0.9.9", "patch"), "0.9.10")

    def test_prerelease_versions_clear_the_suffix_without_incrementing_core(self) -> None:
        for current in ("1.0.0-alpha.20261230014012345", "1.2.3-alpha.20261230014012345", "2.0.0-RC1"):
            core = current.split("-", 1)[0]
            for bump in ("patch", "minor", "major"):
                with self.subTest(current=current, bump=bump):
                    self.assertEqual(rc.next_base_version(current, bump), core)

    def test_invalid_versions_and_bumps_are_rejected(self) -> None:
        for version in ("", "1.0", "v1.0.0", "1.0.0.0", "01.0.0", "1.0.0-", "1.0.0+build"):
            with self.subTest(version=version):
                with self.assertRaises(rc.ReleaseError):
                    rc.parse_version(version)
        with self.assertRaises(rc.ReleaseError):
            rc.next_base_version("1.0.0", "huge")

    def test_compare_versions_uses_semver_precedence(self) -> None:
        ordered = [
            "1.0.0-alpha",
            "1.0.0-alpha.1",
            "1.0.0-alpha.beta",
            "1.0.0-beta",
            "1.0.0-beta.2",
            "1.0.0-beta.11",
            "1.0.0-rc.1",
            "1.0.0",
            "1.0.1",
            "1.1.0",
            "2.0.0",
        ]
        for lower, higher in zip(ordered, ordered[1:]):
            with self.subTest(lower=lower, higher=higher):
                self.assertEqual(rc.compare_versions(lower, higher), -1)
                self.assertEqual(rc.compare_versions(higher, lower), 1)
                self.assertEqual(rc.compare_versions(lower, lower), 0)

    def test_timestamp_is_beijing_time_with_17_digits_and_padded_milliseconds(self) -> None:
        moment = rc.parse_now("2026-12-30T01:40:12.345+08:00")
        self.assertEqual(rc.format_timestamp(moment), "20261230014012345")
        self.assertEqual(len(rc.format_timestamp(moment)), 17)
        self.assertEqual(
            rc.format_timestamp(rc.parse_now("2026-12-29T17:40:12.345Z")),
            "20261230014012345",
        )
        self.assertEqual(
            rc.format_timestamp(rc.parse_now("2026-12-30T01:40:12.005+08:00")),
            "20261230014012005",
        )
        self.assertEqual(
            rc.format_timestamp(rc.parse_now("2026-12-30T02:40:12.345+09:00")),
            "20261230014012345",
        )

    def test_now_must_include_a_timezone_offset(self) -> None:
        for value in ("2026-12-30T01:40:12.345", "2026-12-30"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(rc.ReleaseError, "时区"):
                    rc.parse_now(value)
        with self.assertRaises(rc.ReleaseError):
            rc.parse_now("not-a-time")


class SnapshotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoFixture(self)

    def test_snapshot_updates_three_version_sources_and_changelog(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增缓存校验。")
        old_lock = self.repo.read(self.repo.lock)
        result = rc.snapshot(self.repo.root, now=NOW)
        version = "1.1.0-alpha." + NOW_TS
        self.assertEqual(
            result,
            {
                "released": "true",
                "version": version,
                "tag": "kanshasai-subtitle-renderer@" + version,
                "prerelease": "true",
                "channel": "snapshot",
            },
        )
        self.assertEqual(rc.read_project_version(self.repo.root), version)
        self.assertEqual(rc.read_package_version(self.repo.root), version)
        self.assertEqual(rc.read_lock_package_version(self.repo.root), version)
        pyproject = self.repo.read(self.repo.pyproject)
        self.assertIn('version = "' + version + '"', pyproject)
        self.assertIn('[tool.other]\nversion = "9.9.9"', pyproject)
        self.assertIn('__version__ = "' + version + '"', self.repo.read(self.repo.init))
        lock = self.repo.read(self.repo.lock)
        expected_lock = old_lock.replace(
            'name = "kanshasai-subtitle-renderer"\nversion = "1.0.0"',
            'name = "kanshasai-subtitle-renderer"\nversion = "' + version + '"',
        )
        self.assertEqual(lock, expected_lock)
        self.assertIn('name = "alpha"\nversion = "0.1.0"', lock)
        self.assertIn('name = "beta"\nversion = "1.0.0"', lock)
        self.assertFalse((self.repo.changeset / "add-feature.md").exists())
        self.assertTrue((self.repo.changeset / "README.md").is_file())
        self.assertNotIn("\r", pyproject)
        self.assertNotIn("\r", lock)
        changelog = self.repo.read(self.repo.changelog)
        self.assertTrue(changelog.startswith("# 更新日志\n\n## " + version + "（2026-12-30）\n"))
        self.assertIn("新增缓存校验。", changelog)

    def test_keep_changesets_keeps_fragment_but_still_releases(self) -> None:
        self.repo.add_fragment("add-feature.md", "patch", "修复问题。")
        result = rc.snapshot(self.repo.root, now=NOW, keep_changesets=True)
        self.assertEqual(result["version"], "1.0.1-alpha." + NOW_TS)
        self.assertTrue((self.repo.changeset / "add-feature.md").is_file())
        self.assertEqual(rc.read_project_version(self.repo.root), result["version"])
        self.assertIn("修复问题。", self.repo.read(self.repo.changelog))

    def test_highest_bump_wins_and_all_notes_are_recorded(self) -> None:
        self.repo.add_fragment("a.md", "patch", "补丁说明")
        self.repo.add_fragment("b.md", "major", "重大说明")
        self.repo.add_fragment("c.md", "minor", "次要说明")
        result = rc.snapshot(self.repo.root, now=NOW)
        self.assertEqual(result["version"], "2.0.0-alpha." + NOW_TS)
        changelog = self.repo.read(self.repo.changelog)
        self.assertLess(changelog.index("补丁说明"), changelog.index("重大说明"))
        self.assertLess(changelog.index("重大说明"), changelog.index("次要说明"))
        for name in ("a.md", "b.md", "c.md"):
            self.assertFalse((self.repo.changeset / name).exists())

    def test_snapshot_from_prerelease_clears_suffix_without_incrementing_core(self) -> None:
        repo = RepoFixture(self, version="1.2.3-alpha.20261229000000000")
        repo.add_fragment("fix.md", "patch", "修复。")
        result = rc.snapshot(repo.root, now=NOW)
        self.assertEqual(result["version"], "1.2.3-alpha." + NOW_TS)

    def test_existing_changelog_content_is_preserved_and_new_section_goes_on_top(self) -> None:
        self.repo.add_changelog("# 更新日志\n\n## 0.9.0（2026-12-01）\n\n旧说明。\n")
        self.repo.add_fragment("add.md", "minor", "新说明。")
        rc.snapshot(self.repo.root, now=NOW)
        changelog = self.repo.read(self.repo.changelog)
        new_heading = "## 1.1.0-alpha." + NOW_TS + "（2026-12-30）"
        old_heading = "## 0.9.0（2026-12-01）"
        self.assertIn(new_heading, changelog)
        self.assertIn(old_heading, changelog)
        self.assertLess(changelog.index(new_heading), changelog.index(old_heading))
        self.assertIn("旧说明。", changelog)
        self.assertIn("新说明。", changelog)

    def test_changelog_without_title_gets_the_title(self) -> None:
        self.repo.add_changelog("## 0.9.0（2026-12-01）\n\n旧说明。\n")
        self.repo.add_fragment("add.md", "minor", "新说明。")
        rc.snapshot(self.repo.root, now=NOW)
        changelog = self.repo.read(self.repo.changelog)
        self.assertTrue(changelog.startswith("# 更新日志\n\n## 1.1.0-alpha." + NOW_TS + "（2026-12-30）\n"))
        self.assertIn("## 0.9.0（2026-12-01）", changelog)

    def test_repeated_release_of_same_version_replaces_the_section(self) -> None:
        self.repo.add_fragment("a.md", "minor", "第一次说明。")
        rc.snapshot(self.repo.root, now=NOW)
        self.repo.add_fragment("a.md", "minor", "第二次说明。")
        rc.snapshot(self.repo.root, now=NOW)
        changelog = self.repo.read(self.repo.changelog)
        heading = "## 1.1.0-alpha." + NOW_TS + "（2026-12-30）"
        self.assertEqual(changelog.count(heading), 1)
        self.assertIn("第二次说明。", changelog)
        self.assertNotIn("第一次说明。", changelog)

    def test_no_fragments_does_not_touch_any_file(self) -> None:
        before = tree(self.repo.root)
        result = rc.snapshot(self.repo.root, now=NOW)
        self.assertEqual(result, {"released": "false"})
        self.assertEqual(tree(self.repo.root), before)
        self.assertFalse(self.repo.changelog.exists())

    def test_no_changeset_directory_is_a_noop(self) -> None:
        shutil.rmtree(self.repo.changeset)
        before = tree(self.repo.root)
        self.assertEqual(rc.snapshot(self.repo.root, now=NOW), {"released": "false"})
        self.assertEqual(tree(self.repo.root), before)
        self.assertFalse(self.repo.changeset.exists())

    def test_invalid_fragment_leaves_every_file_untouched(self) -> None:
        self.repo.add_fragment("good.md", "minor", "有效说明。")
        write_lf(self.repo.changeset / "bad.md", '---\n"kanshasai-subtitle-renderer": nope\n---\n说明\n')
        before = tree(self.repo.root)
        with self.assertRaisesRegex(rc.ReleaseError, "无效的 bump"):
            rc.snapshot(self.repo.root, now=NOW)
        self.assertEqual(tree(self.repo.root), before)

    def test_version_file_mismatch_fails_before_writing(self) -> None:
        self.repo.add_fragment("good.md", "minor", "有效说明。")
        write_lf(self.repo.init, INIT_TEMPLATE.format(version="9.9.9"))
        before = tree(self.repo.root)
        with self.assertRaisesRegex(rc.ReleaseError, "版本不一致"):
            rc.snapshot(self.repo.root, now=NOW)
        self.assertEqual(tree(self.repo.root), before)

    def test_uv_lock_without_package_block_is_rejected(self) -> None:
        self.repo.add_fragment("good.md", "minor", "有效说明。")
        write_lf(self.repo.lock, 'version = 1\n\n[[package]]\nname = "other"\nversion = "1.0.0"\n')
        before = tree(self.repo.root)
        with self.assertRaisesRegex(rc.ReleaseError, "kanshasai-subtitle-renderer"):
            rc.snapshot(self.repo.root, now=NOW)
        self.assertEqual(tree(self.repo.root), before)

    def test_now_without_offset_is_rejected_without_changes(self) -> None:
        self.repo.add_fragment("good.md", "minor", "有效说明。")
        before = tree(self.repo.root)
        with self.assertRaisesRegex(rc.ReleaseError, "时区"):
            rc.snapshot(self.repo.root, now="2026-12-30T01:40:12.345")
        self.assertEqual(tree(self.repo.root), before)


class StableTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoFixture(self)

    def test_stable_with_fragments_consumes_them_and_has_no_suffix(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        result = rc.stable(self.repo.root, now=NOW)
        self.assertEqual(
            result,
            {
                "released": "true",
                "version": "1.1.0",
                "tag": "kanshasai-subtitle-renderer@1.1.0",
                "prerelease": "false",
                "channel": "stable",
            },
        )
        self.assertEqual(rc.read_current_version(self.repo.root), "1.1.0")
        self.assertFalse((self.repo.changeset / "add-feature.md").exists())
        changelog = self.repo.read(self.repo.changelog)
        self.assertIn("## 1.1.0（2026-12-30）", changelog)
        self.assertIn("新增功能。", changelog)

    def test_stable_with_fragments_from_prerelease_uses_the_base_version(self) -> None:
        repo = RepoFixture(self, version="1.2.3-alpha.20261229000000000")
        repo.add_fragment("fix.md", "patch", "修复。")
        result = rc.stable(repo.root, now=NOW)
        self.assertEqual(result["version"], "1.2.3")
        self.assertEqual(result["tag"], "kanshasai-subtitle-renderer@1.2.3")
        self.assertEqual(rc.read_current_version(repo.root), "1.2.3")
        self.assertFalse((repo.changeset / "fix.md").exists())

    def test_stable_promotes_a_prerelease_without_fragments(self) -> None:
        repo = RepoFixture(self, version="1.0.0-alpha.20261230014012345")
        result = rc.stable(repo.root, now=NOW)
        self.assertEqual(result["released"], "true")
        self.assertEqual(result["version"], "1.0.0")
        self.assertEqual(result["prerelease"], "false")
        self.assertEqual(result["channel"], "stable")
        self.assertEqual(rc.read_current_version(repo.root), "1.0.0")
        changelog = repo.read(repo.changelog)
        self.assertIn("## 1.0.0（2026-12-30）", changelog)
        self.assertIn("发布稳定版 1.0.0。", changelog)

    def test_stable_without_pending_or_prerelease_is_a_noop(self) -> None:
        self.repo.add_changelog("# 更新日志\n\n## 1.0.0（2026-12-01）\n\n已有说明。\n")
        before = tree(self.repo.root)
        result = rc.stable(self.repo.root, now=NOW)
        self.assertEqual(result, {"released": "false"})
        self.assertEqual(tree(self.repo.root), before)

    def test_snapshot_then_stable_promotion_keeps_both_changelog_sections(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        snapshot = rc.snapshot(self.repo.root, now=NOW)
        self.assertEqual(snapshot["version"], "1.1.0-alpha." + NOW_TS)
        result = rc.stable(self.repo.root, now=NOW)
        self.assertEqual(result["version"], "1.1.0")
        changelog = self.repo.read(self.repo.changelog)
        self.assertIn("## 1.1.0-alpha." + NOW_TS + "（2026-12-30）", changelog)
        self.assertIn("## 1.1.0（2026-12-30）", changelog)
        self.assertLess(changelog.index("## 1.1.0（"), changelog.index("## 1.1.0-alpha."))
        self.assertIn("新增功能。", changelog)


class ExplicitVersionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoFixture(self)

    def test_release_version_updates_files_and_consumes_fragments(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        self.repo.add_fragment("fix-bug.md", "patch", "修复问题。")
        old_lock = self.repo.read(self.repo.lock)
        result = rc.release_version(self.repo.root, "1.1.0", now=NOW)
        self.assertEqual(
            result,
            {
                "released": "true",
                "version": "1.1.0",
                "tag": "kanshasai-subtitle-renderer@1.1.0",
                "prerelease": "false",
                "channel": "stable",
            },
        )
        self.assertEqual(rc.read_project_version(self.repo.root), "1.1.0")
        self.assertEqual(rc.read_package_version(self.repo.root), "1.1.0")
        self.assertEqual(rc.read_lock_package_version(self.repo.root), "1.1.0")
        self.assertIn('__version__ = "1.1.0"', self.repo.read(self.repo.init))
        self.assertNotEqual(old_lock, self.repo.read(self.repo.lock))
        changelog = self.repo.read(self.repo.changelog)
        self.assertIn("## 1.1.0（2026-12-30）", changelog)
        self.assertIn("新增功能。\n\n修复问题。", changelog)
        self.assertFalse((self.repo.changeset / "add-feature.md").exists())
        self.assertFalse((self.repo.changeset / "fix-bug.md").exists())

    def test_release_version_without_fragments_still_updates(self) -> None:
        result = rc.release_version(self.repo.root, "1.0.1", now=NOW)
        self.assertEqual(result["version"], "1.0.1")
        self.assertEqual(result["prerelease"], "false")
        self.assertEqual(rc.read_current_version(self.repo.root), "1.0.1")
        self.assertIn("发布版本 1.0.1。", self.repo.read(self.repo.changelog))

    def test_release_version_can_publish_prerelease_and_promote(self) -> None:
        result = rc.release_version(self.repo.root, "1.1.0-alpha.20261230014012345", now=NOW)
        self.assertEqual(result["version"], "1.1.0-alpha.20261230014012345")
        self.assertEqual(result["prerelease"], "true")
        self.assertEqual(result["channel"], "prerelease")
        promoted = rc.release_version(self.repo.root, "1.1.0", now=NOW)
        self.assertEqual(promoted["version"], "1.1.0")
        self.assertEqual(promoted["prerelease"], "false")
        self.assertEqual(rc.read_current_version(self.repo.root), "1.1.0")

    def test_release_candidates_lead_to_the_stable_version(self) -> None:
        for version in ("1.1.0-RC1", "1.1.0-RC2", "1.1.0"):
            result = rc.release_version(self.repo.root, version, now=NOW)
            self.assertEqual(result["tag"], f"kanshasai-subtitle-renderer@{version}")
            self.assertEqual(result["prerelease"], "true" if "-" in version else "false")
        self.assertEqual(rc.read_current_version(self.repo.root), "1.1.0")

    def test_release_version_must_be_higher_than_current(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        before = tree(self.repo.root)
        for version in ("1.0.0", "0.9.0", "1.0.0-alpha.20261230014012345"):
            with self.subTest(version=version):
                with self.assertRaisesRegex(rc.ReleaseError, "必须高于当前版本"):
                    rc.release_version(self.repo.root, version, now=NOW)
        self.assertEqual(tree(self.repo.root), before)

    def test_release_version_rejects_invalid_version_without_changes(self) -> None:
        before = tree(self.repo.root)
        for version in ("", "1.0", "v1.1.0", "1.1.0.0"):
            with self.subTest(version=version):
                with self.assertRaises(rc.ReleaseError):
                    rc.release_version(self.repo.root, version, now=NOW)
        self.assertEqual(tree(self.repo.root), before)

    def test_release_version_can_preserve_changesets(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        rc.release_version(self.repo.root, "1.1.0", now=NOW, keep_changesets=True)
        self.assertTrue((self.repo.changeset / "add-feature.md").exists())
        self.assertEqual(rc.read_current_version(self.repo.root), "1.1.0")

    def test_alpha_input_uses_fragments_and_generates_timestamped_alpha(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        result = rc.release_version(self.repo.root, "alpha", now=NOW)
        version = "1.1.0-alpha." + NOW_TS
        self.assertEqual(
            result,
            {
                "released": "true",
                "version": version,
                "tag": f"kanshasai-subtitle-renderer@{version}",
                "prerelease": "true",
                "channel": "snapshot",
            },
        )
        self.assertEqual(rc.read_project_version(self.repo.root), version)
        self.assertEqual(rc.read_package_version(self.repo.root), version)
        self.assertEqual(rc.read_lock_package_version(self.repo.root), version)
        changelog = self.repo.read(self.repo.changelog)
        self.assertIn(f"## {version}（2026-12-30）", changelog)
        self.assertIn("新增功能。", changelog)
        self.assertFalse((self.repo.changeset / "add-feature.md").exists())

    def test_alpha_input_without_fragments_bumps_patch_for_stable_version(self) -> None:
        result = rc.release_version(self.repo.root, " alpha ", now=NOW)
        version = "1.0.1-alpha." + NOW_TS
        self.assertEqual(result["version"], version)
        self.assertEqual(result["tag"], f"kanshasai-subtitle-renderer@{version}")
        self.assertEqual(result["prerelease"], "true")
        self.assertEqual(result["channel"], "snapshot")
        self.assertEqual(rc.read_current_version(self.repo.root), version)
        self.assertIn(f"发布版本 {version}。", self.repo.read(self.repo.changelog))

    def test_alpha_input_keeps_core_for_prerelease_version(self) -> None:
        repo = RepoFixture(self, version="1.2.3-alpha.20261229000000000")
        result = rc.release_version(repo.root, "alpha", now=NOW)
        version = "1.2.3-alpha." + NOW_TS
        self.assertEqual(result["version"], version)
        self.assertEqual(rc.read_current_version(repo.root), version)

    def test_alpha_input_rejects_version_not_higher_than_current(self) -> None:
        repo = RepoFixture(self, version="1.0.0-alpha.29991231235959999")
        before = tree(repo.root)
        with self.assertRaisesRegex(rc.ReleaseError, "必须高于当前版本"):
            rc.release_version(repo.root, "alpha", now=NOW)
        self.assertEqual(tree(repo.root), before)


class CurrentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoFixture(self)

    def test_current_returns_the_version_and_tag_without_changes(self) -> None:
        before = tree(self.repo.root)
        self.assertEqual(rc.current(self.repo.root), {"version": "1.0.0", "tag": "kanshasai-subtitle-renderer@1.0.0"})
        self.assertEqual(tree(self.repo.root), before)

    def test_current_refuses_when_fragments_are_not_in_a_version_yet(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        with self.assertRaisesRegex(rc.ReleaseError, "1 个变更片段"):
            rc.current(self.repo.root)


class NotesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoFixture(self)

    def test_notes_returns_only_the_requested_section_body(self) -> None:
        self.repo.add_changelog(
            "# 更新日志\n\n"
            "## 1.1.0（2026-12-30）\n\n"
            "新增功能。\n\n- 条目一\n\n### 细节\n\n更多细节。\n\n"
            "## 1.0.0（2026-12-01）\n\n旧版本说明。\n"
        )
        self.assertEqual(
            rc.extract_changelog_notes(self.repo.root, "1.1.0"),
            "新增功能。\n\n- 条目一\n\n### 细节\n\n更多细节。",
        )

    def test_missing_changelog_or_version_raises(self) -> None:
        with self.assertRaisesRegex(rc.ReleaseError, "找不到"):
            rc.extract_changelog_notes(self.repo.root, "1.0.0")
        self.repo.add_changelog("# 更新日志\n\n## 1.0.0（2026-12-01）\n\n旧版本说明。\n")
        with self.assertRaisesRegex(rc.ReleaseError, "找不到"):
            rc.extract_changelog_notes(self.repo.root, "9.9.9")

    def test_version_prefix_does_not_match_a_prerelease_section(self) -> None:
        self.repo.add_changelog("# 更新日志\n\n## 1.0.0-alpha.20261230014012345（2026-12-30）\n\n快照说明。\n")
        with self.assertRaisesRegex(rc.ReleaseError, "1.0.0"):
            rc.extract_changelog_notes(self.repo.root, "1.0.0")
        self.assertEqual(
            rc.extract_changelog_notes(self.repo.root, "1.0.0-alpha.20261230014012345"),
            "快照说明。",
        )


class CommandLineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoFixture(self)
        self.outputs = make_temp_dir(self, "kanshasai-subtitle-renderer-outputs-")

    def test_snapshot_writes_github_output_and_output_file(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        github_output = self.outputs / "github-output.txt"
        output_file = self.outputs / "cli-output.txt"
        code, stdout, stderr = run_cli(
            ["snapshot", "--root", str(self.repo.root), "--now", NOW, "--output-file", str(output_file)],
            {"GITHUB_OUTPUT": str(github_output)},
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(stderr, "")
        version = "1.1.0-alpha." + NOW_TS
        expected = (
            "released=true\n"
            "version=" + version + "\n"
            "tag=kanshasai-subtitle-renderer@" + version + "\n"
            "prerelease=true\n"
            "channel=snapshot\n"
        )
        self.assertEqual(read_text(github_output), expected)
        self.assertEqual(read_text(output_file), expected)
        self.assertIn("released=true", stdout)
        self.assertIn("channel=snapshot", stdout)
        self.assertIn("tag=kanshasai-subtitle-renderer@", stdout)

    def test_global_root_and_output_file_before_the_command_are_supported(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        output_file = self.outputs / "cli-output.txt"
        code, stdout, stderr = run_cli(
            ["--root", str(self.repo.root), "--output-file", str(output_file), "snapshot", "--now", NOW]
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("version=1.1.0-alpha." + NOW_TS, read_text(output_file))

    def test_no_pending_snapshot_writes_only_released_false_and_is_noop(self) -> None:
        github_output = self.outputs / "github-output.txt"
        before = tree(self.repo.root)
        code, stdout, stderr = run_cli(
            ["snapshot", "--root", str(self.repo.root), "--now", NOW],
            {"GITHUB_OUTPUT": str(github_output)},
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(stderr, "")
        self.assertEqual(read_text(github_output), "released=false\n")
        self.assertIn("released=false", stdout)
        self.assertEqual(tree(self.repo.root), before)

    def test_stable_outputs_are_written(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        github_output = self.outputs / "github-output.txt"
        code, stdout, stderr = run_cli(
            ["stable", "--root", str(self.repo.root), "--now", NOW],
            {"GITHUB_OUTPUT": str(github_output)},
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(
            read_text(github_output),
            "released=true\nversion=1.1.0\ntag=kanshasai-subtitle-renderer@1.1.0\nprerelease=false\nchannel=stable\n",
        )
        self.assertIn("prerelease=false", stdout)

    def test_current_command_writes_outputs(self) -> None:
        github_output = self.outputs / "github-output.txt"
        code, stdout, stderr = run_cli(
            ["current", "--root", str(self.repo.root)], {"GITHUB_OUTPUT": str(github_output)}
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(read_text(github_output), "version=1.0.0\ntag=kanshasai-subtitle-renderer@1.0.0\n")

    def test_version_command_writes_outputs(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        github_output = self.outputs / "github-output.txt"
        code, stdout, stderr = run_cli(
            ["version", "1.1.0", "--root", str(self.repo.root), "--now", NOW],
            {"GITHUB_OUTPUT": str(github_output)},
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(stderr, "")
        self.assertEqual(
            read_text(github_output),
            "released=true\nversion=1.1.0\ntag=kanshasai-subtitle-renderer@1.1.0\nprerelease=false\nchannel=stable\n",
        )
        self.assertIn("version=1.1.0", stdout)
        self.assertIn("tag=kanshasai-subtitle-renderer@1.1.0", stdout)

    def test_version_alpha_command_writes_outputs_and_consumes_fragments(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        github_output = self.outputs / "github-output.txt"
        version = "1.1.0-alpha." + NOW_TS
        code, stdout, stderr = run_cli(
            ["version", "alpha", "--root", str(self.repo.root), "--now", NOW],
            {"GITHUB_OUTPUT": str(github_output)},
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(stderr, "")
        self.assertEqual(
            read_text(github_output),
            f"released=true\nversion={version}\ntag=kanshasai-subtitle-renderer@{version}\nprerelease=true\nchannel=snapshot\n",
        )
        self.assertIn(f"version={version}", stdout)
        self.assertIn(f"tag=kanshasai-subtitle-renderer@{version}", stdout)

    def test_version_command_rejects_invalid_version_without_outputs(self) -> None:
        before = tree(self.repo.root)
        github_output = self.outputs / "github-output.txt"
        code, stdout, stderr = run_cli(
            ["version", "1.0", "--root", str(self.repo.root), "--now", NOW],
            {"GITHUB_OUTPUT": str(github_output)},
        )
        self.assertEqual(code, 1)
        self.assertIn("无法解析版本号", stderr)
        self.assertNotIn("released=", stdout)
        self.assertFalse(github_output.exists())
        self.assertEqual(tree(self.repo.root), before)

    def test_notes_command_prints_the_section_or_fails_clearly(self) -> None:
        self.repo.add_changelog("# 更新日志\n\n## 1.0.0（2026-12-01）\n\n旧版本说明。\n")
        code, stdout, stderr = run_cli(["notes", "--version", "1.0.0", "--root", str(self.repo.root)])
        self.assertEqual(code, 0)
        self.assertEqual(stdout, "旧版本说明。\n")
        self.assertEqual(stderr, "")
        code, stdout, stderr = run_cli(["notes", "--version", "9.9.9", "--root", str(self.repo.root)])
        self.assertNotEqual(code, 0)
        self.assertEqual(stdout, "")
        self.assertIn("9.9.9", stderr)
        self.assertIn("找不到", stderr)

    def test_invalid_fragment_fails_without_writing_outputs_or_files(self) -> None:
        self.repo.add_fragment("good.md", "minor", "有效说明。")
        write_lf(self.repo.changeset / "bad.md", '---\n"other": patch\n---\n说明\n')
        before = tree(self.repo.root)
        github_output = self.outputs / "github-output.txt"
        code, stdout, stderr = run_cli(
            ["snapshot", "--root", str(self.repo.root), "--now", NOW],
            {"GITHUB_OUTPUT": str(github_output)},
        )
        self.assertEqual(code, 1)
        self.assertIn("未知包", stderr)
        self.assertIn("bad.md", stderr)
        self.assertNotIn("released=", stdout)
        self.assertFalse(github_output.exists())
        self.assertEqual(tree(self.repo.root), before)

    def test_invalid_now_exits_nonzero_without_changes(self) -> None:
        self.repo.add_fragment("good.md", "minor", "有效说明。")
        before = tree(self.repo.root)
        code, stdout, stderr = run_cli(["snapshot", "--root", str(self.repo.root), "--now", "2026-12-30T01:40:12.345"])
        self.assertEqual(code, 1)
        self.assertIn("时区", stderr)
        self.assertEqual(tree(self.repo.root), before)

    def test_script_entry_point_runs_from_a_different_working_directory(self) -> None:
        self.repo.add_fragment("add-feature.md", "minor", "新增功能。")
        github_output = self.outputs / "github-output.txt"
        env = os.environ.copy()
        env["GITHUB_OUTPUT"] = str(github_output)
        completed = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "scripts" / "release_changesets.py"),
                "snapshot",
                "--root",
                str(self.repo.root),
                "--now",
                NOW,
            ],
            cwd=str(self.repo.root),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("released=true", completed.stdout)
        self.assertEqual(read_text(github_output).splitlines()[0], "released=true")
        self.assertEqual(rc.read_project_version(self.repo.root), "1.1.0-alpha." + NOW_TS)

    def test_default_root_is_the_repository_root(self) -> None:
        self.assertEqual(rc.DEFAULT_ROOT, ROOT)


class RepositoryChangesetTest(unittest.TestCase):
    def test_repository_changesets_are_valid(self) -> None:
        fragments = rc.read_changesets(ROOT)
        for fragment in fragments:
            self.assertEqual(fragment.bump, rc.highest_bump([fragment]))
            self.assertTrue(fragment.notes)


if __name__ == "__main__":
    unittest.main()
