# 字幕包与字幕格式

本页给制作字幕包、增加字幕格式或修改字幕页面的人看。玩家的用法，以及字幕文件、字体的要求，见[字幕](../reference/web-console.md#字幕)。

工具不制作、不附带、也不分发字幕。

## 字幕文件和字幕包

字幕放在[运行目录](../reference/files.md)的 `subtitles/` 里，可以在页面上[导入](#导入)，也可以手动放入。有三种放法：

```text
subtitles/
├── live.ass                 单个字幕文件
├── fansub-a/                只有一个字幕文件的文件夹
│   ├── live.ass
│   └── title.ttf
└── fansub-b/                带说明文件的字幕包
    ├── subtitles.json
    ├── live.ass
    └── title.ttf
```

- **单个文件**：名称是去掉扩展名的文件名。
- **没有 `subtitles.json` 的文件夹**：名称是文件夹名。里面只能有一个字幕文件，不管是哪种格式；直接放在里面的字体都会使用。
- **带 `subtitles.json` 的文件夹**：可以写明名称、作者和语言，并让玩家只显示一种语言。

文件夹里的子文件夹不会读取。以 `.` 开头的文件和文件夹会被忽略。

### 对准时间

字幕文件的时间通常按下面两种方式之一编写，工具会自动判断：

- 按演出计时：演出从 0 秒开始。
- 按官方直播录像计时：演出从第 1792.3565 秒开始，这个数值是 `specs.py` 的 `BROADCAST_SHOW_START_SECONDS`。

零星几条制作信息不影响判断。自动判断不对，或按其他方式计时的字幕，要放进文件夹，并在 `subtitles.json` 里用 `time_base` 写明演出开始时字幕文件里是第几秒。例如演出从字幕文件的 `10:00:00` 开始：

```json
{"title": "名称", "file": "live.ass", "time_base": 36000}
```

### subtitles.json

`subtitles.json` 说明字幕的内容和用到的文件：

```json
{
  "title": "感谢祭 Live 双语字幕",
  "language": "zh-CN",
  "author": "字幕组名称",
  "license": "CC BY-NC 4.0",
  "file": "live.ass",
  "fonts": ["title.ttf"],
  "styles": {
    "zh-CN": ["Chinese", "Title"],
    "ja": ["Japanese", "Title"]
  }
}
```

| 字段 | 必填 | 内容 |
| --- | --- | --- |
| `title` | 是 | 字幕包名称 |
| `file` | 是 | 字幕文件名 |
| `language` | 否 | 默认语言，写成 `zh-CN`、`ja` 这样的代码；写了 `styles` 就必填 |
| `author` | 否 | 作者，显示在字幕名称下面 |
| `license` | 否 | 使用许可，只在接口里返回 |
| `format` | 否 | 字幕格式：`ass`、`ssa`、`srt` 或 `vtt`。不写时按扩展名判断，写了就必须与扩展名一致 |
| `fonts` | 否 | 字体文件名列表，要求见[字体](../reference/web-console.md#字体)。没有列出的字体文件不会使用 |
| `styles` | 否 | 一个文件里有多种语言时，列出每种语言用到的样式，最多 8 种语言；必须包含 `language` 写的语言 |
| `time_base` | 否 | 演出开始时，字幕文件里的时间是多少秒，可以是负数；不写时[自动判断](#对准时间) |

选择一种语言时，只用于其他语言的样式会被去掉。几种语言都要显示的样式写进每一种语言；没有列出的样式始终显示。`.srt` 和 `.vtt` 只有一种样式，名称是 `Default`，不能用 `styles` 区分语言；它使用 `fonts` 里的第一个字体。

字幕可能来自任何人，所以检查很严格。遇到下面的情况，这份字幕不能使用，其他字幕不受影响。页面只提示“文件无法使用”，具体原因写在命令窗口和接口的 `error` 里：

- `subtitles.json` 超过 64 KB、不是 UTF-8 JSON，或有不认识的字段；
- 没有 `subtitles.json` 的文件夹里没有字幕文件，或有不止一个；
- 文件名带文件夹、与磁盘上的大小写不一致，或使用了 Windows 不允许的名称；
- 文件夹或文件是链接；
- `styles` 里写了字幕文件中没有的样式；
- 字幕文件或字体不符合[格式](../reference/web-console.md#字幕文件的格式)和[字体](../reference/web-console.md#字体)的要求。

文件和文件夹一起按名称排序，最多读取前 64 个。没有读取的个数写在接口的 `skipped` 里，页面会提示用户移走不需要的字幕。修改文件后重新请求就会生效，不用重启控制台。

## 导入

导入由 [`importer.py`](../../kanshasai_subtitle_renderer/subtitles/importer.py) 处理，有两个入口，规则相同：按本机的位置导入，以及导入随请求上传的文件，见[接口](#接口)。浏览器拖进页面的文件没有本机的位置，只能上传。导入只把用得到的文件复制进 `subtitles/`，原来的文件不变。

一次可以导入多项，每一项按下面的规则变成一份或几份字幕：

| 导入的内容 | 结果 |
| --- | --- |
| 文件夹 | 有 `subtitles.json` 或只有一个字幕文件时是一份字幕；没有 `subtitles.json` 又有几个字幕文件时，每个字幕文件是一份，都带上文件夹里的全部字体，合成的文件夹用去掉扩展名的字幕文件名。没有字体时，每份只是字幕文件。有超过 32 个字体、有超过 64 MB 的字体，或几个字幕文件只有扩展名不同时，也只导入字幕文件，不带字体 |
| `.zip` 压缩包 | 解开后当成文件夹。文件直接放在压缩包里时，文件夹用压缩包的名称；全部内容套在一层文件夹里时，用里面那个文件夹 |
| 一个字幕文件，同时选了字体 | 一个文件夹，名称是去掉扩展名的字幕文件名，里面是字幕文件和这些字体 |
| 其他情况下的字幕文件 | 每个文件是一份，同时选的字体不使用 |

- 压缩包只支持 `.zip`。只解开字幕、字体和 `subtitles.json`，其他文件和以 `.` 开头的文件、文件夹不解开。
- 压缩包里要解开的文件，路径的每一段都必须是普通的文件名，否则整个压缩包不导入，这样压缩包写不到别的位置。
- 压缩包里的文件名没有标明 UTF-8 时，先按 UTF-8 读，读不通再按 Windows 的系统编码读。
- 一个压缩包里要解开的文件最多 1000 个、共 512 MB，单个文件最多 64 MB。一次上传的正文最多 512 MB、1000 个文件。这两个数值是 `importer.py` 的 `MAX_IMPORT_FILES` 和 `MAX_IMPORT_BYTES`。
- 上传的文件先写进 `subtitles/` 里一个以 `.import-` 开头的临时文件夹，压缩包也解开到那里；导入结束后删除。正文边读边写，不整个放进内存。
- 不能使用的字幕和压缩包跳过，原因写在命令窗口里；一份能用的都没有时，导入失败。页面只显示一句通用的提示。
- `subtitles/` 里已有同名的字幕时整个换掉；导入后会超过 64 份时，一份也不导入。

## 默认字体

字幕没有带的字体和缺少的字，用电脑的默认字体绘制，规则见[字体](../reference/web-console.md#字体)。

- 控制台向 Windows 询问消息框使用的字体名称。它是中文、日文或韩文 Windows 的界面字体时就用它，否则用各种语言的 Windows 都带有的 Microsoft YaHei；没有安装 Microsoft YaHei 时仍用消息框的字体。
- 控制台在 Windows 为所有用户安装的字体里找到它的文件，通过接口提供这一个文件。
- 字幕页面把字体的名称和地址交给渲染器。渲染器第一次遇到缺少的字体或字时才下载它。这个文件可能有几十 MB，所以第一句这样的字幕可能晚一点出现。字体齐全的字幕不会下载它。
- 不使用浏览器读取本机字体的功能，所以不需要用户授权，在头显、VRChat 窗口、OBS 和浏览器里的结果一样。
- 找不到默认字体、读不了它的文件，或不在 Windows 上运行时，使用渲染器自带的字体，它没有中文和日文字。

## 接口

| 方法和路径 | 用途 |
| --- | --- |
| `GET /api/subtitles` | 列出字幕、当前选择 `selection`、渲染器状态 `renderer`（`ready`、`missing` 或 `damaged`）、电脑的默认字体 `system_font`（`name` 和 `url`，没有时为 `null`），以及上传的限制 `upload`；不能使用的字幕带 `"ok": false` 和 `error` |
| `POST /api/subtitles/selection` | 选择字幕和语言；请求体是 `{"pack": 编号, "language": 语言}`。`language` 为 `null` 时显示全部语言，`pack` 为 `null` 时不显示字幕 |
| `POST /api/subtitles/import` | 按本机的位置[导入](#导入)；请求体是 `{"paths": [位置, …]}`，只有一个位置时也可以写成 `{"path": 位置}`。加上 `"browse": "file"` 或 `"browse": "folder"` 时先打开选择窗口，这时 `path` 是窗口一开始显示的文件夹，可以是 `null`；选文件的窗口可以多选。返回导入的编号 `imported`；用户取消选择时返回 `{"ok": true, "cancelled": true}`。接口不改变当前选择，由页面再选中最后一份 |
| `POST /api/subtitles/upload` | 导入随请求上传的文件，返回值和上一个接口相同。请求体是 `multipart/form-data`，只放文件；每个文件的 `filename` 是它的相对路径，用 `/` 分隔，例如 `fansub-b/live.ass`，这样拖进来的文件夹保持原样。超过上限时返回 HTTP 413 |
| `POST /api/subtitles/open-folder` | 在资源管理器里打开 `subtitles` 文件夹，没有时先新建。不需要请求体 |
| `GET /api/subtitles/packs/<编号>/track` | 取得转换成 ASS 的字幕，`.ssa` 保持原样；加 `?language=<语言>` 只取一种语言 |
| `GET /api/subtitles/packs/<编号>/fonts/<序号>` | 取得字体，序号从 0 开始，按 `fonts` 的顺序 |
| `GET /api/subtitles/system-font` | 取得电脑的默认字体。文件由控制台决定，请求不能指定；没有时返回 `404` |
| `GET /api/subtitles/renderer/<文件>` | 取得渲染器的文件；渲染器不完整时全部返回 `404` |
| `GET /api/subtitles/clock` | 取得演出进度和当前选择 |

列表里每份字幕的 `title` 是显示用的名称，`file` 是字幕文件的文件名，带扩展名。一份字幕只有一个字幕文件，多种语言也写在同一个文件里，所以 `file` 只有一个。

`upload` 供页面在上传前去掉用不到的文件：`suffixes` 是可以导入的扩展名，`names` 是文件夹里还要带上的文件名（`subtitles.json`），`max_bytes` 和 `max_files` 是一次上传的上限。

选择窗口和资源管理器开在桌面上，戴着头显时看不到，所以来自 SteamVR 面板的请求不能带 `browse`，也不能调用 `open-folder`，都返回 HTTP 400。

编号是文件名或文件夹名。`selection` 里的 `version` 随字幕文件变化，已打开的字幕页面据此重新载入。选择保存在控制台的配置文件里，所有页面共用；配置文件读不出来时不保存，返回 HTTP 400。没有选过、或选过的字幕已经不能使用时，使用第一份能用的字幕。

演出进度在 `clock` 里。`state` 是演出的状态：`before`（还没开演）、`running`（演出中）、`ended`（已结束）、`unknown`（不知道演出进度，或用户不在 Live 地图里）或 `no_cache`（地图已经载入，却读不到它的缓存）。`position` 是演出进行到第几秒，开演前是负数，`unknown` 和 `no_cache` 时是 `null`；`duration` 是演出的总秒数。`in_world` 表示用户在 Live 地图里，这时即使还没有进度，演出也随时可能开始。

## 演出进度

控制台从两处得出演出进行到第几秒：

- **Live 缓存**：全部场次的开演时间。由 [`live_cache.py`](../../kanshasai_subtitle_renderer/live_cache.py) 读取。
- **VRChat 的日志**：用户在哪个地图里，以及 Live 地图写出的演出阶段。由 [`vrchat_log.py`](../../kanshasai_subtitle_renderer/subtitles/vrchat_log.py) 读取。

计算方法写在 [`clock.py`](../../kanshasai_subtitle_renderer/subtitles/clock.py) 的注释里。

演出到第 2306.567 秒（Ray 开始的时间）时，地图会写出一行固定的记录，工具用它改正进度，最多改正 1 秒。差得更多时不改，字幕仍按开演时间显示，命令窗口会写出相差多少秒，原因可能是地图更新后这个秒数变了。

下面的情况没有演出进度，也就没有字幕：

- VRChat 没有运行、刚刚启动，或者用户不在 Live 地图里。
- 没有找到 Live 缓存，或认不出它。

VRChat 关闭了日志时，按电脑时间和缓存里的开演时间计算。

地图的固定数值在 `vrchat_log.py` 开头，地图更新时要[重新确认](updating-world-version.md#核对演出时间)。

## 字幕页面

`/subtitles` 只显示字幕，只在演出进行中绘制。

在 SteamVR 组件里打开时背景透明，头显和 VRChat 窗口上都一样；加上 `?transparent=1`，在其他程序里也是透明的，例如 OBS 的浏览器源。其他情况下背景是深色，没有字幕时用一句话说明原因。

字幕渲染器要占用几百 MB 内存。背景透明的页面在玩其他游戏时也可能开着，所以只在演出进行中、开演前两分钟内，或用户在 Live 地图里等待开演时载入字幕，其他时候是空的，也不提示加载失败。深色背景的页面随时载入字幕，制作字幕时可以用它检查文件能不能加载。演出结束后，两种页面都会释放字幕。

| 文件 | 内容 |
| --- | --- |
| `templates/subtitles.html`、`static/subtitles.css` | 页面和样式 |
| `static/subtitles.js` | 计时、载入字幕和绘制 |
| `static/panel/` | “字幕”一栏，见[页面组件](plugin.md#页面组件) |

## 字幕渲染器

字幕由 [JASSUB](https://github.com/ThaUnknown/jassub) 绘制，它把 libass 编译成 WebAssembly，在页面里运行。文件放在运行目录的 `subtitle-renderer/`。控制台使用前核对全部文件的大小和 SHA-256，缺少或改动过任何一个文件都不会使用。

从源码运行时，在仓库根目录生成这个文件夹：

```bash
uv run python packaging/build_renderer.py
```

脚本从 npm 下载固定版本的 `jassub` 和 `abslink`，核对 SHA-256，取出需要的文件，并做少量修改。改了什么、为什么改，写在脚本的注释里。

更新版本时：

1. 修改 [`packaging/build_renderer.py`](../../packaging/build_renderer.py) 里的版本号和 SHA-256。
2. 运行 `uv run python packaging/build_renderer.py --print-files`，用输出替换 `kanshasai_subtitle_renderer/specs.py` 里 `RENDERER_SPECS` 的内容。
3. 更新 [`packaging/subtitle-renderer/LICENSES.txt`](../../packaging/subtitle-renderer/LICENSES.txt) 里的版本、源代码地址和许可全文。
4. 重新生成渲染器，用真实的字幕包检查页面。

## 增加字幕格式

除了 SSA，所有格式都先转换成 ASS，后面的步骤只处理 ASS。渲染器能直接读 SSA，所以它只检查，不转换。

增加一种格式只需要改 [`kanshasai_subtitle_renderer/subtitles/formats.py`](../../kanshasai_subtitle_renderer/subtitles/formats.py)：

1. 写一个类，提供 `name`（格式名）、`suffixes`（扩展名，小写并带点）、`has_styles`（文件里有没有样式）和 `to_ass(data)`。没有样式的格式用字幕带的第一个字体绘制，见 `with_font()`。
2. `to_ass` 接收文件的原始字节，转换成 UTF-8 的 ASS，再用 `inspect_ass()` 检查并返回结果。
3. 要显示的文字先处理成安全的写法：`{`、`\` 和换行不能变成 ASS 的标记或新的一行。SRT 和 VTT 用的是 `_ass_text()`。
4. 内容有问题时抛出 `SubtitleError`，用一句中文告诉使用者哪里不对。文件不可信，不要假设它的大小、编码或结构正确。
5. 把这个类的实例加进 `FORMATS`，补上测试，并更新页面上的“字幕文件要求”和[字幕文件的格式](../reference/web-console.md#字幕文件的格式)。

字幕包的查找、`subtitles.json` 的检查和接口不需要改动。

`kanshasai_subtitle_renderer/subtitles/` 里的文件：

| 文件 | 内容 |
| --- | --- |
| `formats.py` | 字幕格式和 ASS 检查 |
| `packs.py` | 查找字幕，检查 `subtitles.json`，判断计时方式，读取字幕和字体 |
| `importer.py` | 把用户选择或上传的字幕复制到 `subtitles/`，解开压缩包 |
| `system_font.py` | 查找电脑的默认字体 |
| `font_name.py` | 从字体文件里读取字体名称 |
| `vrchat_log.py` | 从 VRChat 的日志读取演出阶段 |
| `clock.py` | 计算演出进度 |
| `renderer.py` | 检查并读取渲染器的文件 |
| `state.py` | 当前选择，并把上面几部分合在一起 |
| `routes.py` | `/api/subtitles` 接口 |

## 显示在哪里

渲染器完整时，控制台让 [SteamVR 组件](steamvr-overlay.md)显示字幕页面：

- 通过 SteamVR 玩时，显示在头显视野里，随头部移动。SteamVR 组件启动后才放入渲染器，要重新启动控制台才会显示。
- 不通过 SteamVR 玩时，显示在 VRChat 窗口上，见[在 VRChat 窗口上显示字幕](steamvr-overlay.md#在-vrchat-窗口上显示字幕)。
