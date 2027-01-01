# 更新日志

## 2.0.0（2027-01-01）

软件的名字是“感谢祭字幕渲染器！”（Kanshasai Subtitle Renderer）。程序是 `kanshasai-subtitle-renderer.exe`，环境变量以 `KANSHASAI_SUBTITLE_RENDERER_` 开头。启动程序或设置环境变量的脚本要使用这些名字。

## 1.0.0（2027-01-01）

第一个稳定版。在 VRChat 里观看月读感谢祭 Live 时，显示你自己准备的字幕，并自动对准演出时间。

- 用 SteamVR 玩时，字幕显示在头显里；不用 SteamVR 时，字幕显示在电脑的 VRChat 窗口上。
- 也可以在浏览器或 OBS 里显示，背景可以是透明的。
- 自动判断演出进行到哪里。字幕从演出开头计时，或与官方直播录像一致时，不用自己调整时间。
- 支持 `.ass`、`.ssa`、`.srt` 和 `.vtt` 字幕，在浏览器打开的控制台里选择文件就能导入。
- 控制台有简体中文、繁體中文、日本語、English、한국어和 Tiếng Việt，其中韩语和越南语由机器翻译。
- 不修改 VRChat 的文件。

工具不附带字幕，需要 64 位 Windows。下载和使用方法见[快速开始](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/blob/main/docs/guide/getting-started.md)。

## 1.0.0-RC2（2027-01-01）

控制台支持韩语（한국어）和越南语（Tiếng Việt）：默认按浏览器语言显示，可在页面右上角切换。译文由机器翻译。

“选择文件…”和“选择文件夹…”打开的窗口出现在最前面，不再被浏览器挡住。

## 1.0.0-RC1（2027-01-01）

第一个版本。在 VRChat 的月读感谢祭 Live 里显示自己准备的字幕，并自动对准演出时间：

- 用 SteamVR 时，字幕显示在头显里；不用 SteamVR 时，字幕显示在 VRChat 窗口上。
- 也可以在浏览器或 OBS 里打开字幕页面。
- 不修改 VRChat 的文件。
