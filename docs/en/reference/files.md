# Files and folders

The tool folder is the folder that contains `kanshasai-subtitle-renderer.exe`. When running from source, it is the repository root.

## Files in the release package

| Path | Contents |
| --- | --- |
| `kanshasai-subtitle-renderer.exe`, `_internal/` | The console program. The two must stay together |
| `subtitles/` | An empty folder for [your own subtitles](web-console.md#subtitles) |
| `subtitle-renderer/` | The component that draws the subtitles, and its licenses. If it is missing or changed, no subtitles are shown |
| `steamvr-overlay/` | The SteamVR component: the SteamVR panel, and the subtitles in the headset and on the VRChat window. You can delete it. After that, subtitles can only be shown in OBS or a browser |
| `plugin.json`, `panel/` | For [other programs that load this tool](../../maintenance/plugin.md) (Simplified Chinese). Not needed when you run the tool yourself |
| `README.txt` | Short instructions |
| `LICENSE.txt` | The license of this software: MPL-2.0 |

Before you delete `steamvr-overlay/`, untick [Start with SteamVR](web-console.md#start-with-steamvr).

When you change to a new version, copy the subtitles in `subtitles` and `kanshasai-subtitle-renderer.config.json` to the new folder.

## Files the tool writes

| Location | Contents |
| --- | --- |
| `kanshasai-subtitle-renderer.config.json` in the tool folder | [Saved settings](web-console.md#saved-settings) |
| `subtitles/` in the tool folder | [Imported subtitles](web-console.md#import-subtitles). During an import it holds a temporary folder whose name starts with `.import-`, which is deleted when the import ends |
| `%LocalAppData%\Kanshasai-Subtitle-Renderer\overlay-webview` | Browser files created when the SteamVR component shows web pages |
| `kanshasai-subtitle-renderer-overlay-*` in the temporary folder | The running state of the SteamVR component, deleted automatically when it ends |

To remove the tool, close the console first, then delete the tool's folder and `%LocalAppData%\Kanshasai-Subtitle-Renderer`.

## Files that are only read

The tool reads the files below and does not change them:

| Location | Purpose |
| --- | --- |
| The newest `output_log_*.txt` in `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat` | To know whether you are in the Live world, and how far the show has got |
| `config.json` in the same folder | To find VRChat's cache location |
| The cache of the Kanshasai Live world | To know when the show starts |

The newest log is judged by the time in the file name. If the folder contains a log dated in the future, the tool cannot read the records of this show, see [The show has started, but the status is still “Waiting for the show to start”](faq.md#the-show-has-started-but-the-status-is-still-waiting-for-the-show-to-start).

Player names and IDs in the log are not kept.

### Location of the Live cache

The cache is a `__data` file inside the `Cache-WindowsPlayer` folder. It exists only after you have entered the Kanshasai Live world once in VRChat. The default location is:

```text
%USERPROFILE%\AppData\LocalLow\VRChat\VRChat\Cache-WindowsPlayer\<folder>\<folder>\__data
```

If the cache location was changed with `cache_directory` in VRChat's `config.json`, the changed location is used automatically.

If the cache cannot be detected automatically, enter the full path in “VRChat cache location” in the console. It can be any of these:

- the `Cache-WindowsPlayer` folder, or the folder that directly contains it;
- the `__data` file of the Live world, or the folder it is in;
- VRChat's `config.json`, or the folder it is in.

## Related

- [Console](web-console.md)
- [FAQ](faq.md)
