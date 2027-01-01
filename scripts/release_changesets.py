#!/usr/bin/env python3
"""Changesets 风格的 Kanshasai Subtitle Renderer 发布管理。

每个待发布的改动在 .changeset/<slug>.md 写一个片段，frontmatter 里只写
"kanshasai-subtitle-renderer": patch|minor|major，后面是发布说明。发布时读取所有片段，
取最高的 bump，更新三处版本和 CHANGELOG.md，
默认删除已消费的片段。`version` 命令按指定的语义化版本发布，或输入 `alpha`
按当前版本生成 alpha 快照；片段仍作为该版本的说明被消费，没有片段时也会更新
版本并写入一条简短说明。`current` 命令不改文件，只给出 main 上等着发布的版本和标签。

快照版是 <下一基础版本>-alpha.<17 位北京时间戳>，稳定版不带后缀。
只依赖标准库，兼容 Python 3.9+；不调用 git，不联网。
"""

from __future__ import annotations

import argparse
import io
import os
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

PACKAGE_NAME = "kanshasai-subtitle-renderer"
CHANGESET_DIR = Path(".changeset")
PYPROJECT = Path("pyproject.toml")
INIT_FILE = Path("kanshasai_subtitle_renderer") / "__init__.py"
UV_LOCK = Path("uv.lock")
CHANGELOG = Path("CHANGELOG.md")
CHANGELOG_TITLE = "# 更新日志"
DEFAULT_ROOT = Path(__file__).resolve().parent.parent
BEIJING = timezone(timedelta(hours=8))
BUMP_ORDER = ("patch", "minor", "major")
BUMP_RANK = {bump: rank for rank, bump in enumerate(BUMP_ORDER)}
VERSION_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$")
TABLE_RE = re.compile(r"^\[")
PROJECT_TABLE_RE = re.compile(r"^\[\s*project\s*\]\s*(?:#.*)?$")
ASSIGNMENT_RE = re.compile(r"""^\s*(name|version)\s*=\s*(["'])([^"']*)\2\s*(?:#.*)?$""")
INIT_VERSION_RE = re.compile(r"""^(__version__\s*=\s*)(["'])([^"']*)\2(\s*(?:#.*)?)$""")


class ReleaseError(Exception):
    """发布脚本无法安全继续时抛出。"""


@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int
    prerelease: str = ""

    @property
    def core(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


@dataclass(frozen=True)
class Fragment:
    path: Path
    bump: str
    notes: str


def parse_version(version: str) -> Version:
    """解析 X.Y.Z 或 X.Y.Z-<预发布后缀>。"""
    match = VERSION_RE.fullmatch(version.strip() if isinstance(version, str) else "")
    if not match:
        raise ReleaseError(f"无法解析版本号 {version!r}，需要 X.Y.Z 或 X.Y.Z-<预发布后缀>")
    return Version(int(match.group(1)), int(match.group(2)), int(match.group(3)), match.group(4) or "")


def compare_versions(left: str, right: str) -> int:
    """按 SemVer 优先级比较两个版本，返回 -1、0 或 1。"""
    first = parse_version(left)
    second = parse_version(right)
    first_core = (first.major, first.minor, first.patch)
    second_core = (second.major, second.minor, second.patch)
    if first_core != second_core:
        return -1 if first_core < second_core else 1
    if not first.prerelease and not second.prerelease:
        return 0
    if not first.prerelease:
        return 1
    if not second.prerelease:
        return -1
    first_parts = first.prerelease.split(".")
    second_parts = second.prerelease.split(".")
    for first_part, second_part in zip(first_parts, second_parts):
        if first_part == second_part:
            continue
        first_numeric = first_part.isdigit()
        second_numeric = second_part.isdigit()
        if first_numeric and second_numeric:
            return -1 if int(first_part) < int(second_part) else 1
        if first_numeric != second_numeric:
            return -1 if first_numeric else 1
        return -1 if first_part < second_part else 1
    if len(first_parts) == len(second_parts):
        return 0
    return -1 if len(first_parts) < len(second_parts) else 1


def next_base_version(current: str, bump: str) -> str:
    """计算下一个基础版本。

    稳定版正常递增对应位并清零右侧；预发布版（包括 -alpha.<时间戳>）按约定
    先清掉预发布后缀得到 X.Y.Z，不递增核心，再交给调用方加后缀或直接稳定发布。
    """
    version = parse_version(current)
    if bump not in BUMP_RANK:
        raise ReleaseError(f"无效的 bump {bump!r}，只能是 patch、minor 或 major")
    if version.prerelease:
        return version.core
    if bump == "major":
        return f"{version.major + 1}.0.0"
    if bump == "minor":
        return f"{version.major}.{version.minor + 1}.0"
    return f"{version.major}.{version.minor}.{version.patch + 1}"


def parse_now(value: str) -> datetime:
    """解析带时区偏移的 ISO 8601 时间；Z 等价于 +00:00。"""
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ReleaseError(
            f"无法解析时间 {value!r}；需要带时区偏移的 ISO 8601 时间，例如 2026-12-30T01:40:12.345+08:00"
        ) from exc
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ReleaseError(f"时间 {value!r} 缺少时区偏移，例如 +08:00")
    return moment


def _resolve_now(now: Optional[str | datetime]) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, datetime):
        if now.tzinfo is None or now.utcoffset() is None:
            raise ReleaseError("now 必须带时区偏移")
        return now
    return parse_now(now)


