# 感谢祭字幕渲染器！（Kanshasai Subtitle Renderer）

**简体中文** | [繁體中文](docs/zh-TW/README.md) | [日本語](docs/ja/README.md) | [English](docs/en/README.md) | [한국어](docs/ko/README.md) | [Tiếng Việt](docs/vi/README.md)

在 VRChat 里观看月读感谢祭 Live 时，显示你自己准备的字幕，并自动对准演出时间。

- 通过 SteamVR 玩时，字幕显示在头显里。
- 不通过 SteamVR 玩时，字幕显示在 VRChat 窗口上。
- 也可以在浏览器或 OBS 里显示，背景可以是透明的。

工具只读取 VRChat 的日志和 Live 地图的缓存，不修改 VRChat 的文件。

工具不附带字幕，要自己准备。

其他程序也可以启动本工具，并在自己的页面里显示“字幕”一栏，见[被其他程序加载](docs/maintenance/plugin.md)。

## 需要什么

- 64 位 Windows 和 VRChat Windows 客户端。
- 你自己的字幕文件：`.ass`、`.ssa`、`.srt` 或 `.vtt`，要求见[字幕文件的格式](docs/reference/web-console.md#字幕文件的格式)。
- 在头显或 VRChat 窗口上显示时，需要 [WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/)。Windows 11 自带，Windows 10 通常也已安装。
- 在头显里显示时，还需要通过 SteamVR 运行 VRChat。

## 快速开始

1. 从 [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases) 下载 `kanshasai-subtitle-renderer@<版本>-windows-x64.7z`，用 7-Zip 解压到普通文件夹，例如“下载”。
2. 运行 `kanshasai-subtitle-renderer.exe`。浏览器会打开控制台，演出结束前不要关闭命令窗口。
3. 在“字幕”一栏点“选择文件…”，导入字幕文件。
4. 在 VRChat 里进入感谢祭 Live 地图。演出开始后，字幕自动出现。

每一步会看到什么，见[快速开始](docs/guide/getting-started.md)。

## 文档

完整目录见[文档目录](docs/README.md)。常用入口：

- [快速开始](docs/guide/getting-started.md)
- [控制台](docs/reference/web-console.md)：页面、设置、显示字幕的条件和接口
- [常见问题](docs/reference/faq.md)
- [字幕包与字幕格式](docs/maintenance/subtitles.md)：制作字幕包
- [开发与测试](docs/maintenance/development.md)

## 从源码运行

需要 Python 3.9 以上和 [uv](https://docs.astral.sh/uv/)。在仓库根目录运行：

```powershell
uv sync
uv run python packaging/build_renderer.py
uv run python -m kanshasai_subtitle_renderer
```

导入的字幕放在仓库根目录的 `subtitles` 文件夹里。要在头显或 VRChat 窗口上显示字幕，还要[构建 SteamVR 组件](docs/maintenance/steamvr-overlay.md#构建)。

## 目录

| 路径 | 内容 |
| --- | --- |
| [`kanshasai_subtitle_renderer/`](kanshasai_subtitle_renderer/) | 控制台：Python 程序、页面和翻译 |
| [`steamvr-overlay/`](steamvr-overlay/) | SteamVR 组件：在头显和 VRChat 窗口上显示字幕的 Windows 程序（C++） |
| [`packaging/`](packaging/) | 构建和打包脚本、发布包附带的说明、完整的标题字体 |
| [`scripts/`](scripts/) | 更新版本号和更新日志的脚本 |
| [`.changeset/`](.changeset/README.md) | 待发布的说明 |
| [`tests/`](tests/) | 测试 |
| [`docs/`](docs/README.md) | 文档 |

## 许可

Copyright (C) 2027 月读技研（Tsukuyomi-Giken）× 上海辉夜幻乐团（Team Shanghai Kaguya）

“感谢祭字幕渲染器！”是开源软件，按 [Mozilla 公共许可证 2.0 版](LICENSE)（MPL-2.0）发布，不提供任何担保。

随工具分发的其他组件各有自己的许可：

| 组件 | 许可 |
| --- | --- |
| 字幕渲染器（JASSUB） | [`packaging/subtitle-renderer/LICENSES.txt`](packaging/subtitle-renderer/LICENSES.txt) |
| SteamVR 组件用到的 OpenVR 和 WebView2 | 发布包里的 `steamvr-overlay/LICENSES.txt`，见 [SteamVR 组件](docs/maintenance/steamvr-overlay.md) |
| 标题字体 Kaguya Pop Sans | [`OFL.txt`](kanshasai_subtitle_renderer/static/fonts/OFL.txt) |
