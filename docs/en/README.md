# Kanshasai Subtitle Renderer

[简体中文](../../README.md) | [繁體中文](../zh-TW/README.md) | [日本語](../ja/README.md) | **English** | [한국어](../ko/README.md) | [Tiếng Việt](../vi/README.md)

Shows your own subtitles while you watch the Tsukuyomi Kanshasai Live in VRChat, timed to the show automatically.

- When you play through SteamVR, the subtitles appear in the headset.
- When you play without SteamVR, the subtitles appear on the VRChat window.
- They can also be shown in a browser or in OBS, and the background can be transparent.

The tool only reads VRChat's log and the cache of the Live world. It does not change any VRChat file.

The tool comes with no subtitles. You prepare your own.

Other programs can also start this tool and show a “Subtitles” section in their own page, see [Loading by another program](../maintenance/plugin.md) (Simplified Chinese).

## What you need

- 64-bit Windows and the VRChat client for Windows.
- Your own subtitle file: `.ass`, `.ssa`, `.srt` or `.vtt`. For the requirements, see [Subtitle file format](reference/web-console.md#subtitle-file-format).
- To show subtitles in the headset or on the VRChat window, you need the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Windows 11 includes it, and Windows 10 usually has it installed already.
- To show subtitles in the headset, you also need to run VRChat through SteamVR.

## Getting started

1. Download `kanshasai-subtitle-renderer@<version>-windows-x64.7z` from [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases) and extract it with 7-Zip into an ordinary folder, for example Downloads.
2. Run `kanshasai-subtitle-renderer.exe`. The console opens in your browser. Do not close the command window until the show is over.
3. Under “Subtitles”, click “Choose file…” and import your subtitle file.
4. In VRChat, enter the Kanshasai Live world. When the show starts, the subtitles appear automatically.

For what you see at each step, see [Getting started](guide/getting-started.md).

## Documentation

The full index is in the [documentation index](../README.md) (Simplified Chinese). Common entry points:

- [Getting started](guide/getting-started.md)
- [Console](reference/web-console.md): the page, the settings, the conditions for showing subtitles, and the API
- [FAQ](reference/faq.md)
- [Subtitle packs and formats](../maintenance/subtitles.md) (Simplified Chinese): making a subtitle pack
- [Development and testing](../maintenance/development.md) (Simplified Chinese)

## Run from source

You need Python 3.9 or later and [uv](https://docs.astral.sh/uv/). Run in the repository root:

```powershell
uv sync
uv run python packaging/build_renderer.py
uv run python -m kanshasai_subtitle_renderer
```

Imported subtitles go into the `subtitles` folder in the repository root. To show subtitles in the headset or on the VRChat window, you also need to [build the SteamVR component](../maintenance/steamvr-overlay.md#构建) (Simplified Chinese).

## Folders

| Path | Contents |
| --- | --- |
| [`kanshasai_subtitle_renderer/`](../../kanshasai_subtitle_renderer/) | The console: the Python program, the pages and the translations |
| [`steamvr-overlay/`](../../steamvr-overlay/) | The SteamVR component: the Windows program (C++) that shows subtitles in the headset and on the VRChat window |
| [`packaging/`](../../packaging/) | Build and packaging scripts, the instructions shipped in the release package, and the full title font |
| [`scripts/`](../../scripts/) | Scripts that update the version number and the changelog |
| [`.changeset/`](../../.changeset/README.md) (Simplified Chinese) | Notes waiting to be released |
| [`tests/`](../../tests/) | Tests |
| [`docs/`](../README.md) (Simplified Chinese) | Documentation |

## License

Copyright (C) 2027 Tsukuyomi-Giken (月读技研) × Team Shanghai Kaguya (上海辉夜幻乐团)

Kanshasai Subtitle Renderer is open-source software, released under the [Mozilla Public License, version 2.0](../../LICENSE) (MPL-2.0), with no warranty of any kind.

The other components distributed with the tool each have their own license:

| Component | License |
| --- | --- |
| Subtitle renderer (JASSUB) | [`packaging/subtitle-renderer/LICENSES.txt`](../../packaging/subtitle-renderer/LICENSES.txt) |
| OpenVR and WebView2, used by the SteamVR component | `steamvr-overlay/LICENSES.txt` in the release package, see [SteamVR component](../maintenance/steamvr-overlay.md) (Simplified Chinese) |
| Title font Kaguya Pop Sans | [`OFL.txt`](../../kanshasai_subtitle_renderer/static/fonts/OFL.txt) |
