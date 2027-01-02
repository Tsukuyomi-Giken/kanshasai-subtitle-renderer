# 常见问题

### 演出开始了没有字幕

先看控制台顶部的状态：

- 是“演出进行中”：字幕已经在计时。检查[显示字幕的条件](web-console.md#显示字幕的条件)里的“显示位置”和“SteamVR 组件”。也可以在浏览器打开控制台地址后面加 `/subtitles` 的页面，那里有字幕时，说明字幕文件没有问题。
- 是“等待进入 Live 地图”：见[已经在 Live 地图里，仍然显示“等待进入 Live 地图”](#已经在-live-地图里仍然显示等待进入-live-地图)。
- 是“无法读取 Live 缓存”：见[Live 缓存显示“未找到”](#live-缓存显示未找到)。
- 是“等待开演”，没有倒计时：见[演出已经开始，仍然显示“等待开演”](#演出已经开始仍然显示等待开演)。
- 是其他状态：按[运行状态](web-console.md#运行状态)里的说明处理。

仍然没有字幕时，把[显示字幕的条件](web-console.md#显示字幕的条件)从上到下检查一遍。

### 已经在 Live 地图里，仍然显示“等待进入 Live 地图”

展开“状态详情”：

1. “VRChat”是“未运行”：VRChat 没有在这台电脑上运行。
2. “Live 缓存”是“未找到”或“未识别版本”：见[Live 缓存显示“未找到”](#live-缓存显示未找到)。
3. 两项都正常：等地图载入完。仍然没有变化时，重新进入地图。

### 演出已经开始，仍然显示“等待开演”

多半是 VRChat 的日志文件夹里有日期在未来的日志。工具按文件名里的时间读最新的一份日志，所以一直读那一份，看不到这次演出的记录。把电脑时间调到未来以后运行过 VRChat，就会留下这样的日志。

1. 打开 `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat`。
2. 删除文件名里的时间晚于现在的 `output_log_*.txt`。

删除后不用重启控制台，状态会自动更新。

### Live 缓存显示“未找到”

依次检查：

1. 还没有进入过感谢祭 Live 地图。进入一次，VRChat 就会下载。
2. VRChat 的缓存不在默认位置。在“高级设置”里填写[VRChat 缓存位置](files.md#live-缓存的位置)。
3. 有几份 Live 地图的缓存，工具不知道用哪一份。在“VRChat 缓存位置”里填写要用的那个 `__data` 文件的完整路径。
4. Live 地图更新了。需要支持新地图的版本，到 [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases) 查看。

显示“未识别版本”时，在 VRChat 里清除这张地图的缓存，再重新进入地图下载。

### 字幕和演出对不上

字幕文件的时间要符合[显示字幕的条件](web-console.md#显示字幕的条件)里的“字幕的时间”。按其他方式计时的字幕，可以[写明时间](../maintenance/subtitles.md#对准时间)。

### 字幕里有方框

电脑的默认字体里没有这些字。见[字体](web-console.md#字体)。

### 字幕显示“文件无法使用”

命令窗口里写出了原因。常见的是编码不对、格式不完整，或文件夹里有几份字幕文件。要求见[字幕文件的格式](web-console.md#字幕文件的格式)和[放在哪里](web-console.md#放在哪里)。

### SteamVR 里没有图标

可以先用浏览器里的控制台。然后依次检查：

1. SteamVR 正在运行，命令窗口也没有关闭。SteamVR 刚启动时等几秒。
2. `kanshasai-subtitle-renderer.exe` 旁边的 `steamvr-overlay` 文件夹是完整的。不完整时重新解压发布包；从源码运行时需要[自己构建](../maintenance/steamvr-overlay.md#构建)。
3. 电脑装有 [WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/)。没有时从微软网站下载，选择 Evergreen（常青）安装程序。
4. 没有设置关闭组件的[环境变量](web-console.md#环境变量)。
5. 没有以管理员身份运行控制台。关闭命令窗口，直接双击 `kanshasai-subtitle-renderer.exe` 重新运行。

### 需要以管理员身份运行吗

不需要，也不要这样做：以管理员身份运行时，头显和 VRChat 窗口上都没有字幕。

提示“权限不足”时，把工具的文件夹移到普通位置，例如“下载”。

### 会修改 VRChat 吗

不会。工具只读取 VRChat 的日志和缓存，见[只读取的文件](files.md#只读取的文件)。VRChat 窗口上的字幕是盖在上面的另一个窗口，不注入 VRChat，也不读取它的内存。