def format_timestamp(moment: datetime) -> str:
    """返回北京时间 YYYYMMDDHHMMSSmmm（17 位，三位毫秒）。"""
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ReleaseError("时间必须带时区偏移")
    local = moment.astimezone(BEIJING)
    return local.strftime("%Y%m%d%H%M%S") + f"{local.microsecond // 1000:03d}"


def _read_text(path: Path) -> str:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ReleaseError(f"无法读取 {path}: {exc}") from exc
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ReleaseError(f"{path} 不是 UTF-8 编码") from exc
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _write_text(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except OSError as exc:
        raise ReleaseError(f"无法写入 {path}: {exc}") from exc


def parse_fragment(path: Path) -> Fragment:
    text = _read_text(path)
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ReleaseError(f"{path}: 片段必须以 --- 包裹的 frontmatter 开始")
    closing = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            closing = index
            break
    if closing is None:
        raise ReleaseError(f"{path}: 找不到 frontmatter 的结束标记 ---")
    entries: list[tuple[str, str]] = []
    for line in lines[1:closing]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in stripped:
            raise ReleaseError(f"{path}: frontmatter 行 {stripped!r} 不是 name: bump 格式")
        raw_name, raw_value = stripped.split(":", 1)
        name = raw_name.strip().strip("\"'")
        value = raw_value.strip().strip("\"'")
        if not name:
            raise ReleaseError(f"{path}: frontmatter 里有空的包名")
        entries.append((name, value))
    if not entries:
        raise ReleaseError(f'{path}: frontmatter 为空，需要 "{PACKAGE_NAME}": patch|minor|major')
    if len(entries) > 1:
        names = "、".join(name for name, _ in entries)
        raise ReleaseError(f"{path}: 一个片段只能包含一个包，找到多个：{names}")
    name, bump = entries[0]
    if name != PACKAGE_NAME:
        raise ReleaseError(f"{path}: 未知包 {name!r}，只接受 {PACKAGE_NAME!r}")
    if bump not in BUMP_RANK:
        raise ReleaseError(f"{path}: 无效的 bump {bump!r}，只能是 patch、minor 或 major")
    notes = "\n".join(lines[closing + 1 :]).strip()
    if not notes:
        raise ReleaseError(f"{path}: 发布说明不能为空")
    return Fragment(path=path, bump=bump, notes=notes)


def read_changesets(root: Path) -> list[Fragment]:
    """按文件名顺序读取所有片段；README.md、config.json 和其他非 .md 文件忽略。"""
    directory = Path(root) / CHANGESET_DIR
    if not directory.is_dir():
        return []
    fragments = []
    for path in sorted(directory.iterdir(), key=lambda item: item.name):
        if not path.is_file():
            continue
        if path.name.lower() == "readme.md" or path.name == "config.json":
            continue
        if path.suffix.lower() != ".md":
            continue
        fragments.append(parse_fragment(path))
    return fragments


def highest_bump(fragments: Sequence[Fragment]) -> str:
    if not fragments:
        raise ReleaseError("没有变更片段")
    return max((fragment.bump for fragment in fragments), key=lambda bump: BUMP_RANK[bump])


def _version_from_project_text(text: str, where: str) -> str:
    values: list[str] = []
    in_project = False
    for line in text.splitlines():
        if TABLE_RE.match(line):
            in_project = bool(PROJECT_TABLE_RE.match(line))
            continue
        if not in_project:
            continue
        match = ASSIGNMENT_RE.match(line)
        if match and match.group(1) == "version":
            values.append(match.group(3))
    if len(values) != 1:
        raise ReleaseError(f"{where}: 在 [project] 表中需要恰好一个 version 字段，找到 {len(values)} 个")
    return values[0]


def _version_from_init_text(text: str, where: str) -> str:
    values: list[str] = []
    for line in text.splitlines():
        match = INIT_VERSION_RE.match(line)
        if match:
            values.append(match.group(3))
    if len(values) != 1:
        raise ReleaseError(f"{where}: 需要恰好一个 __version__ 赋值，找到 {len(values)} 个")
    return values[0]


def _lock_packages(text: str) -> tuple[list[str], list[dict]]:
    lines = text.splitlines(keepends=True)
    packages: list[dict] = []
    current: Optional[dict] = None
    top_level = True
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "[[package]]":
            current = {"name": None, "version": None, "version_index": None, "value_span": None}
            packages.append(current)
            top_level = True
            continue
        if current is None:
            continue
        if top_level and stripped.startswith("["):
            top_level = False
            continue
        if not top_level:
            continue
        raw = line.rstrip("\r\n")
        match = ASSIGNMENT_RE.match(raw)
        if not match:
            continue
        key = match.group(1)
        if key == "name" and current["name"] is None:
            current["name"] = match.group(3)
        elif key == "version" and current["version"] is None:
            current["version"] = match.group(3)
            current["version_index"] = index
            current["value_span"] = (match.start(3), match.end(3))
    return lines, packages


def _version_from_lock_text(text: str, where: str) -> str:
    _, packages = _lock_packages(text)
    matches = [package for package in packages if package["name"] == PACKAGE_NAME]
    if len(matches) != 1:
        raise ReleaseError(f'{where}: 需要恰好一个 name = "{PACKAGE_NAME}" 的 [[package]] 块，找到 {len(matches)} 个')
    if matches[0]["version"] is None:
        raise ReleaseError(f'{where}: name = "{PACKAGE_NAME}" 的 [[package]] 块里没有 version')
    return str(matches[0]["version"])


def _ensure_versions_agree(project: str, init: str, lock: str, expected: Optional[str] = None) -> None:
    target = f"，期望 {expected}" if expected is not None else ""
    if project != init or project != lock or (expected is not None and project != expected):
        raise ReleaseError(f"版本不一致：{PYPROJECT}={project}，{INIT_FILE}={init}，{UV_LOCK}={lock}{target}")


def read_project_version(root: str | Path) -> str:
    root = Path(root)
    return _version_from_project_text(_read_text(root / PYPROJECT), str(PYPROJECT))


def read_package_version(root: str | Path) -> str:
    root = Path(root)
    return _version_from_init_text(_read_text(root / INIT_FILE), str(INIT_FILE))


def read_lock_package_version(root: str | Path) -> str:
    root = Path(root)
    return _version_from_lock_text(_read_text(root / UV_LOCK), str(UV_LOCK))


def _read_version_files(root: Path) -> tuple[str, str, str, str]:
    pyproject = _read_text(root / PYPROJECT)
    init = _read_text(root / INIT_FILE)
    lock = _read_text(root / UV_LOCK)
    project_version = _version_from_project_text(pyproject, str(PYPROJECT))
    init_version = _version_from_init_text(init, str(INIT_FILE))
    lock_version = _version_from_lock_text(lock, str(UV_LOCK))
    _ensure_versions_agree(project_version, init_version, lock_version)
    return pyproject, init, lock, project_version


def read_current_version(root: str | Path) -> str:
    """读取当前版本，并要求 pyproject、__init__ 和 uv.lock 三处一致。"""
    return _read_version_files(Path(root))[3]


def _replace_project_version(text: str, version: str) -> str:
    lines = text.splitlines(keepends=True)
    in_project = False
    replaced = 0
    for index, line in enumerate(lines):
        raw = line.rstrip("\r\n")
        if TABLE_RE.match(raw):
            in_project = bool(PROJECT_TABLE_RE.match(raw))
            continue
        if not in_project:
            continue
        match = ASSIGNMENT_RE.match(raw)
        if not match or match.group(1) != "version":
            continue
        replaced += 1
        if replaced > 1:
            raise ReleaseError(f"{PYPROJECT}: [project] 表里有多于一个 version 字段")
        lines[index] = line[: match.start(3)] + version + line[match.end(3) :]
    if replaced != 1:
        raise ReleaseError(f"{PYPROJECT}: [project] 表里找不到 version 字段")
    return "".join(lines)


def _replace_init_version(text: str, version: str) -> str:
    lines = text.splitlines(keepends=True)
    replaced = 0
    for index, line in enumerate(lines):
        raw = line.rstrip("\r\n")
        match = INIT_VERSION_RE.match(raw)
        if not match:
            continue
        replaced += 1
        if replaced > 1:
            raise ReleaseError(f"{INIT_FILE}: 有多于一个 __version__ 赋值")
        lines[index] = line[: match.start(3)] + version + line[match.end(3) :]
    if replaced != 1:
        raise ReleaseError(f"{INIT_FILE}: 找不到 __version__ 赋值")
    return "".join(lines)


def _replace_lock_version(text: str, version: str) -> str:
    lines, packages = _lock_packages(text)
    matches = [package for package in packages if package["name"] == PACKAGE_NAME]
    if len(matches) != 1:
        raise ReleaseError(f'{UV_LOCK}: 需要恰好一个 name = "{PACKAGE_NAME}" 的 [[package]] 块，找到 {len(matches)} 个')
    target = matches[0]
    if target["version_index"] is None or target["value_span"] is None:
        raise ReleaseError(f'{UV_LOCK}: name = "{PACKAGE_NAME}" 的 [[package]] 块里没有 version')
    index = target["version_index"]
    start, end = target["value_span"]
    line = lines[index]
    lines[index] = line[:start] + version + line[end:]
    return "".join(lines)


def _changelog_section(version: str, date_text: str, notes: str) -> str:
    return f"## {version}（{date_text}）\n\n{notes.strip()}\n"


def _find_section(text: str, version: str) -> Optional[tuple[int, int]]:
    lines = text.splitlines(keepends=True)
    heading = re.compile(r"^##\s+" + re.escape(version) + r"(?:$|[\s（(])")
    start = None
    for index, line in enumerate(lines):
        if heading.match(line.rstrip("\r\n")):
            start = index
            break
    if start is None:
        return None
    end = len(lines)
    for index in range(start + 1, len(lines)):
        stripped = lines[index].rstrip("\r\n")
        if stripped.startswith("## ") or stripped.startswith("# "):
            end = index
            break
    return start, end


def _upsert_changelog(existing: Optional[str], version: str, date_text: str, notes: str) -> str:
    section = _changelog_section(version, date_text, notes)
    if existing is None:
        return f"{CHANGELOG_TITLE}\n\n{section}"
    text = existing
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != CHANGELOG_TITLE:
        body = text.lstrip("\n")
        text = f"{CHANGELOG_TITLE}\n\n{body}" if body else f"{CHANGELOG_TITLE}\n\n"
        lines = text.splitlines(keepends=True)
    bounds = _find_section(text, version)
    if bounds is not None:
        start, end = bounds
        prefix = "".join(lines[:start])
        suffix = "".join(lines[end:])
        result = prefix + section
        if suffix:
            result += "\n" + suffix
        return result
    insert_at = 1
    while insert_at < len(lines) and lines[insert_at].strip() == "":
        insert_at += 1
    prefix = "".join(lines[:insert_at])
    if not prefix.endswith("\n\n"):
        prefix = prefix.rstrip("\n") + "\n\n"
    suffix = "".join(lines[insert_at:])
    result = prefix + section
    if suffix:
        result += "\n" + suffix
    return result


def extract_changelog_notes(root: str | Path, version: str) -> str:
    """从 CHANGELOG.md 提取指定版本的段落正文；找不到时抛 ReleaseError。"""
    path = Path(root) / CHANGELOG
    if not path.is_file():
        raise ReleaseError(f"找不到 {CHANGELOG}，无法提取版本 {version} 的发布说明")
    text = _read_text(path)
    bounds = _find_section(text, version)
    if bounds is None:
        raise ReleaseError(f"{CHANGELOG} 中找不到版本 {version} 的发布说明段落")
    lines = text.splitlines(keepends=True)
    return "".join(lines[bounds[0] + 1 : bounds[1]]).strip()


def _apply_release(
    root: Path,
    version: str,
    notes: str,
    date_text: str,
    fragments: Sequence[Fragment],
    keep_changesets: bool,
) -> None:
    pyproject, init, lock, _ = _read_version_files(root)
    new_pyproject = _replace_project_version(pyproject, version)
    new_init = _replace_init_version(init, version)
    new_lock = _replace_lock_version(lock, version)
    _ensure_versions_agree(
        _version_from_project_text(new_pyproject, str(PYPROJECT)),
        _version_from_init_text(new_init, str(INIT_FILE)),
        _version_from_lock_text(new_lock, str(UV_LOCK)),
        expected=version,
    )
    changelog_path = root / CHANGELOG
    existing_changelog = _read_text(changelog_path) if changelog_path.is_file() else None
    new_changelog = _upsert_changelog(existing_changelog, version, date_text, notes)
    _write_text(root / PYPROJECT, new_pyproject)
    _write_text(root / INIT_FILE, new_init)
    _write_text(root / UV_LOCK, new_lock)
    _write_text(changelog_path, new_changelog)
    if not keep_changesets:
        for fragment in fragments:
            try:
                fragment.path.unlink()
            except OSError as exc:
                raise ReleaseError(f"无法删除已消费的变更片段 {fragment.path}: {exc}") from exc


def snapshot(
    root: str | Path,
    *,
    now: Optional[str | datetime] = None,
    keep_changesets: bool = False,
) -> dict[str, str]:
    """发布快照版。没有片段时返回 {"released": "false"} 且不修改任何文件。"""
    root = Path(root)
    fragments = read_changesets(root)
    if not fragments:
        return {"released": "false"}
    current = read_current_version(root)
    bump = highest_bump(fragments)
    base = next_base_version(current, bump)
    moment = _resolve_now(now)
    version = f"{base}-alpha.{format_timestamp(moment)}"
    notes = "\n\n".join(fragment.notes for fragment in fragments)
    _apply_release(root, version, notes, moment.astimezone(BEIJING).strftime("%Y-%m-%d"), fragments, keep_changesets)
    return {
        "released": "true",
        "version": version,
        "tag": f"{PACKAGE_NAME}@{version}",
        "prerelease": "true",
        "channel": "snapshot",
    }


def stable(root: str | Path, *, now: Optional[str | datetime] = None) -> dict[str, str]:
    """发布稳定版：消费片段，或把当前预发布版晋升为稳定版。"""
    root = Path(root)
    fragments = read_changesets(root)
    if fragments:
        current = read_current_version(root)
        bump = highest_bump(fragments)
        version = next_base_version(current, bump)
        moment = _resolve_now(now)
        notes = "\n\n".join(fragment.notes for fragment in fragments)
        _apply_release(root, version, notes, moment.astimezone(BEIJING).strftime("%Y-%m-%d"), fragments, False)
        return {
            "released": "true",
            "version": version,
            "tag": f"{PACKAGE_NAME}@{version}",
            "prerelease": "false",
            "channel": "stable",
        }
    current = read_project_version(root)
    version_info = parse_version(current)
    if version_info.prerelease:
        moment = _resolve_now(now)
        version = version_info.core
        _apply_release(
            root,
            version,
            f"发布稳定版 {version}。",
            moment.astimezone(BEIJING).strftime("%Y-%m-%d"),
            (),
            False,
        )
        return {
            "released": "true",
            "version": version,
            "tag": f"{PACKAGE_NAME}@{version}",
            "prerelease": "false",
            "channel": "stable",
        }
    return {"released": "false"}


def release_version(
    root: str | Path,
    version: str,
    *,
    now: Optional[str | datetime] = None,
    keep_changesets: bool = False,
) -> dict[str, str]:
    """按指定的语义化版本发布，或输入 alpha 按当前版本生成 alpha 快照。"""
    root = Path(root)
    version = version.strip()
    if version.lower() == "alpha":
        return _release_alpha(root, now=now, keep_changesets=keep_changesets)
    parsed = parse_version(version)
    current = read_current_version(root)
    if compare_versions(version, current) <= 0:
        raise ReleaseError(f"新版本 {version} 必须高于当前版本 {current}。")
    fragments = read_changesets(root)
    notes = "\n\n".join(fragment.notes for fragment in fragments) or f"发布版本 {version}。"
    moment = _resolve_now(now)
    _apply_release(
        root,
        version,
        notes,
        moment.astimezone(BEIJING).strftime("%Y-%m-%d"),
        fragments,
        keep_changesets,
    )
    return {
        "released": "true",
        "version": version,
        "tag": f"{PACKAGE_NAME}@{version}",
        "prerelease": "true" if parsed.prerelease else "false",
        "channel": "prerelease" if parsed.prerelease else "stable",
    }


def _release_alpha(
    root: Path,
    *,
    now: Optional[str | datetime] = None,
    keep_changesets: bool = False,
) -> dict[str, str]:
    """生成 alpha 快照版本。

    有片段时按片段最高 bump 计算基础版本；没有片段时沿用当前预发布版本的核心版本，
    当前是稳定版则升 patch。最终版本为 <基础版本>-alpha.<17 位北京时间戳>。
    """
    fragments = read_changesets(root)
    current = read_current_version(root)
    if fragments:
        base = next_base_version(current, highest_bump(fragments))
        notes = "\n\n".join(fragment.notes for fragment in fragments)
    else:
        base = next_base_version(current, "patch")
        notes = ""
    moment = _resolve_now(now)
    version = f"{base}-alpha.{format_timestamp(moment)}"
    if compare_versions(version, current) <= 0:
        raise ReleaseError(f"新版本 {version} 必须高于当前版本 {current}。")
    if not notes:
        notes = f"发布版本 {version}。"
    _apply_release(
        root,
        version,
        notes,
        moment.astimezone(BEIJING).strftime("%Y-%m-%d"),
        fragments,
        keep_changesets,
    )
    return {
        "released": "true",
        "version": version,
        "tag": f"{PACKAGE_NAME}@{version}",
        "prerelease": "true",
        "channel": "snapshot",
    }


def current(root: str | Path) -> dict[str, str]:
    """返回仓库里的版本和它的标签，发布工作流给它打标签。"""
    root = Path(root)
    version = read_current_version(root)
    # 还有片段，说明 main 上有改动没有写进版本；这时打标签，发布说明会少内容。
    pending = read_changesets(root)
    if pending:
        raise ReleaseError(f"还有 {len(pending)} 个变更片段没有写进版本，请先合并更新版本的 PR。")
    return {"version": version, "tag": f"{PACKAGE_NAME}@{version}"}


def write_outputs(fields: dict[str, str], output_file: Optional[str] = None) -> None:
    """把 key=value 追加到 GITHUB_OUTPUT（如设置）和 --output-file（如指定）。"""
    data = ""
    for key, value in fields.items():
        text = str(value)
        if "\n" in text or "\r" in text:
            raise ReleaseError(f"输出 {key} 的值不能包含换行")
        data += f"{key}={text}\n"
    targets: list[Path] = []
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        targets.append(Path(github_output))
    if output_file:
        targets.append(Path(output_file))
    seen = set()
    for path in targets:
        key = str(path.resolve())
        if key in seen:
            continue
        seen.add(key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(data)
        except OSError as exc:
            raise ReleaseError(f"无法写入输出文件 {path}: {exc}") from exc


def _add_common_arguments(parser: argparse.ArgumentParser, *, allow_output: bool) -> None:
    parser.add_argument("--root", default=argparse.SUPPRESS, help="仓库根目录（默认是脚本所在仓库）")
    if allow_output:
        parser.add_argument("--output-file", default=argparse.SUPPRESS, help="另外把 key=value 输出追加到这个文件")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="仓库根目录（默认是脚本所在仓库）")
    parser.add_argument("--output-file", default=None, help="另外把 key=value 输出追加到这个文件")
    subparsers = parser.add_subparsers(dest="command", required=True)

    snapshot_parser = subparsers.add_parser("snapshot", help="用待发布片段生成快照版（-alpha.<北京时间戳>）")
    _add_common_arguments(snapshot_parser, allow_output=True)
    snapshot_parser.add_argument(
        "--now",
        help="发布时间，带时区偏移的 ISO 8601 时间（默认当前时间），例如 2026-12-30T01:40:12.345+08:00",
    )
    snapshot_parser.add_argument("--keep-changesets", action="store_true", help="保留已消费的片段文件")

    stable_parser = subparsers.add_parser("stable", help="发布稳定版，或把当前预发布版晋升为稳定版")
    _add_common_arguments(stable_parser, allow_output=True)
    stable_parser.add_argument(
        "--now",
        help="发布时间，带时区偏移的 ISO 8601 时间（默认当前时间），例如 2026-12-30T01:40:12.345+08:00",
    )

    version_parser = subparsers.add_parser("version", help="按指定的语义化版本发布，或输入 alpha 生成 alpha 快照")
    _add_common_arguments(version_parser, allow_output=True)
    version_parser.add_argument(
        "version",
        help="要发布的语义化版本，例如 1.1.0 或 1.1.0-alpha.20261230014012345；输入 alpha 时按当前版本生成 alpha 快照",
    )
    version_parser.add_argument(
        "--now",
        help="发布时间，带时区偏移的 ISO 8601 时间（默认当前时间），例如 2026-12-30T01:40:12.345+08:00",
    )
    version_parser.add_argument("--keep-changesets", action="store_true", help="保留已消费的片段文件")

    current_parser = subparsers.add_parser("current", help="给出当前版本和它的标签，不改文件")
    _add_common_arguments(current_parser, allow_output=True)

    notes_parser = subparsers.add_parser("notes", help="打印 CHANGELOG.md 中指定版本的发布说明")
    _add_common_arguments(notes_parser, allow_output=False)
    notes_parser.add_argument("--version", required=True, help="要提取的版本号")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = _build_parser()
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        if args.command == "snapshot":
            result = snapshot(root, now=args.now, keep_changesets=args.keep_changesets)
            if result.get("released") == "true":
                print(f"已生成快照版本 {PACKAGE_NAME}@{result['version']}。")
            else:
                print("没有待发布的变更片段（.changeset/*.md），跳过快照发布。")
        elif args.command == "stable":
            result = stable(root, now=args.now)
            if result.get("released") == "true":
                print(f"已生成稳定版本 {PACKAGE_NAME}@{result['version']}。")
            else:
                print("没有待发布的变更片段，当前版本已是稳定版，跳过发布。")
        elif args.command == "version":
            result = release_version(root, args.version, now=args.now, keep_changesets=args.keep_changesets)
            print(f"已生成版本 {PACKAGE_NAME}@{result['version']}。")
        elif args.command == "current":
            result = current(root)
        elif args.command == "notes":
            notes = extract_changelog_notes(root, args.version)
            if notes:
                sys.stdout.write(notes + "\n")
            return 0
        else:
            parser.error(f"未知命令：{args.command}")
            return 2
        write_outputs(result, args.output_file)
        for key, value in result.items():
            print(f"{key}={value}")
        return 0
    except ReleaseError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
