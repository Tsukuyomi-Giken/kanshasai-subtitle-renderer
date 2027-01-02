# SteamVR 组件

这个文件夹是 `kanshasai-subtitle-renderer-steamvr-overlay.exe` 的 C++ 源码。它是一个 Windows 小程序，有两个用途：

- 在 SteamVR 底部栏放一个 Kanshasai Subtitle Renderer 图标，点开就显示控制台页面；有字幕时，字幕显示在头显视野里。本工具由其他程序启动时没有图标，只显示字幕。
- 不通过 SteamVR 玩时，把字幕显示在 VRChat 窗口上。

它只负责显示和输入，读取字幕、判断演出时间等功能都在控制台里；没有它，控制台和 `/subtitles` 页面照常使用。

- 怎么使用：[在 VR 里使用](../docs/reference/web-console.md#在-vr-里使用)、[字幕](../docs/reference/web-console.md#字幕)
- 怎么构建和修改：[SteamVR 组件](../docs/maintenance/steamvr-overlay.md)
