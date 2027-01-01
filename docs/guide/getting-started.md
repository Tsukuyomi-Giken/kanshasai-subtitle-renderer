# 快速开始

本页从下载开始，到演出时看到字幕为止。

## 准备

- 64 位 Windows 和 VRChat Windows 客户端。
- 你自己的字幕文件：`.ass`、`.ssa`、`.srt` 或 `.vtt`，要求见[字幕文件的格式](../reference/web-console.md#字幕文件的格式)。

不需要安装 Python，也不需要管理员身份。

## 下载和解压

从 [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases) 下载 `kanshasai-subtitle-renderer@<版本>-windows-x64.7z`，用 7-Zip 等支持 7z 的工具解压到普通文件夹，例如“下载”。不要放在 `C:\Program Files` 这类受保护的位置，在那里保存不了设置。

解压后得到 `kanshasai-subtitle-renderer` 文件夹，里面的内容见[发布包里的文件](../reference/files.md#发布包里的文件)。

## 启动

1. 双击 `kanshasai-subtitle-renderer.exe`。会出现一个命令窗口，然后浏览器打开控制台。没有自动打开时，手动访问 `http://127.0.0.1:17842/`。
2. 演出结束前不要关闭命令窗口，关闭后字幕也会停止。控制台页面可以关闭。

戴着头显时，也可以点 SteamVR 底部栏的 Kanshasai Subtitle Renderer 图标打开控制台，见[在 VR 里使用](../reference/web-console.md#在-vr-里使用)。

## 导入字幕

1. 在控制台的“字幕”一栏点“选择文件…”，选择字幕文件，可以一次选几个；也可以把文件直接拖到“导入字幕”上。字幕另外带有字体文件时，把字幕和字体一起选中，或者导入装着它们的文件夹或 `.zip` 压缩包。没有带字体也能显示，见[字体](../reference/web-console.md#字体)。
2. 出现“已导入 1 份字幕”后，确认“检测到这些字幕文件”里选中的是要看的那一份。有多种语言时，可以只选一种。

导入失败时，展开“字幕文件要求”对照检查，具体原因写在命令窗口里。哪些文件会复制，见[导入字幕](../reference/web-console.md#导入字幕)。

## 观看演出

在 VRChat 里进入感谢祭 Live 地图，等待开演。第一次进入时，VRChat 会先下载地图。

演出开始后，字幕自动出现：

- 通过 SteamVR 玩时，在头显视野里，随头部移动。
- 不通过 SteamVR 玩时，在 VRChat 窗口上，随窗口移动，不影响鼠标和键盘操作。

控制台顶部的状态会依次显示“等待进入 Live 地图”“等待开演，还有 …”和“演出进行中”。各种状态的意思见[运行状态](../reference/web-console.md#运行状态)。

演出开始后仍然没有字幕时，看[常见问题](../reference/faq.md#演出开始了没有字幕)。

## 官方场次

点控制台底部的“关于此软件”，“官方场次”里按你电脑的时区列出全部场次。

## 在 OBS 里显示

添加浏览器源，地址填 `http://127.0.0.1:17842/subtitles?transparent=1`。控制台换了端口时，改成“状态详情”里“控制台地址”的端口。

## 下一步

- 页面、设置和显示字幕的条件：[控制台](../reference/web-console.md)
- 制作带名称、作者和多种语言的字幕包：[字幕包与字幕格式](../maintenance/subtitles.md)
