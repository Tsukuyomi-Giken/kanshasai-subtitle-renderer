# 制作与发布

发布包由 GitHub Actions 在 Windows 上构建。版本和标签的写法见[版本规范](versioning.md)。

## 发布内容

| 附件 | 内容 |
| --- | --- |
| `kanshasai-subtitle-renderer@<版本>-windows-x64.7z` | 发布包，解压后得到 `kanshasai-subtitle-renderer/` 文件夹 |
| `SHA256SUMS.txt` | 发布包的 SHA-256，格式为 `<sha256>  <文件名>` |

`kanshasai-subtitle-renderer/` 里只有这些内容：

| 路径 | 内容 |
| --- | --- |
| `kanshasai-subtitle-renderer.exe` | 程序。控制台的页面、静态资源和翻译都内嵌在里面 |
| `_internal/` | PyInstaller 收集的 Python 运行库和依赖 |
| `steamvr-overlay/` | [SteamVR 组件](steamvr-overlay.md) |
| `subtitle-renderer/` | [字幕渲染器](subtitles.md#字幕渲染器)和它的许可说明 |
| `subtitles/` | 空文件夹，用户把自己的字幕放在这里 |
| `plugin.json` | 给[加载本工具的其他程序](plugin.md)看的说明，打包时生成 |
| `panel/` | “字幕”一栏的页面组件：`panel.js`、`panel.css` 和 `messages.js`，和内嵌在 exe 里的是同一份 |
| `README.txt` | 使用说明，来自 `packaging/README.txt` |
| `LICENSE.txt` | 许可全文，来自仓库根目录的 `LICENSE` |

字幕是第三方内容，不随发布包提供。

## 发布步骤

只有 [release.yml](../../.github/workflows/release.yml) 会发布，而且只能由维护者手动运行。合并 PR、推送 `main` 或推送标签都不会发布。

1. 确认要发布的改动都有[发布片段](../../.changeset/README.md)。
2. 更新版本。`main` 受保护，版本只能通过 PR 进入：
   1. 新建分支，在仓库根目录运行 `python scripts/release_changesets.py version <版本>`：
      - 填稳定候选版的版本号，例如 `1.0.0-RC2`；
      - 填版本号（例如 `1.0.0`）就是这个版本。它必须高于当前版本。命令不看片段的升位，所以填写前先按片段的最高升位算出版本号；
      - 填 `alpha` 生成[快照版](versioning.md#快照版)。
   2. 命令更新三处版本号和 `CHANGELOG.md`，删除用过的片段。提交这些改动，标题写 `chore(release): kanshasai-subtitle-renderer@<版本>`，开 PR 并合并。
3. 在 Actions 里运行 **Release Kanshasai Subtitle Renderer**，分支选择 `main`。工作流给 `main` 上的版本打标签并推送标签，不向 `main` 推送。标签已经存在，或还有片段没有写进版本时停止。
4. 工作流检出这个标签，在 `windows-latest` 上构建、检查并打包，然后创建 GitHub Release。说明取自 `CHANGELOG.md` 里这个版本的段落。

没有片段也可以更新版本，更新日志里会写“发布版本 X。”。

构建失败时可以重新运行失败的作业。Release 已经存在时，只更新标题、预发行标记和附件，不改说明。

## 本地构建

需要 64 位 Windows、Python 3.12、uv、7-Zip，以及[编译 SteamVR 组件的工具](steamvr-overlay.md#构建)。在仓库根目录运行：

```powershell
uv sync --locked --python 3.12
uv run python packaging/build_overlay.py
ctest --test-dir steamvr-overlay/build --build-config Release --output-on-failure --no-tests=error
uv run python packaging/build_renderer.py
uv run pyinstaller --noconfirm --clean --distpath dist --workpath build packaging/kanshasai-subtitle-renderer.spec
uv run python packaging/package_release.py package --require-overlay
```

结果在 `dist/release/`。

- 不需要 SteamVR 组件时，跳过 `build_overlay.py` 和 `ctest`，并去掉 `--require-overlay`。`steamvr-overlay/dist/` 不存在时，发布包里就没有 `steamvr-overlay/`。
- `build_renderer.py` 从 npm 下载固定版本的包，核对后生成 `subtitle-renderer/`。
- 找不到 7-Zip 时，把环境变量 `KANSHASAI_SUBTITLE_RENDERER_7Z` 设为 `7z.exe` 的完整路径。
- `--tag "kanshasai-subtitle-renderer@<版本>"` 另外核对标签和版本是否一致，发布工作流会使用它。
- `--skip-self-check` 不运行 exe，只用于不能运行它的环境。

## 打包时的检查

`package_release.py` 在打包前检查：

- `pyproject.toml` 和 `__init__.py` 的版本一致；
- `kanshasai_subtitle_renderer/embedded_web.py` 与页面源文件一致；
- 顶层没有[上表](#发布内容)以外的文件，`README.txt` 与源文件相同；
- `steamvr-overlay/` 正好是规定的 5 个文件，`subtitle-renderer/` 正好是核对过的文件，`subtitles/` 是空的；
- `plugin.json` 里的版本是程序的版本，`panel/` 正好是 `static/panel/` 里的文件；
- `_internal/` 里没有单独存放的页面、静态资源或翻译；
- `kanshasai-subtitle-renderer.exe --self-check` 通过；
- exe 能启动控制台，`/api/status` 和 `/api/subtitles` 有正确的回答，并且能结束。

打包后再检查压缩包里的路径，解压一次，对解压出的文件重复上面关于文件的检查。

这些检查不包括 SteamVR、VRChat 和头显里的显示。稳定版发布前，要用发布包里的 exe 在实际环境里试一次。

## 相关

- [开发与测试](development.md)
- [SteamVR 组件](steamvr-overlay.md)
- [被其他程序加载](plugin.md)
- [版本规范](versioning.md)
- [发布片段](../../.changeset/README.md)
