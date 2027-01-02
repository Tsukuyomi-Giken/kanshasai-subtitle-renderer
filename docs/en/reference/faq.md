# FAQ

### The show has started but there are no subtitles

First look at the status at the top of the console:

- “The show is on”: the subtitles are already being timed. Check “Where the subtitles show” and “SteamVR component” in [Conditions for showing subtitles](web-console.md#conditions-for-showing-subtitles). You can also open, in a browser, the page at the console address followed by `/subtitles`. If subtitles appear there, the subtitle file is fine.
- “Waiting for you to enter the Live world”: see [You are in the Live world, but the status is still “Waiting for you to enter the Live world”](#you-are-in-the-live-world-but-the-status-is-still-waiting-for-you-to-enter-the-live-world).
- “Cannot read the Live cache”: see [The Live cache shows “Not found”](#the-live-cache-shows-not-found).
- “Waiting for the show to start”, with no countdown: see [The show has started, but the status is still “Waiting for the show to start”](#the-show-has-started-but-the-status-is-still-waiting-for-the-show-to-start).
- Any other status: follow the explanation in [Status](web-console.md#status).

If there are still no subtitles, go through [Conditions for showing subtitles](web-console.md#conditions-for-showing-subtitles) from top to bottom.

### You are in the Live world, but the status is still “Waiting for you to enter the Live world”

Expand “Status details”:

1. “VRChat” is “Not running”: VRChat is not running on this computer.
2. “Live cache” is “Not found” or “Unrecognized version”: see [The Live cache shows “Not found”](#the-live-cache-shows-not-found).
3. Both are fine: wait until the world has finished loading. If nothing changes, enter the world again.

### The show has started, but the status is still “Waiting for the show to start”

Most likely VRChat's log folder contains a log dated in the future. The tool reads the newest log, judged by the time in the file name, so it keeps reading that one and never sees the records of this show. Such a log is left behind when VRChat was run while the computer's clock was set to a future time.

1. Open `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat`.
2. Delete every `output_log_*.txt` whose file name has a time later than now.

You do not need to restart the console afterwards. The status updates by itself.

### The Live cache shows “Not found”

Check these in order:

1. You have not entered the Kanshasai Live world yet. Enter it once and VRChat downloads it.
2. VRChat's cache is not in the default location. Enter the [VRChat cache location](files.md#location-of-the-live-cache) in “Advanced settings”.
3. There are several caches of the Live world, and the tool does not know which one to use. In “VRChat cache location”, enter the full path of the `__data` file you want to use.
4. The Live world has been updated. You need a version that supports the new world. Look for one on [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases).

If it shows “Unrecognized version”, clear the cache of this world in VRChat, then enter the world again to download it.

### The subtitles do not match the show

The timing of the subtitle file must meet “Subtitle timing” in [Conditions for showing subtitles](web-console.md#conditions-for-showing-subtitles). For subtitles timed in another way, you can [state the timing](../../maintenance/subtitles.md#对准时间) (Simplified Chinese).

### The subtitles have boxes in them

The computer's default font does not have these characters. See [Fonts](web-console.md#fonts).

### The subtitles show “This file cannot be used.”

The command window gives the reason. Common ones are a wrong encoding, an incomplete format, or several subtitle files in one folder. For the requirements, see [Subtitle file format](web-console.md#subtitle-file-format) and [Where to put the files](web-console.md#where-to-put-the-files).

### There is no icon in SteamVR

When another program started this tool, there is no icon, and the interface is in that program. In other cases, you can use the console in the browser in the meantime, and then check these in order:

1. SteamVR is running, and the command window has not been closed. Right after SteamVR starts, wait a few seconds.
2. The `steamvr-overlay` folder next to `kanshasai-subtitle-renderer.exe` is complete. If it is not, extract the release package again. When running from source, you need to [build it yourself](../../maintenance/steamvr-overlay.md#构建) (Simplified Chinese).
3. The computer has the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). If it does not, download it from the Microsoft website and choose the Evergreen installer.
4. No [environment variable](web-console.md#environment-variables) that turns the component off is set.
5. The console is not running as administrator. Close the command window, then double-click `kanshasai-subtitle-renderer.exe` to run it again.

### Do I need to run it as administrator

No, and do not do it: when the tool runs as administrator, there are no subtitles in the headset or on the VRChat window.

If a message says “no permission”, move the tool's folder to an ordinary location, for example Downloads.

### Does it modify VRChat

No. The tool only reads VRChat's log and cache, see [Files that are only read](files.md#files-that-are-only-read). The subtitles on the VRChat window are a separate window placed on top of it. Nothing is injected into VRChat, and its memory is not read.
