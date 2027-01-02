# Console

The console is a web page on your own computer. Its default address is `http://127.0.0.1:17842/`. Use it to choose subtitles, check the state of the show and change settings. The subtitles are served by the same program, so the program must keep running while subtitles are shown.

## Start and stop

- **Start**: run `kanshasai-subtitle-renderer.exe`. When running from source, run `uv run python -m kanshasai_subtitle_renderer` in the repository root. The console opens in your default browser. If it does not open by itself, go to the address above yourself.
- **Stop**: close the command window, or press `Ctrl+C` in it. Closing the browser page does not affect the subtitles.
- **Start again**: when the console is already running, only the page is opened again, and no second console starts. Press Enter to close the command window of this second start.
- **Port in use**: the tool automatically uses one of the following ports, and the command window writes “端口 … 被占用，改用 …。” (Port … is in use, using … instead.). The actual address is in the command window and in [Status details](#status-details).

The command window shows the address, how to stop, the requests that failed, and the reason a subtitle file cannot be used.

### Environment variables

All of them are optional:

| Name | Default | Description |
| --- | --- | --- |
| `KANSHASAI_SUBTITLE_RENDERER_PORT` | `17842` | The port to try first |
| `KANSHASAI_SUBTITLE_RENDERER_HOST` | `127.0.0.1` | The address to listen on. When it is set to a specific address, access through that address is allowed automatically |
| `KANSHASAI_SUBTITLE_RENDERER_ALLOWED_HOSTS` | Not set | Other host names that may be used to reach the console, separated by commas or spaces. Needed when listening on `0.0.0.0` |
| `KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER` | Not set | When set to `1`, the browser is not opened and the SteamVR component is not started |
| `KANSHASAI_SUBTITLE_RENDERER_NO_OVERLAY` | Not set | When set to `1`, the SteamVR component is not started: there is no SteamVR panel, and there are no subtitles in the headset or on the VRChat window |

The console has no password. Do not let it listen on a network you do not trust.

### Startup options

These are for other programs that start this tool. You do not normally need them:

| Option | Description |
| --- | --- |
| `--no-browser` | The browser page is not opened. The SteamVR component starts as usual |
| `--parent-pid <process ID>` | When this process ends, the tool ends too. If a console is already running, or this process no longer exists, the tool exits at once without waiting for a key press. The SteamVR bottom bar has no icon and no [panel](#steamvr-panel) for this tool, and the subtitles in the headset are shown as usual |
| `--status-file <path>` | Once the console can be reached, its address is written to this file, for example `{"url": "http://127.0.0.1:17842/", "pid": 1234}`. If a console is already running, the address of that console is written, and `pid` is `null` |

To confirm that an address is this tool's console, request `/api/health`, see [API](#api). The `plugin.json` in the release package contains this start command. For how to use it, see [Loading by another program](../../maintenance/plugin.md) (Simplified Chinese).

## Use in VR

### SteamVR panel

While SteamVR is running, a Kanshasai Subtitle Renderer icon appears in the bottom bar. Click it to open the console. It is the same console as the one in the browser, and both can be open at the same time.

1. Start SteamVR and `kanshasai-subtitle-renderer.exe`, in either order. If you open the console first, the icon appears within a few seconds after SteamVR starts.
2. Put on the headset, open the SteamVR menu, and click the Kanshasai Subtitle Renderer icon in the bottom bar.
3. Click and scroll with the laser of your controller. Clicking a text box brings up the SteamVR keyboard.

- When you change the subtitles, the language, the appearance or the theme on one side, the other side follows automatically. “Start Kanshasai Subtitle Renderer with SteamVR” updates only after the page is reloaded.
- The panel has no “Choose files…”, “Choose folder…” and “Open subtitles folder” buttons, and you cannot drag files into it. To import, type the location instead.
- Closing the SteamVR menu or switching to another panel does not affect the subtitles.
- After you quit SteamVR, the icon disappears and the console keeps running. The icon appears again when SteamVR starts again.
- When you stream with Steam Frame, the icon may show as “?”. It works normally after you click it.
- When the tool is started with `--parent-pid`, there is no icon and no panel. The interface is in the program that started it.

The panel is shown by the SteamVR component in the [`steamvr-overlay` folder](files.md#files-in-the-release-package), and it needs the WebView2 Runtime for Windows. If there is no icon, see [There is no icon in SteamVR](faq.md#there-is-no-icon-in-steamvr).

### Start with SteamVR

When this is ticked in “Advanced settings”, the console starts every time SteamVR starts, and the page opens on the desktop. The command window may be minimized. Do not close it while you use the tool.

- This setting is saved by SteamVR. It cannot be viewed or changed while SteamVR is not running: start SteamVR first, then reopen “Advanced settings”.
- Untick it before you move or delete the tool's folder. After the move, tick it again in the new location. If you forgot to untick it before the move, untick it in the new location first, then tick it.
- The option is not there when there is no SteamVR component, when running from source, when the console runs as administrator, or when the tool was started with `--parent-pid`.

### Streaming methods

| Streaming method | Where the subtitles appear | How to operate the console |
| --- | --- | --- |
| Steam Link, Virtual Desktop, Pico Connect and others that run VRChat through SteamVR | In your view in the headset | The SteamVR panel |
| Virtual Desktop (VDXR), Quest Link, Air Link and others that do not go through SteamVR | Only on the VRChat window on the computer, not visible in the headset | The view of the computer desktop in the headset |

## What the page shows

### Status

A line of text at the top of the page that tells you whether subtitles can be shown right now:

| Status | Meaning |
| --- | --- |
| Checking… | The page has just opened and there is no result yet |
| Cannot check status | The console cannot be reached. Check that the command window is still open, then refresh the status |
| Subtitle component missing | The `subtitle-renderer` folder is missing, incomplete or has been changed. Extract it again as the note on the page says |
| No subtitle file yet | There are no subtitles in the `subtitles` folder |
| No subtitles to show | There are subtitles, but none of them can be used. The reason is written in the command window |
| No subtitles | “No subtitles” is selected |
| Waiting for you to enter the Live world | The progress of the show is not known yet, usually because you have not entered the Live world |
| Cannot read the Live cache | You are in the Live world, but its cache cannot be found or read. See [The Live cache shows “Not found”](faq.md#the-live-cache-shows-not-found) |
| Waiting for the show to start | You are in the Live world, and it is not known yet when the show starts. If the show has already started, see [The show has started, but the status is still “Waiting for the show to start”](faq.md#the-show-has-started-but-the-status-is-still-waiting-for-the-show-to-start) |
| The show starts in … | The start time is known and the countdown is running |
| The show is on | Subtitles are being shown |
| The show has ended | The show is over |

The progress of the show is updated every second. The other states are checked every 10 seconds, and not at all while the page is hidden.

When there is an error or a warning, the reason and what to do about it are written below the status, and a “Refresh status” button appears beside it. It disappears by itself once the problem is solved.

### Subtitles

Under “Subtitles found”, each set of subtitles in the `subtitles` folder has one row. Click a row to switch to it. A row shows the subtitle file name with its extension, for example `Festival-CN.ass`. Subtitles whose name differs from the file name (those in a folder, or those whose pack states a name) show the name first, with the file name in small text below it.

If the subtitles state several languages, you can show just one. If you do not want subtitles, choose “No subtitles”. The choice is saved and shared by all pages.

If you have never chosen, or the one you chose cannot be used, the first usable one in name order is shown. At most 64 are listed. When there are more, the page asks you to move away the ones you do not need.

#### Import subtitles

There are four ways to use “Import subtitles”:

- Click “Choose files…” and choose one or more files. They can be subtitles, fonts and `.zip` archives.
- Click “Choose folder…” and choose a folder.
- Drag files or folders onto the “Import subtitles” area. You can drag several at once.
- In the text box, type the full location of a file, a folder or an archive, then press Enter or leave the text box.

The console copies the files it needs into `subtitles` and then selects the imported subtitles. If several are imported, it selects the last one. The original files are not changed.

| What you import | What is copied into `subtitles` |
| --- | --- |
| One or more subtitle files | Each subtitle file |
| Subtitle files, with fonts chosen together | One folder for each subtitle file, named after the file without its extension, containing the subtitle file and all the fonts |
| A folder with a `subtitles.json` | A folder of the same name, containing `subtitles.json` and the subtitle files and fonts it lists |
| A folder with no `subtitles.json` and only one subtitle file | A folder of the same name, containing the subtitle file and all font files |
| A folder with no `subtitles.json` and several subtitle files | Same as choosing the subtitles and fonts in it directly |
| A `.zip` archive | Same as a folder. If the files are directly in the archive, the folder takes the name of the archive. If everything is inside one folder, that folder is used |

- If `subtitles` already has a file or folder of the same name, the whole of it is replaced by the new one. To update subtitles, just import them again.
- When several subtitle files are imported together with fonts, only the subtitle files are imported, without fonts, if there are more than 32 fonts, if a font is over 64 MB, or if subtitle files differ only in their extension (for example `live.ass` and `live.srt`).
- Subfolders and other files are not copied. The file or folder you choose cannot be a link or a shortcut.
- Only `.zip` archives are supported, and they cannot have a password. An archive can hold at most 1000 usable files, 512 MB in total.
- You can drag in at most 1000 files at once, 512 MB in total. Only subtitles, fonts, `.zip` and `subtitles.json` count. If there is no file that can be imported, or the limit is exceeded, “Could not import the subtitles” appears.
- Subtitles that cannot be used are not imported, and the reason is written in the command window. If you import several at once, only the usable ones are imported.
- If the import would bring `subtitles` to more than 64, nothing is imported.
- If the subtitles you type or choose are already in `subtitles`, nothing is copied and they are only selected.

“Subtitle file requirements”, above “Import subtitles”, is collapsed by default. It briefly lists the format, timing and font requirements for subtitles. The full description is in the sections below.

#### Where to put the files

You can also put files into the `subtitles` folder yourself. Click “Open subtitles folder” to open it in File Explorer. You do not need to restart the console after you add, replace or remove them, and the list on the page updates within 10 seconds:

- a subtitle file placed directly in `subtitles`;
- or a folder under `subtitles` that holds one subtitle file and its fonts.

If a folder has several subtitle files, or you want to state the name, the author and the languages, add a description file, see [Subtitle packs and formats](../../maintenance/subtitles.md) (Simplified Chinese). Files and folders cannot be links or shortcuts.

#### Subtitle file format

`.ass`, `.ssa`, `.srt` and `.vtt` are supported. The encoding is UTF-8, or UTF-16 with a BOM. Each file can be up to 64 MB.

| Format | How it looks | Content requirements |
| --- | --- | --- |
| `.ass`, `.ssa` | Shown with the styles, positions and effects in the file | Has `[Script Info]`, `[Events]` and styles (`[V4+ Styles]` or `[V4 Styles]`). These three parts together have at most 300,000 lines and 1,000 styles |
| `.srt`, `.vtt` | Always shown as white text with a dark outline, centered at the bottom of the picture | At most 300,000 lines, and at most 10,000 characters per entry. The first line of a `.vtt` file is `WEBVTT` |

`.srt` and `.vtt` keep line breaks, italics, bold and underline, and `.srt` also keeps position tags such as `{\an8}`. Colors, fonts and other tags have no effect. For the font of the text, see [Fonts](#fonts) below.

In `.srt` and `.vtt`, Chinese and Japanese text without spaces does not wrap automatically. One line holds about 35 characters. Break longer lines in the file.

#### Fonts

Subtitles can come with fonts. Put the font files in the same folder as the subtitles. They can be `.ttf`, `.otf`, `.ttc` or `.woff2`, at most 32 files, each up to 64 MB. A subtitle file placed directly in `subtitles` does not use the font files next to it.

- `.ass` and `.ssa`: the fonts embedded in the subtitle file and the fonts in the folder are used. Their names must match the `Fontname` of the subtitle styles.
- `.srt` and `.vtt`: all text uses the first font in the folder, in file name order. With a `subtitles.json`, it is the first one in `fonts`. This font cannot be `.woff2`, otherwise it has no effect.

Fonts that are not supplied, and characters that the supplied fonts do not have, are shown in the computer's default font. Chinese, Japanese and Korean Windows use the interface font, for example Microsoft YaHei for Simplified Chinese and Yu Gothic UI for Japanese. Windows in other languages uses Microsoft YaHei, which has Chinese and Japanese characters.

Characters that the default font does not have either are shown as boxes, for example some Simplified Chinese characters on Japanese Windows. In that case, use a font that has these characters.

#### Conditions for showing subtitles

Check from top to bottom. Every item must be met:

1. **Subtitles**: usable subtitles are selected under “Subtitles found”. If it shows “This file cannot be used.”, the reason is written in the command window.
2. **Subtitle timing**: the show starts at 0 seconds, or the timing matches the official broadcast recording (the show starts at 29 minutes 52 seconds). Subtitles that are timed in another way, or that cover only part of the show, must [state the timing](../../maintenance/subtitles.md#对准时间) (Simplified Chinese) in the description file.
3. **Subtitle renderer**: the `subtitle-renderer` folder is complete and has not been changed.
4. **Keep it running**: the command window stays open. When subtitles are shown in OBS or a browser, the subtitle page must stay open too.
5. **Live cache**: [Status details](#status-details) shows “Found”.
6. **VRChat**: it is running, you are in the Kanshasai Live world, and the show is in progress.
7. **Where the subtitles show**: when one of these is met, the subtitles show there.
   - In your view in the headset: SteamVR is running, and you play VRChat through SteamVR.
   - On the VRChat window: SteamVR is not running, VRChat is in windowed mode or borderless full screen, it is not minimized, and it is not covered by a window that runs as administrator (not even partly).
   - In OBS or a browser: the [subtitle page](#show-in-obs-or-a-browser) is open.
8. **SteamVR component**: the subtitles in the headset and on the VRChat window need it. OBS and the browser do not. The `steamvr-overlay` folder is complete, Windows has the WebView2 Runtime, the console is not running as administrator, and the component has not been turned off with an [environment variable](#environment-variables).

If the log has no record of which world you are in, for example because logging is turned off in VRChat, the tool shows subtitles by the start time in the cache alone, beginning 60 seconds after VRChat starts, whether or not you are in the Live world.

#### Unsupported cases

If another program on the same computer is also showing subtitles for this show, the subtitles appear twice. Choose subtitles in only one of them.

#### Show in OBS or a browser

Open `http://127.0.0.1:<port>/subtitles`. The background is dark, and when there are no subtitles, one sentence explains why. With `?transparent=1` added, the background is transparent and no explanation is shown, which suits an OBS browser source.

The page with the dark background loads the subtitles before the show starts, so you can use it to check whether the subtitle file loads.

### Advanced settings

Collapsed by default:

- **Start Kanshasai Subtitle Renderer with SteamVR**: see [Start with SteamVR](#start-with-steamvr).
- **VRChat cache location**: when it is left empty, the location is detected automatically, and the box shows the detected location in light text. After you type a location, it is checked and saved when you press Enter or leave the text box. You can also click “Choose folder…”. For what you can enter, see [Location of the Live cache](files.md#location-of-the-live-cache). If the saved location stops working, the tool detects the location automatically instead, and this text box moves to below the status at the top of the page.

### Status details

Collapsed by default. Expand it when you look for a problem:

- **VRChat**: “Running” or “Not running”.
- **Live cache**: the state and the file path.
  - Found: the cache of the Live world was found, and the start time was read from it.
  - Unrecognized version: the cache of the Live world was found, but the start time cannot be read from it.
  - Not found: no usable cache was found. For the reasons, see [The Live cache shows “Not found”](faq.md#the-live-cache-shows-not-found).
- **Console address**: the actual address and port.

### Language and appearance

Click the menu button in the top right corner to choose:

- **Language**: 简体中文, 繁體中文, 日本語, English, 한국어 and Tiếng Việt. If you have never chosen, the browser's language is used, and other languages are shown in English.
- **Appearance**: System (the default), Light or Dark.

The text, the errors and the warnings on the page all use the chosen language. The command window, the file picker window and the folder picker window are in Simplified Chinese only.

The page needs Edge or Chrome 123, Firefox 125, Safari 17.5, or a newer version.

### About page

Click “About this software” at the bottom of the page. It has Version, Discussion group (shared), Icon artwork, Theme design, Title font, Official shows and Page theme.

**Page theme** can be “Default” or “CPK!”. It only changes the look of the console and the About page.

#### Official shows

Lists every official show in the time zone of the computer that opened the page, each marked “… from now”, “Now playing” or “Ended”. Each show is about 55 minutes 38 seconds long.

## Saved settings

Settings are saved automatically to `kanshasai-subtitle-renderer.config.json` in the tool folder and are shared by all pages:

| Option on the page | Field | Default |
| --- | --- | --- |
| VRChat cache location | `cache_path` | `null` (detected automatically) |
| Language | `language` | `null` (the browser's language); can be `zh-CN`, `zh-TW`, `ja`, `en`, `ko`, `vi` |
| Appearance | `color_scheme` | `system`; can be `light`, `dark` |
| Page theme | `theme` | `default`; “CPK!” is `film` |
| Selected subtitles | `subtitle_pack` | `null` (the first usable one); “No subtitles” is the empty text `""` |
| Subtitle language | `subtitle_language` | `null` (all languages) |

- Close the console before you edit this file by hand. Changes made while the console is running do not take effect and may be overwritten.
- If the file cannot be read, the console uses the default settings and changes are not saved. Fix or delete the file, then refresh the page.
- To restore the default settings, close the console and then delete this file.

## API

The page uses these local endpoints:

| Method and path | Purpose |
| --- | --- |
| `GET /api/status` | The state of VRChat, the Live cache and the cache location |
| `GET /api/config`, `POST /api/config` | Read or change the [saved settings](#saved-settings) |
| `POST /api/cache-location` | Set the VRChat cache location, or open the folder picker window |
| `GET /api/steamvr`, `POST /api/steamvr` | Read or change “Start Kanshasai Subtitle Renderer with SteamVR” |
| Paths that start with `/api/subtitles` | Subtitles, fonts, the renderer and the progress of the show, see [Subtitle API](../../maintenance/subtitles.md#接口) (Simplified Chinese) |
| `GET /api/health` | Returns the fixed text `kanshasai-subtitle-renderer`, used to recognize a console that is already running |

The body of a `POST` request is a JSON object. On failure, the response is HTTP 4xx or 5xx together with `{"ok": false, "error": "..."}`.

Error and warning texts use [the language of the page](#language-and-appearance). When a request has an `X-Page-Language` header, the language given there is used instead, for example `X-Page-Language: ja`. Every request from the “Subtitles” section has this header.

`GET /api/status` returns:

| Field | Contents |
| --- | --- |
| `vrchat_running` | Whether VRChat is running |
| `live_cache` | `path` is the file path, or `null` when it is not found; `label` is the state shown in [Status details](#status-details), always in Simplified Chinese |
| `cache_location` | `mode` is `auto` or `manual`; `path` is the location entered by hand |
| `cache_location_error` | The message for a saved cache location that no longer works, or `null` when all is well |
| `detected_cache_root` | The `Cache-WindowsPlayer` folder that was detected automatically, or `null` when there is none |
| `config_revision` | The revision number of the settings. When it differs from `revision` in `GET /api/config`, the settings have been changed |
| `console_url` | The console address |

Other endpoints:

- `POST /api/config`: send only the fields you want to change. Fields that are not sent stay as they are. An invalid value returns 400, and the settings stay as they were.
- `POST /api/cache-location`: `{"path": "D:/VRChatCache"}` sets a location, `{"path": null}` goes back to automatic detection, and `{"browse": true, "path": null}` opens the folder picker window. If the user cancels the picker, it returns `{"ok": true, "cancelled": true}`.
- `POST /api/steamvr`: the body is `{"autolaunch": true}` or `{"autolaunch": false}`. When reading, `available` tells whether the setting can be changed, and `autolaunch` is `null` when it cannot be read.

The console only answers requests whose Host is `localhost`, `127.0.0.1`, `::1` or a host name allowed by an [environment variable](#environment-variables). Other requests get 400. A `POST` request that carries `Origin` must have the same origin as the console, otherwise it gets 403.

## Related

- [Files and folders](files.md)
- [FAQ](faq.md)
