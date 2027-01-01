# 发布片段

`.changeset/` 里每个 `<slug>.md` 是一段待发布的说明。合并到 `main` 只会保留片段，不会发布。维护者[更新版本](../docs/maintenance/releasing.md#发布步骤)时，片段的说明写入该版本的更新日志，片段随后删除。

## 写片段

在改动所在的同一个 PR 里新建 `.changeset/<slug>.md`（`slug` 用小写英文和连字符）：

```markdown
---
"kanshasai-subtitle-renderer": minor
---

字幕可以调整大小。
```

- 包名只能是 `kanshasai-subtitle-renderer`。一个 PR 可以写多个片段。
- 升位只能是 `patch`、`minor` 或 `major`，怎么选见[版本规范](../docs/maintenance/versioning.md)。多个片段同时存在时取最高级。
- 正文不能为空，会进入 `CHANGELOG.md` 和 GitHub Release 的说明。
- `README.md`、`config.json` 和其他非 `.md` 文件不当作片段。
- 片段格式不对时，发布脚本报错退出，不会发布。

## 本地命令

在仓库根目录运行：

```bash
python scripts/release_changesets.py version 1.1.0
python scripts/release_changesets.py version alpha
python scripts/release_changesets.py snapshot
python scripts/release_changesets.py stable
python scripts/release_changesets.py notes --version 1.1.0
python scripts/release_changesets.py current
```

- `version <版本>` 更新为指定的版本，不看片段的升位；新版本必须高于当前版本。发布前更新版本用的就是这个命令。
- `version alpha` 按片段的最高升位生成快照版；没有片段时也能生成，见[版本规范](../docs/maintenance/versioning.md#快照版)。
- `snapshot` 和 `stable` 按片段的最高升位生成快照版或稳定版。没有片段时，`stable` 把当前的预发布版转为稳定版；其他情况下这两个命令什么也不做。
- `notes` 显示 `CHANGELOG.md` 里某个版本的说明。
- `current` 给出当前版本和它的标签；还有片段没有写进版本时报错。发布工作流用它决定打哪个标签。
- 除 `notes` 和 `current` 外，命令会更新三处版本号和 `CHANGELOG.md`。`version` 和 `snapshot` 可以加 `--keep-changesets` 保留片段。
- `--now` 用带时区偏移的 ISO 8601 时间固定发布时间，例如 `2026-12-30T01:40:12.345+08:00`。
- `--root <目录>` 指定仓库根目录。`--output-file <文件>` 把结果追加到文件；设置了环境变量 `GITHUB_OUTPUT` 时也会追加到那里。
- 脚本只改文件，不运行 git，不联网。

发布步骤见[制作与发布](../docs/maintenance/releasing.md#发布步骤)。
