# 快速開始

本頁從下載開始，到演出時看到字幕為止。

## 準備

- 64 位元 Windows 和 VRChat Windows 用戶端。
- 你自己的字幕檔案：`.ass`、`.ssa`、`.srt` 或 `.vtt`，要求見[字幕檔案的格式](../reference/web-console.md#字幕檔案的格式)。

不需要安裝 Python，也不需要系統管理員身分。

## 下載和解壓縮

從 [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases) 下載 `kanshasai-subtitle-renderer@<版本>-windows-x64.7z`，用 7-Zip 等支援 7z 的工具解壓縮到一般資料夾，例如「下載」。不要放在 `C:\Program Files` 這類受保護的位置，在那裡無法儲存設定。

解壓縮後得到 `kanshasai-subtitle-renderer` 資料夾，裡面的內容見[發布包裡的檔案](../reference/files.md#發布包裡的檔案)。

## 啟動

1. 按兩下 `kanshasai-subtitle-renderer.exe`。會出現一個命令列視窗，然後瀏覽器開啟控制台。沒有自動開啟時，手動開啟 `http://127.0.0.1:17842/`。
2. 演出結束前不要關閉命令列視窗，關閉後字幕也會停止。控制台頁面可以關閉。

戴著頭戴式顯示器時，也可以點 SteamVR 底部列的 Kanshasai Subtitle Renderer 圖示開啟控制台，見[在 VR 裡使用](../reference/web-console.md#在-vr-裡使用)。

## 匯入字幕

1. 在控制台點「選擇檔案…」，選擇字幕檔案，可以一次選好幾個；也可以把檔案直接拖曳到「匯入字幕」上。字幕另外附有字型檔案時，把字幕和字型一起選取，或者匯入裝著它們的資料夾或 `.zip` 壓縮檔。沒有附字型也能顯示，見[字型](../reference/web-console.md#字型)。
2. 出現「已匯入 1 份字幕」後，確認「偵測到以下字幕」裡選取的是要看的那一份。有多種語言時，可以只選一種。

匯入失敗時，展開「字幕檔案要求」對照檢查，具體原因寫在命令列視窗裡。哪些檔案會複製，見[匯入字幕](../reference/web-console.md#匯入字幕)。

## 觀看演出

在 VRChat 裡進入感謝祭 Live 地圖，等待開演。第一次進入時，VRChat 會先下載地圖。

演出開始後，字幕自動出現：

- 透過 SteamVR 玩時，在頭戴式顯示器的視野裡，隨頭部移動。
- 不透過 SteamVR 玩時，在 VRChat 視窗上，隨視窗移動，不影響滑鼠和鍵盤操作。

控制台頂端的狀態會依序顯示「等待進入 Live 地圖」「等待開演，還有 …」和「演出進行中」。各種狀態的意思見[執行狀態](../reference/web-console.md#執行狀態)。

演出開始後仍然沒有字幕時，看[常見問題](../reference/faq.md#演出開始了沒有字幕)。

## 官方場次

點控制台底部的「關於此軟體」，「官方場次」裡依你電腦的時區列出全部場次。

## 在 OBS 裡顯示

新增瀏覽器來源，位址填 `http://127.0.0.1:17842/subtitles?transparent=1`。控制台換了連接埠時，改成「狀態詳情」裡「主控台位址」的連接埠。

## 下一步

- 頁面、設定和顯示字幕的條件：[控制台](../reference/web-console.md)
- 製作帶有名稱、作者和多種語言的字幕包：[字幕包與字幕格式](../../maintenance/subtitles.md)（簡體中文）
