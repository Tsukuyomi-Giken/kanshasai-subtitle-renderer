# 被其他程序加载

另一个程序可以把发布包当作插件使用：它启动本工具，并在自己的页面里显示“字幕”一栏。用户在那个页面上查看状态、选择字幕和导入字幕，不用打开本工具的控制台。

本页写给做这种程序的人，以及修改这部分代码的人。下面把启动本工具的程序叫做宿主。

## 给宿主的文件

发布包的根部有：

| 路径 | 内容 |
| --- | --- |
| `plugin.json` | 本工具的标识、版本、启动命令和页面组件的位置 |
| `panel/panel.js` | 页面组件：定义自定义元素 `kanshasai-subtitle-renderer-panel` 的 JavaScript 模块 |
| `panel/panel.css` | 元素的样式表 |
| `panel/messages.js` | 元素的译文，由 `panel.js` 引入 |

### plugin.json

1.1.0 版的发布包里是这样：

```json
{
  "api": 1,
  "id": "kanshasai-subtitle-renderer",
  "name": "Kanshasai Subtitle Renderer",
  "version": "1.1.0",
  "process": {
    "command": ["kanshasai-subtitle-renderer.exe", "--parent-pid", "{host_pid}", "--status-file", "{status_file}", "--no-browser"]
  },
  "panel": {
    "title": {"zh-CN": "字幕", "zh-TW": "字幕", "ja": "字幕", "en": "Subtitles", "ko": "자막", "vi": "Phụ đề"},
    "element": "kanshasai-subtitle-renderer-panel",
    "module": "panel/panel.js",
    "style": "panel/panel.css"
  }
}
```

