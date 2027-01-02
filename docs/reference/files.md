# 文件与文件夹

运行目录是 `kanshasai-subtitle-renderer.exe` 所在的文件夹；从源码运行时是仓库根目录。

## 发布包里的文件

| 路径 | 内容 |
| --- | --- |
| `kanshasai-subtitle-renderer.exe`、`_internal/` | 控制台程序，两者要放在一起 |
| `subtitles/` | 空文件夹，放[自己的字幕](web-console.md#字幕) |
| `subtitle-renderer/` | 绘制字幕的组件和它的许可。缺少或改动后不显示字幕 |
| `steamvr-overlay/` | SteamVR 组件：SteamVR 面板，以及头显和 VRChat 窗口上的字幕。可以删除，删除后只能在 OBS 或浏览器里显示字幕 |
| `plugin.json`、`panel/` | 给[加载本工具的其他程序](../maintenance/plugin.md)使用。自己运行时用不到 |
| `README.txt` | 简短的使用说明 |
| `LICENSE.txt` | 本软件的许可：MPL-2.0 |

删除 `steamvr-overlay/` 前，先取消勾选[随 SteamVR 自动启动](web-console.md#随-steamvr-自动启动)。

更换新版本时，把 `subtitles` 里的字幕和 `kanshasai-subtitle-renderer.config.json` 复制到新文件夹。

## 工具写入的文件

| 位置 | 内容 |
| --- | --- |
| 运行目录的 `kanshasai-subtitle-renderer.config.json` | [保存的设置](web-console.md#保存的设置) |
| 运行目录的 `subtitles/` | [导入的字幕](web-console.md#导入字幕)。导入期间里面有一个以 `.import-` 开头的临时文件夹，导入结束后删除 |
| `%LocalAppData%\Kanshasai-Subtitle-Renderer\overlay-webview` | SteamVR 组件显示网页时产生的浏览器文件 |
| 临时文件夹里的 `kanshasai-subtitle-renderer-overlay-*` | SteamVR 组件的运行状态，结束后自动删除 |

删除工具时，先关闭控制台，再删除工具的文件夹和 `%LocalAppData%\Kanshasai-Subtitle-Renderer`。

## 只读取的文件

工具读取下面的文件，不修改它们：

| 位置 | 用途 |
| --- | --- |
| `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat` 里最新的 `output_log_*.txt` | 知道你是否在 Live 地图里，以及演出进行到哪里 |
| 同一文件夹的 `config.json` | 找到 VRChat 的缓存位置 |
| 感谢祭 Live 地图的缓存 | 知道开演时间 |

最新的日志按文件名里的时间判断。文件夹里有日期在未来的日志时，工具读不到这次演出的记录，见[演出已经开始，仍然显示“等待开演”](faq.md#演出已经开始仍然显示等待开演)。

日志里的玩家名称和编号不会保留。

### Live 缓存的位置

缓存是 `Cache-WindowsPlayer` 文件夹里的一个 `__data` 文件。在 VRChat 里进入一次感谢祭 Live 地图后才有。默认位置是：

```text
%USERPROFILE%\AppData\LocalLow\VRChat\VRChat\Cache-WindowsPlayer\<文件夹>\<文件夹>\__data
```

VRChat 的 `config.json` 里用 `cache_directory` 改过缓存位置时，自动使用改过的位置。

自动检测不到时，在控制台的“VRChat 缓存位置”里填写完整路径，可以是下面任意一种：

- `Cache-WindowsPlayer` 文件夹，或直接包含它的文件夹；
- Live 地图的 `__data` 文件，或它所在的文件夹；
- VRChat 的 `config.json`，或它所在的文件夹。

## 相关

- [控制台](web-console.md)
- [常见问题](faq.md)
