# Kanshasai Subtitle Renderer

[简体中文](../../README.md) | [繁體中文](../zh-TW/README.md) | **日本語** | [English](../en/README.md) | [한국어](../ko/README.md) | [Tiếng Việt](../vi/README.md)

VRChat でツクヨミ感謝祭ライブを見るときに、自分で用意した字幕を表示し、公演の時間に自動で合わせます。

- SteamVR 経由でプレイするときは、字幕はヘッドセットの中に表示されます。
- SteamVR を経由しないときは、字幕は VRChat のウィンドウの上に表示されます。
- ブラウザーや OBS にも表示できます。背景は透明にできます。

ツールは VRChat のログとライブワールドのキャッシュを読み取るだけで、VRChat のファイルは変更しません。

ツールに字幕は付属していません。自分で用意してください。

ほかのプログラムからこのツールを起動し、そのプログラムのページに「字幕」欄を表示することもできます。[ほかのプログラムからの読み込み](../maintenance/plugin.md)（簡体字中国語）をご覧ください。

## 必要なもの

- 64 ビット版 Windows と、VRChat の Windows クライアント。
- 自分の字幕ファイル：`.ass`、`.ssa`、`.srt`、`.vtt` のいずれか。条件は[字幕ファイルの形式](reference/web-console.md#字幕ファイルの形式)をご覧ください。
- ヘッドセットや VRChat のウィンドウに表示するには、[WebView2 ランタイム](https://developer.microsoft.com/microsoft-edge/webview2/)が必要です。Windows 11 には最初から入っており、Windows 10 にも通常はインストールされています。
- ヘッドセットに表示するには、さらに SteamVR 経由で VRChat を動かす必要があります。

## クイックスタート

1. [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases) から `kanshasai-subtitle-renderer@<バージョン>-windows-x64.7z` をダウンロードし、7-Zip で「ダウンロード」などの通常のフォルダーに展開します。
2. `kanshasai-subtitle-renderer.exe` を実行します。ブラウザーでコンソールが開きます。公演が終わるまで、コマンドウィンドウは閉じないでください。
3. 「字幕」欄の「ファイルを選択…」を押して、字幕ファイルを取り込みます。
4. VRChat で感謝祭ライブワールドに入ります。公演が始まると、字幕が自動で表示されます。

各手順で何が表示されるかは、[クイックスタート](guide/getting-started.md)をご覧ください。

## ドキュメント

すべてのページは[ドキュメントの目次](../README.md)（簡体字中国語）にあります。よく使うページ：

- [クイックスタート](guide/getting-started.md)
- [コンソール](reference/web-console.md)：ページ、設定、字幕を表示する条件、API
- [よくある質問](reference/faq.md)
- [字幕パックと字幕の形式](../maintenance/subtitles.md)（簡体字中国語）：字幕パックの作成
- [開発とテスト](../maintenance/development.md)（簡体字中国語）

## ソースから実行する

Python 3.9 以上と [uv](https://docs.astral.sh/uv/) が必要です。リポジトリのルートで次を実行します：

```powershell
uv sync
uv run python packaging/build_renderer.py
uv run python -m kanshasai_subtitle_renderer
```

取り込んだ字幕は、リポジトリのルートにある `subtitles` フォルダーに入ります。ヘッドセットや VRChat のウィンドウに字幕を表示するには、さらに [SteamVR 用のコンポーネントのビルド](../maintenance/steamvr-overlay.md#构建)（簡体字中国語）が必要です。

## フォルダー構成

| パス | 内容 |
| --- | --- |
| [`kanshasai_subtitle_renderer/`](../../kanshasai_subtitle_renderer/) | コンソール：Python プログラム、ページ、翻訳 |
| [`steamvr-overlay/`](../../steamvr-overlay/) | SteamVR 用のコンポーネント：ヘッドセットと VRChat のウィンドウに字幕を表示する Windows プログラム（C++） |
| [`packaging/`](../../packaging/) | ビルドとパッケージ作成のスクリプト、配布パッケージに付属する説明、タイトルのフォントの完全版 |
| [`scripts/`](../../scripts/) | バージョン番号と更新履歴を更新するスクリプト |
| [`.changeset/`](../../.changeset/README.md)（簡体字中国語） | リリース待ちの変更の説明 |
| [`tests/`](../../tests/) | テスト |
| [`docs/`](../README.md)（簡体字中国語） | ドキュメント |

## ライセンス

Copyright (C) 2027 月読技研（Tsukuyomi-Giken）× 上海辉夜幻乐团（Team Shanghai Kaguya）

Kanshasai Subtitle Renderer はオープンソースソフトウェアです。[Mozilla Public License 2.0](../../LICENSE)（MPL-2.0）で公開しており、いかなる保証もありません。

ツールと一緒に配布するその他のコンポーネントには、それぞれのライセンスがあります：

| コンポーネント | ライセンス |
| --- | --- |
| 字幕レンダラー（JASSUB） | [`packaging/subtitle-renderer/LICENSES.txt`](../../packaging/subtitle-renderer/LICENSES.txt) |
| SteamVR 用のコンポーネントが使う OpenVR と WebView2 | 配布パッケージ内の `steamvr-overlay/LICENSES.txt`。[SteamVR 用のコンポーネント](../maintenance/steamvr-overlay.md)（簡体字中国語）をご覧ください |
| タイトルのフォント Kaguya Pop Sans | [`OFL.txt`](../../kanshasai_subtitle_renderer/static/fonts/OFL.txt) |