| 字段 | 内容 |
| --- | --- |
| `api` | 这份文件的格式版本 |
| `id` | 本工具的标识，也是[确认地址](#启动)时的回答 |
| `name` | 产品名，不翻译 |
| `version` | 程序的版本，和同一个发布包里的 exe 相同 |
| `process.command` | 启动命令，每个参数一项，在发布包的文件夹里运行。`{host_pid}` 换成宿主的进程编号，`{status_file}` 换成一个文件的完整路径 |
| `panel.title` | “字幕”一栏的标题，每种页面语言一项 |
| `panel.element` | 元素的标签名 |
| `panel.module`、`panel.style` | 元素的模块和样式表，路径相对发布包的文件夹 |

仓库里没有 `plugin.json`。它由 [`packaging/plugin_files.py`](../../packaging/plugin_files.py) 在打包时生成，版本取自正在打包的程序，标题取自翻译文件里“字幕”的译文，所以发布新版本时不用改它。

## 启动

1. 宿主运行 `process.command`。三个选项的含义见[启动选项](../reference/web-console.md#启动选项)。
2. 控制台可以访问后，本工具把地址写进 `{status_file}`，例如 `{"url": "http://127.0.0.1:17842/", "pid": 1234}`。端口被占用时会换一个，所以地址以这个文件为准。
3. 宿主请求 `GET <地址>api/health`。回答是 `kanshasai-subtitle-renderer` 加一个换行时，这个地址就是本工具。
4. 宿主的进程结束后，本工具自己结束。

这样启动时：

- 不打开浏览器页面；SteamVR 组件照常启动，头显和 VRChat 窗口上照常显示字幕。
- 没有“随 SteamVR 自动启动”。
- 本工具的控制台是单实例的。已经有一份本工具在运行时，新启动的这一份把那一份的地址写进 `{status_file}`，然后退出。宿主只使用它自己启动且仍在运行的进程，所以不会使用已经退出的这一份，也不会接管已经运行的那一份；要作为插件使用，先关闭已经运行的本工具。
- 设置和导入的字幕仍然放在发布包的文件夹里，见[文件与文件夹](../reference/files.md)。

## 页面组件

宿主的页面加载样式表和模块，再放一个元素：

```html
<link rel="stylesheet" href="…/panel/panel.css">
<script type="module" src="…/panel/panel.js"></script>

<kanshasai-subtitle-renderer-panel lang="ja" api-base="/plugins/kanshasai-subtitle-renderer/api/" vrchat-cache=""></kanshasai-subtitle-renderer-panel>
```

`api-base` 由宿主提供，只要以 `/` 结尾；这里的 `/plugins/kanshasai-subtitle-renderer/api/` 只是一个例子。

元素从上到下显示：

1. 一行状态，以及错误和警告，内容和控制台顶部的[运行状态](../reference/web-console.md#运行状态)相同；
2. 标题“检测到以下字幕”和[字幕](../reference/web-console.md#字幕)列表：选择哪一份、哪种语言，或不显示字幕。没有字幕时标题不出现；
3. 折叠的“字幕文件要求”；
4. [导入字幕](../reference/web-console.md#导入字幕)：填写位置、选择文件或文件夹、拖入文件，以及“打开字幕文件夹”。

### 属性

| 属性 | 说明 |
| --- | --- |
| `lang` | 页面的语言：`zh-CN`、`zh-TW`、`ja`、`en`、`ko` 或 `vi`。其他值或没有这个属性时，元素显示英文 |
| `api-base` | 访问本工具接口的地址前缀，由宿主提供，以 `/` 结尾。元素只访问这个前缀下的地址，例如 `<api-base>subtitles` |
| `overlay` | 页面显示在头显里时加上。头显里看不到桌面上的窗口，所以元素不显示“选择文件…”“选择文件夹…”和“打开字幕文件夹”，也不接收拖进来的文件 |
| `vrchat-cache` | 宿主使用的 VRChat 缓存位置；值是空的表示宿主在自动检测。元素让本工具使用同一个位置，属性变化时再同步一次。没有这个属性时，元素不改本工具的缓存位置。本工具不能使用这个位置时，原因显示在警告里 |
| `no-status` | 页面自己显示状态时加上。元素不显示状态、错误和警告，也不请求 `status` 和 `config` |

`lang`、`api-base` 和 `no-status` 在元素放进页面时读取，要先写好。`overlay` 和 `vrchat-cache` 可以随时修改。

元素离开页面后停止检查状态和演出进度。

### 宿主要做的事

- 按原样提供 `panel/` 里的文件，`.js` 的类型是 JavaScript。
- 把 `api-base` 下的请求转发给本工具的 `/api/`：`<api-base>subtitles/clock` 对应 `<地址>api/subtitles/clock`。方法、查询参数、请求体、`Content-Type` 和 `X-Page-Language` 请求头照原样转发；宿主带回状态码和正文，以及 `Content-Type` 等说明正文的响应头。其他响应头可能不保留，宿主也可以加上自己的缓存和安全头，本工具不依赖它们。
- 拖进元素的文件由 `<api-base>subtitles/upload` 上传，请求体是 `multipart/form-data`，最大 512 MB。转发时不改动请求体和 `Content-Type`，允许的大小不能比这个小。
- 转发时去掉浏览器带的 `Origin`，`Host` 写本工具的地址。本工具拒绝 `Origin` 和自己不同源的 `POST`，也拒绝不认识的 `Host`，见[接口](../reference/web-console.md#接口)。

元素不用内联脚本和 `style` 属性，可以放在有严格内容安全策略的页面里。

### 语言

元素上的文字由元素自己翻译，译文在 `panel/messages.js`。

本工具返回的错误和警告也要用页面的语言。元素的每个请求都带 `X-Page-Language: <语言>`，本工具按它翻译。没有这个请求头，或写的不是上面六种语言时，按本工具保存的语言，再按浏览器的 `Accept-Language`。

宿主自己生成的错误提示由宿主按页面语言显示；例如宿主在本工具没有响应时返回的 502，不由本工具翻译。

### 外观

元素不用 Shadow DOM，直接使用页面的样式，所以跟随页面的深浅色和主题。页面要提供控制台的这些样式类和变量，写法见 [`static/style.css`](../../kanshasai_subtitle_renderer/static/style.css)：

- 样式类：`status`、`status-summary`、`num`、`notice`（配合 `is-error`、`is-warning`、`is-success`）、`next`、`check-row`、`names`、`small`、`bad`、`steps`、`step`、`field`、`label`、`button`、`quiet`、`more`、`more-body`、`rows`；
- 变量：`--muted`、`--error`、`--warn`、`--off`、`--off-text`；
- `<h2>`、输入框、按钮、`<details>`、`<code>` 和列表的基本样式，以及选中的按钮（`aria-pressed="true"`）的样式。

其余的样式在 `panel/panel.css` 里，每条规则都以元素的标签名开头，不影响页面的其他部分。

## 控制台怎样使用这个元素

控制台的“字幕”一栏就是这个元素，带 `api-base="/api/"` 和 `no-status`：状态已经显示在页面顶部。页面从元素读取两样东西：

| 名称 | 内容 |
| --- | --- |
| 元素对象的 `summary` | 状态行的内容 `[状态, 文字]`。状态是 `ready`、`idle`、`warning` 或 `error` |
| 元素对象的 `busy` | 正在导入，或输入框里有还没导入的位置时为 `true`。页面这时不重新载入 |
| 事件 `kanshasai-subtitle-renderer:panel` | `summary` 可能变了。事件会传到外层元素 |

控制台不写 `vrchat-cache`，缓存位置由“高级设置”里的输入框决定。

## 修改

- 元素的源文件在 `kanshasai_subtitle_renderer/static/panel/`，只有这一份：控制台从内嵌的副本提供它，打包时再复制到发布包的 `panel/`。
- 改了 `panel.js` 里的文字后，按[翻译](development.md#翻译)的步骤更新译文；`messages.js` 由脚本生成。改了 `panel/` 里的任何文件后，[重新生成内嵌的页面](development.md#页面)。
- `panel.js` 不能使用页面上的其他脚本、元素和翻译，访问本工具只能通过 `api-base`。
- `panel.css` 的每条规则都以 `kanshasai-subtitle-renderer-panel` 开头。需要新的样式类或变量时，先确认它在[外观](#外观)的清单里；不在时，把样式写进 `panel.css`。
- 元素的测试在 `tests/frontend.test.js`，发布包里这些文件的检查见[打包时的检查](releasing.md#打包时的检查)。

## 相关

- [控制台](../reference/web-console.md)
- [制作与发布](releasing.md)
- [开发与测试](development.md)
