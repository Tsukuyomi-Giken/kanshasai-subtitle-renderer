# ファイルとフォルダー

実行フォルダーは、`kanshasai-subtitle-renderer.exe` のあるフォルダーです。ソースから実行するときは、リポジトリのルートです。

## 配布パッケージのファイル

| パス | 内容 |
| --- | --- |
| `kanshasai-subtitle-renderer.exe`、`_internal/` | コンソールのプログラム。2 つを同じ場所に置きます |
| `subtitles/` | 空のフォルダー。[自分の字幕](web-console.md#字幕)を入れます |
| `subtitle-renderer/` | 字幕を描画するコンポーネントとそのライセンス。なくなったり変更されたりすると、字幕は表示されません |
| `steamvr-overlay/` | SteamVR 用のコンポーネント：SteamVR のパネルと、ヘッドセットや VRChat のウィンドウ上の字幕。削除できますが、削除すると字幕は OBS かブラウザーにしか表示できません |
| `plugin.json`、`panel/` | [このツールを読み込むほかのプログラム](../../maintenance/plugin.md)（簡体字中国語）のためのもの。自分で実行するときは使いません |
| `README.txt` | 簡単な使い方の説明 |
| `LICENSE.txt` | このソフトのライセンス：MPL-2.0 |

`steamvr-overlay/` を削除する前に、[SteamVR と同時に起動する](web-console.md#steamvr-と同時に起動する)のチェックを外してください。

新しいバージョンに入れ替えるときは、`subtitles` の字幕と `kanshasai-subtitle-renderer.config.json` を新しいフォルダーにコピーします。

## ツールが書き込むファイル

| 場所 | 内容 |
| --- | --- |
| 実行フォルダーの `kanshasai-subtitle-renderer.config.json` | [保存される設定](web-console.md#保存される設定) |
| 実行フォルダーの `subtitles/` | [取り込んだ字幕](web-console.md#字幕を取り込む)。取り込みの間は、`.import-` で始まる一時フォルダーが中にあり、取り込みが終わると削除されます |
| `%LocalAppData%\Kanshasai-Subtitle-Renderer\overlay-webview` | SteamVR 用のコンポーネントがウェブページを表示するときにできるブラウザーのファイル |
| 一時フォルダーの `kanshasai-subtitle-renderer-overlay-*` | SteamVR 用のコンポーネントの動作状態。終了すると自動で削除されます |

ツールを削除するときは、先にコンソールを閉じてから、ツールのフォルダーと `%LocalAppData%\Kanshasai-Subtitle-Renderer` を削除します。

## 読み取るだけのファイル

ツールは次のファイルを読み取りますが、変更はしません：

| 場所 | 用途 |
| --- | --- |
| `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat` にある最新の `output_log_*.txt` | ライブワールドにいるかどうかと、公演がどこまで進んだかを知る |
| 同じフォルダーの `config.json` | VRChat のキャッシュの場所を見つける |
| 感謝祭ライブワールドのキャッシュ | 開演時刻を知る |

最新のログは、ファイル名の日時で判断します。フォルダーに日付が未来のログがあると、ツールは今回の公演の記録を読めません。[公演が始まっているのに「開演待ち」のまま](faq.md#公演が始まっているのに開演待ちのまま)をご覧ください。

ログにあるプレイヤーの名前と ID は保持しません。

### ライブキャッシュの場所

キャッシュは、`Cache-WindowsPlayer` フォルダーの中にある 1 つの `__data` ファイルです。VRChat で感謝祭ライブワールドに一度入ると作られます。既定の場所は次のとおりです：

```text
%USERPROFILE%\AppData\LocalLow\VRChat\VRChat\Cache-WindowsPlayer\<フォルダー>\<フォルダー>\__data
```

VRChat の `config.json` の `cache_directory` でキャッシュの場所を変えているときは、自動でその場所を使います。

自動で検出できないときは、コンソールの「VRChat キャッシュの場所」にパスを省略せずに入力します。次のどれでもかまいません：

- `Cache-WindowsPlayer` フォルダー、またはそれを直接含むフォルダー
- ライブワールドの `__data` ファイル、またはそれがあるフォルダー
- VRChat の `config.json`、またはそれがあるフォルダー

## 関連

- [コンソール](web-console.md)
- [よくある質問](faq.md)
