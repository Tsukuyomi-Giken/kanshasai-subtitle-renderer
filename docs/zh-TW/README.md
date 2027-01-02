# 感謝祭字幕渲染器！（Kanshasai Subtitle Renderer）

[简体中文](../../README.md) | **繁體中文** | [日本語](../ja/README.md) | [English](../en/README.md) | [한국어](../ko/README.md) | [Tiếng Việt](../vi/README.md)

在 VRChat 裡觀看月讀感謝祭 Live 時，顯示你自己準備的字幕，並自動對準演出時間。

- 透過 SteamVR 玩時，字幕顯示在頭戴式顯示器裡。
- 不透過 SteamVR 玩時，字幕顯示在 VRChat 視窗上。
- 也可以在瀏覽器或 OBS 裡顯示，背景可以是透明的。

工具只讀取 VRChat 的記錄檔和 Live 地圖的快取，不修改 VRChat 的檔案。

工具不附帶字幕，要自己準備。

其他程式也可以啟動本工具，並在自己的頁面裡顯示「字幕」一欄，見[被其他程式載入](../maintenance/plugin.md)（簡體中文）。

## 需要什麼

- 64 位元 Windows 和 VRChat Windows 用戶端。
- 你自己的字幕檔案：`.ass`、`.ssa`、`.srt` 或 `.vtt`，要求見[字幕檔案的格式](reference/web-console.md#字幕檔案的格式)。
- 在頭戴式顯示器或 VRChat 視窗上顯示時，需要 [WebView2 執行階段](https://developer.microsoft.com/microsoft-edge/webview2/)。Windows 11 已內建，Windows 10 通常也已安裝。
- 在頭戴式顯示器裡顯示時，還需要透過 SteamVR 執行 VRChat。

## 快速開始

1. 從 [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases) 下載 `kanshasai-subtitle-renderer@<版本>-windows-x64.7z`，用 7-Zip 解壓縮到一般資料夾，例如「下載」。
2. 執行 `kanshasai-subtitle-renderer.exe`。瀏覽器會開啟控制台，演出結束前不要關閉命令列視窗。
3. 在「字幕」一欄點「選擇檔案…」，匯入字幕檔案。
4. 在 VRChat 裡進入感謝祭 Live 地圖。演出開始後，字幕自動出現。

每一步會看到什麼，見[快速開始](guide/getting-started.md)。

## 說明文件

完整目錄見[說明文件目錄](../README.md)（簡體中文）。常用入口：

- [快速開始](guide/getting-started.md)
- [控制台](reference/web-console.md)：頁面、設定、顯示字幕的條件和 API
- [常見問題](reference/faq.md)
- [字幕包與字幕格式](../maintenance/subtitles.md)（簡體中文）：製作字幕包
- [開發與測試](../maintenance/development.md)（簡體中文）

## 從原始碼執行

需要 Python 3.9 以上和 [uv](https://docs.astral.sh/uv/)。在儲存庫根目錄執行：

```powershell
uv sync
uv run python packaging/build_renderer.py
uv run python -m kanshasai_subtitle_renderer
```

匯入的字幕放在儲存庫根目錄的 `subtitles` 資料夾裡。要在頭戴式顯示器或 VRChat 視窗上顯示字幕，還要[建置 SteamVR 元件](../maintenance/steamvr-overlay.md#构建)（簡體中文）。

## 目錄

| 路徑 | 內容 |
| --- | --- |
| [`kanshasai_subtitle_renderer/`](../../kanshasai_subtitle_renderer/) | 控制台：Python 程式、頁面和翻譯 |
| [`steamvr-overlay/`](../../steamvr-overlay/) | SteamVR 元件：在頭戴式顯示器和 VRChat 視窗上顯示字幕的 Windows 程式（C++） |
| [`packaging/`](../../packaging/) | 建置和打包腳本、發布包附帶的說明、完整的標題字型 |
| [`scripts/`](../../scripts/) | 更新版本號和更新紀錄的腳本 |
| [`.changeset/`](../../.changeset/README.md)（簡體中文） | 待發布的說明 |
| [`tests/`](../../tests/) | 測試 |
| [`docs/`](../README.md)（簡體中文） | 說明文件 |

## 授權

Copyright (C) 2027 月讀技研（Tsukuyomi-Giken）× 上海輝夜幻樂團（Team Shanghai Kaguya）

「感謝祭字幕渲染器！」是開源軟體，依 [Mozilla 公共授權條款 2.0 版](../../LICENSE)（MPL-2.0）發布，不提供任何擔保。

隨工具散布的其他元件各有自己的授權：

| 元件 | 授權 |
| --- | --- |
| 字幕渲染器（JASSUB） | [`packaging/subtitle-renderer/LICENSES.txt`](../../packaging/subtitle-renderer/LICENSES.txt) |
| SteamVR 元件用到的 OpenVR 和 WebView2 | 發布包裡的 `steamvr-overlay/LICENSES.txt`，見 [SteamVR 元件](../maintenance/steamvr-overlay.md)（簡體中文） |
| 標題字型 Kaguya Pop Sans | [`OFL.txt`](../../kanshasai_subtitle_renderer/static/fonts/OFL.txt) |
