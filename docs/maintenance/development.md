# 开发与测试

## 准备

需要 Python 3.9 以上、[uv](https://docs.astral.sh/uv/) 和 Node.js 18 以上。发布脚本和它的测试使用 Python 3.12。在仓库根目录运行：

```powershell
uv sync --python 3.12
uv run python packaging/build_renderer.py
```

`build_renderer.py` 下载并生成[字幕渲染器](subtitles.md#字幕渲染器)，没有它就不显示字幕。要测试头显或 VRChat 窗口上的字幕，还要[构建 SteamVR 组件](steamvr-overlay.md#构建)。

本页的命令都在仓库根目录运行。

## 运行

```powershell
uv run python -m kanshasai_subtitle_renderer
```

从源码运行时，运行目录是仓库根目录，字幕放在 `subtitles/`，设置保存在 `kanshasai-subtitle-renderer.config.json`，两者都不进入 Git。不想打开浏览器和 SteamVR 组件时，把环境变量 `KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER` 设为 `1`；其他变量见[环境变量](../reference/web-console.md#环境变量)。

改了 `templates/`、`static/` 或翻译后，要先[重新生成内嵌的页面](#页面)，再重新启动控制台。

## 检查

提交前运行，CI 也运行这些检查：

```powershell
uv run ruff format .
uv run ruff check .
uv run ty check
uv run python packaging/translations.py --check
uv run python packaging/embed_web.py --check
uv run python -m unittest discover -s tests -v
node --test tests/frontend.test.js tests/subtitles.test.js
```

- 打包的部分测试需要 7-Zip。
- 所有函数都要写类型注解，由 Ruff 检查。
- 测试不启动真正的程序，不打开浏览器，也不占用控制台的端口。调用 `webapp.main()` 的测试要设置 `KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER=1`，或替换打开浏览器的函数。
- SteamVR 组件有自己的 C++ 测试，见[测试](steamvr-overlay.md#测试)。

自动测试不包括 VRChat、SteamVR 和头显。改了计时、字幕页面或 SteamVR 组件后，要在实际环境里试一次。

### CI

| 工作流 | 什么时候运行 | 内容 |
| --- | --- | --- |
| [`ci.yml`](../../.github/workflows/ci.yml) | 每次推送和 PR | 上面的全部检查，能否生成字幕渲染器，以及在 Windows 上运行 Python 测试 |
| [`kanshasai-subtitle-renderer-overlay.yml`](../../.github/workflows/kanshasai-subtitle-renderer-overlay.yml) | 改了 `steamvr-overlay/`、`packaging/build_overlay.py` 或这个工作流 | 编译 SteamVR 组件，运行 C++ 测试，并提供构建产物 |
| [`links.yml`](../../.github/workflows/links.yml) | 改了 Markdown 文件或这个工作流 | 检查仓库内的链接 |
| [`security.yml`](../../.github/workflows/security.yml) | 每次推送和 PR | 检查提交里有没有密钥，检查工作流的写法 |
| [`release.yml`](../../.github/workflows/release.yml) | 维护者手动运行 | [发布新版本](releasing.md#发布步骤) |

## 源码分工

`kanshasai_subtitle_renderer/`：

| 文件 | 内容 |
| --- | --- |
| `webapp.py` | 网页、接口、访问限制和启动入口 |
| `service.py` | 缓存位置、状态、设置和官方场次 |
| `live_cache.py` | 查找 Live 缓存，读出开演设置。不写任何文件 |
| `subtitles/` | 字幕文件、字体、渲染器和演出进度，见[字幕包与字幕格式](subtitles.md) |
| `steamvr_overlay.py`、`desktop_subtitles.py` | 启动 SteamVR 组件，在头显或 VRChat 窗口上显示字幕；读写“随 SteamVR 自动启动‘感谢祭字幕渲染器！’” |
| `processes.py` | 检查 VRChat、SteamVR 和 SteamVR 组件是否在运行 |
| `settings.py` | 读写设置 |
| `errors.py` | 把系统错误换成用户能看懂的短句 |
| `i18n.py` | 选择页面语言，翻译文字、错误和警告 |
| `folder_picker.py` | Windows 的文件和文件夹选择窗口，以及在资源管理器里打开文件夹 |
| `command_window.py`、`request_log.py` | 随 SteamVR 启动时最小化命令窗口；命令窗口只显示出错的请求 |
| `elevation.py` | 检查是否以管理员身份运行 |
| `paths.py` | 运行目录里各个文件的位置 |
| `specs.py` | 默认端口、署名、演出时长和字幕渲染器的文件清单 |
| `templates/`、`static/`、`locale/` | 页面、样式、脚本、标题字体和翻译 |
| `static/panel/` | “字幕”一栏的页面组件，控制台和[加载本工具的其他程序](plugin.md)共用 |
| `embedded_web.py` | 由脚本生成，内容是上面三个文件夹 |

`packaging/`：

| 文件 | 内容 |
| --- | --- |
| `embed_web.py` | 生成 `embedded_web.py` |
| `translations.py` | 更新翻译文件 |
| `build_renderer.py` | 生成字幕渲染器 |
| `build_overlay.py` | 编译 SteamVR 组件 |
| `entrypoint.py`、`kanshasai-subtitle-renderer.spec` | 发布包里 exe 的入口和自检、PyInstaller 配置 |
| `plugin_files.py` | 生成发布包里的 `plugin.json`，并放入页面组件 |
| `package_release.py` | 检查并压缩发布包 |
| `README.txt` | 发布包附带的说明 |
| `subtitle-renderer/` | 字幕渲染器附带的说明和许可 |
| `fonts/KaguyaPopSans.ttf` | 完整的标题字体（Git LFS），不进入发布包 |

## 页面

改界面或文案前，先看[控制台设计规范](console-design.md)。

- 控制台使用的是 `embedded_web.py` 里的内容，不直接读 `templates/` 和 `static/`。改动后运行：

  ```powershell
  uv run python packaging/embed_web.py
  ```

- `static/` 里的新文件会自动收录。新的模板要加进 `packaging/embed_web.py` 的 `TEMPLATE_NAMES`。
- 页面有严格的内容安全策略（CSP），不能写内联脚本和 `style` 属性，也不能加载外部资源。
- “字幕”一栏是自定义元素 `kanshasai-subtitle-renderer-panel`，源文件在 `static/panel/`。它也放在其他程序的页面里，修改前先看[页面组件](plugin.md#页面组件)。
- 语言、外观和主题的按钮放在带 `data-preference` 的容器里，属性值是设置的字段名，按钮的 `value` 是保存的值。
- 新增设置时，在 `settings.py` 的 `DEFAULT_CONFIG` 和 `sanitize_config()` 里加上字段；只能选固定几个值的，还要加进 `PREFERENCE_CHOICES`。然后更新[保存的设置](../reference/web-console.md#保存的设置)。

`embedded_web.py` 合并时有冲突，先解决源文件的冲突，再重新生成。

## 翻译

原文是简体中文，译文有繁体中文、日文、英文、韩文和越南文。

| 位置 | 写法 |
| --- | --- |
| 模板和页面脚本 | `t("原文")`，变化的部分写成 `t("作者：{0}", name)` |
| Python 里返回给页面的状态、错误和警告 | `N_("原文")`；有变化的部分时写成 `Message(N_("配置保存失败：{0}。"), reason)`。返回页面前由 `localize()` 翻译 |
| 命令窗口和选择窗口的文字、只有直接调用接口才会遇到的错误 | 只写简体中文，不加标记 |

新增或修改原文后：

1. 运行 `uv run python packaging/translations.py`，更新 `locale/` 里的文件。
2. 在 `locale/zh_TW`、`ja`、`en`、`ko` 和 `vi` 的 `messages.po` 里填写译文，删除 `#, fuzzy` 标记。
3. 再运行一次 `translations.py`，然后运行 `uv run python packaging/embed_web.py`。

只手动修改 `messages.po`。`messages.pot`、`messages.mo`、`static/panel/messages.js` 和 `embedded_web.py` 由脚本生成。缺少译文时页面显示原文，测试会报错。

`static/panel/messages.js` 是“字幕”一栏自带的译文，只含 `static/panel/panel.js` 里写成 `t("原文")` 的文字。在 `panel.js` 里，`t("原文")` 不能写在模板字符串的 `${}` 里，否则这条文字不会进入 `messages.js`。

## 标题字体

页面标题使用 Kaguya Pop Sans，许可见 [`OFL.txt`](../../kanshasai_subtitle_renderer/static/fonts/OFL.txt)。网页里的 `static/fonts/KaguyaPopSans-title.woff2` 只含标题用到的字。字体里没有韩文，韩语的标题用普通字体。

标题或它的译文出现新的字，或不再使用某个字时：

1. 修改 `static/style.css` 里 `@font-face` 的 `unicode-range`。
2. 取得完整的字体，重新生成：

   ```powershell
   git lfs pull --include "packaging/fonts/*"
   uv run pyftsubset packaging/fonts/KaguyaPopSans.ttf --unicodes="<unicode-range 的内容>" --layout-features=kern,palt --name-IDs="*" --flavor=woff2 --output-file=kanshasai_subtitle_renderer/static/fonts/KaguyaPopSans-title.woff2
   ```

3. 运行 `uv run python packaging/embed_web.py`。

`tests/test_i18n.py` 检查字体有没有缺字或多余的字。

## 修改约定

- 修改功能时，在同一个 PR 里更新文档和测试，并写[发布片段](../../.changeset/README.md)。
- `README.md`、`docs/guide/` 和 `docs/reference/` 有六种语言，以简体中文为准。修改它们时，在同一个 PR 里更新 `docs/<语言>/` 里的对应页面。页面引用的控制台文字与 `locale/` 里的翻译一致。
- 不手动修改版本号，见[版本规范](versioning.md#版本记在哪里)。
- 依赖写在 `pyproject.toml`，修改后运行 `uv lock`，并提交 `uv.lock`。
- 工具不修改 VRChat 的任何文件，不注入 VRChat，也不读取它的内存。
- 不要提交字幕文件、VRChat 缓存、日志或个人设置。
- 注释写中文，只写在关键的地方，说明现在为什么这样做。

## 相关

- [制作与发布](releasing.md)
- [更新世界版本](updating-world-version.md)
