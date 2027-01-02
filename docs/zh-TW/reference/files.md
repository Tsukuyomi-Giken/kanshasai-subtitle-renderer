# 檔案與資料夾

執行目錄是 `kanshasai-subtitle-renderer.exe` 所在的資料夾；從原始碼執行時是儲存庫根目錄。

## 發布包裡的檔案

| 路徑 | 內容 |
| --- | --- |
| `kanshasai-subtitle-renderer.exe`、`_internal/` | 控制台程式，兩者要放在一起 |
| `subtitles/` | 空資料夾，放[自己的字幕](web-console.md#字幕) |
| `subtitle-renderer/` | 繪製字幕的元件和它的授權。缺少或改動後不顯示字幕 |
| `steamvr-overlay/` | SteamVR 元件：SteamVR 面板，以及頭戴式顯示器和 VRChat 視窗上的字幕。可以刪除，刪除後只能在 OBS 或瀏覽器裡顯示字幕 |
| `plugin.json`、`panel/` | 給[載入本工具的其他程式](../../maintenance/plugin.md)（簡體中文）使用。自己執行時用不到 |
| `README.txt` | 簡短的使用說明 |
| `LICENSE.txt` | 本軟體的授權：MPL-2.0 |

刪除 `steamvr-overlay/` 前，先取消勾選[隨 SteamVR 自動啟動](web-console.md#隨-steamvr-自動啟動)。

更換新版本時，把 `subtitles` 裡的字幕和 `kanshasai-subtitle-renderer.config.json` 複製到新資料夾。

## 工具寫入的檔案

| 位置 | 內容 |
| --- | --- |
| 執行目錄的 `kanshasai-subtitle-renderer.config.json` | [儲存的設定](web-console.md#儲存的設定) |
| 執行目錄的 `subtitles/` | [匯入的字幕](web-console.md#匯入字幕)。匯入期間裡面有一個以 `.import-` 開頭的暫存資料夾，匯入結束後刪除 |
| `%LocalAppData%\Kanshasai-Subtitle-Renderer\overlay-webview` | SteamVR 元件顯示網頁時產生的瀏覽器檔案 |
| 暫存資料夾裡的 `kanshasai-subtitle-renderer-overlay-*` | SteamVR 元件的執行狀態，結束後自動刪除 |

刪除工具時，先關閉控制台，再刪除工具的資料夾和 `%LocalAppData%\Kanshasai-Subtitle-Renderer`。

## 只讀取的檔案

工具讀取下面的檔案，不修改它們：

| 位置 | 用途 |
| --- | --- |
| `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat` 裡最新的 `output_log_*.txt` | 知道你是否在 Live 地圖裡，以及演出進行到哪裡 |
| 同一資料夾的 `config.json` | 找到 VRChat 的快取位置 |
| 感謝祭 Live 地圖的快取 | 知道開演時間 |

最新的記錄檔依檔名裡的時間判斷。資料夾裡有日期在未來的記錄檔時，工具讀不到這次演出的記錄，見[演出已經開始，仍然顯示「等待開演」](faq.md#演出已經開始仍然顯示等待開演)。

記錄檔裡的玩家名稱和編號不會保留。

### Live 快取的位置

快取是 `Cache-WindowsPlayer` 資料夾裡的一個 `__data` 檔案。在 VRChat 裡進入一次感謝祭 Live 地圖後才有。預設位置是：

```text
%USERPROFILE%\AppData\LocalLow\VRChat\VRChat\Cache-WindowsPlayer\<資料夾>\<資料夾>\__data
```

VRChat 的 `config.json` 裡用 `cache_directory` 改過快取位置時，自動使用改過的位置。

自動偵測不到時，在控制台的「VRChat 快取位置」裡填寫完整路徑，可以是下面任何一種：

- `Cache-WindowsPlayer` 資料夾，或直接包含它的資料夾；
- Live 地圖的 `__data` 檔案，或它所在的資料夾；
- VRChat 的 `config.json`，或它所在的資料夾。

## 相關

- [控制台](web-console.md)
- [常見問題](faq.md)
