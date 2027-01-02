# Getting started

This page goes from the download to seeing subtitles during the show.

## What to prepare

- 64-bit Windows and the VRChat client for Windows.
- Your own subtitle file: `.ass`, `.ssa`, `.srt` or `.vtt`. For the requirements, see [Subtitle file format](../reference/web-console.md#subtitle-file-format).

You do not need to install Python, and you do not need administrator rights.

## Download and extract

Download `kanshasai-subtitle-renderer@<version>-windows-x64.7z` from [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases) and extract it with 7-Zip or another tool that supports 7z into an ordinary folder, for example Downloads. Do not put it in a protected location such as `C:\Program Files`, because settings cannot be saved there.

Extracting gives you a `kanshasai-subtitle-renderer` folder. For what is inside, see [Files in the release package](../reference/files.md#files-in-the-release-package).

## Start

1. Double-click `kanshasai-subtitle-renderer.exe`. A command window appears, then the console opens in your browser. If it does not open by itself, go to `http://127.0.0.1:17842/` yourself.
2. Do not close the command window until the show is over. Closing it also stops the subtitles. You can close the console page.

While you wear the headset, you can also open the console by clicking the Kanshasai Subtitle Renderer icon in the SteamVR bottom bar, see [Use in VR](../reference/web-console.md#use-in-vr).

## Import subtitles

1. In the console, click “Choose files…” and choose your subtitle file. You can choose several at once, or drag the files straight onto “Import subtitles”. If the subtitles come with separate font files, choose the subtitles and the fonts together, or import a folder or a `.zip` archive that holds them. Subtitles without fonts can still be shown, see [Fonts](../reference/web-console.md#fonts).
2. When “Subtitles imported: 1” appears, check that the one you want to watch is selected under “Subtitles found”. If there are several languages, you can choose just one.

If the import fails, expand “Subtitle file requirements” and check your file against it. The exact reason is written in the command window. For which files are copied, see [Import subtitles](../reference/web-console.md#import-subtitles).

## Watch the show

In VRChat, enter the Kanshasai Live world and wait for the show to start. The first time you enter, VRChat downloads the world first.

When the show starts, the subtitles appear automatically:

- When you play through SteamVR, they are in your view in the headset and move with your head.
- When you play without SteamVR, they are on the VRChat window and move with the window, without affecting the mouse or the keyboard.

The status at the top of the console shows, in turn, “Waiting for you to enter the Live world”, “The show starts in …” and “The show is on”. For what each status means, see [Status](../reference/web-console.md#status).

If there are still no subtitles after the show starts, see the [FAQ](../reference/faq.md#the-show-has-started-but-there-are-no-subtitles).

## Official shows

Click “About this software” at the bottom of the console. “Official shows” lists every show in your computer's time zone.

## Show in OBS

Add a browser source and set its URL to `http://127.0.0.1:17842/subtitles?transparent=1`. If the console uses a different port, change it to the port shown under “Console address” in “Status details”.

## Next steps

- The page, the settings and the conditions for showing subtitles: [Console](../reference/web-console.md)
- Making a subtitle pack with a name, an author and several languages: [Subtitle packs and formats](../../maintenance/subtitles.md) (Simplified Chinese)
