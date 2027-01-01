# SteamVR 组件

SteamVR 组件是 Windows 小程序 `kanshasai-subtitle-renderer-steamvr-overlay.exe`，在 SteamVR 底部栏显示控制台，也负责把字幕显示在头显视野里或 VRChat 窗口上。本页说明它怎样工作、怎样构建和修改；使用方法见[在 VR 里使用](../reference/web-console.md#在-vr-里使用)。

组件是可选的：没有它，控制台只在桌面打开，字幕只能在 OBS 或浏览器里显示，不会报错。

## 怎样工作

- 控制台（Python）是唯一的服务，保存全部设置。组件只是另一个打开控制台页面的窗口，不保存设置；WebView2 保存的文件见[工具写入的文件](../reference/files.md#工具写入的文件)。
- SteamVR 运行时，控制台自动启动组件。控制台或 SteamVR 结束时，组件自己退出。组件不会启动 SteamVR，也不会结束控制台。
- 启动失败，或页面 2 分钟内没有载入时，控制台最多重试 3 次，SteamVR 重新启动后再从头开始。
- 头显里的字幕出错时，组件自动重新载入字幕，控制台页面不受影响。
- 本工具由其他程序启动时，组件没有图标和面板，只显示字幕，见[由其他程序启动时](#由其他程序启动时)。
- 头显里只看得到页面本身。日历、下拉列表（`<select>`）和选择文件夹会另开一个窗口，在头显里看不到，所以给页面添加控件时不要用它们，或者在组件里隐藏。
- 组件要显示网页，不能用管理员权限运行，所以控制台以管理员身份运行时不启动组件。

SteamVR 用应用标识 `tsukuyomi.kanshasai_subtitles` 记住“随 SteamVR 自动启动‘感谢祭字幕渲染器！’”。它写在 `steamvr-overlay/kanshasai-subtitles.vrmanifest`、`steamvr-overlay/src/win/autolaunch.cpp` 和 `overlay_target.cpp`，要相同。标识和登记文件的名字都和程序的名字不同；改动其中一个后，已经勾选的用户要重新勾选。

各项做法的原因写在对应代码的注释里。

## 在 VRChat 窗口上显示字幕

不通过 SteamVR 玩时，控制台用 `--desktop` 启动同一个程序，在 VRChat 窗口上显示透明的[字幕页面](subtitles.md#字幕页面)。使用者要满足的条件见[显示字幕的条件](../reference/web-console.md#显示字幕的条件)。

- 启动条件：VRChat 在运行，SteamVR 没有运行，选中了一份能用的字幕，并且字幕渲染器完整。控制台每 5 秒检查一次。
- 窗口正好盖住 VRChat 窗口的画面部分，随它移动和改变大小，并紧跟在它的上一层：挡住 VRChat 的窗口也会挡住字幕。VRChat 最小化时字幕隐藏。以管理员身份运行的窗口挡住 VRChat 时，字幕先隐藏。
- 鼠标和键盘操作直接交给 VRChat。字幕窗口不会成为当前窗口，也不出现在任务栏和 Alt+Tab 里。
- 这是一个独立的窗口。组件不向 VRChat 注入代码，不读取它的内存，也不打开它的进程。
- SteamVR 启动后组件退出，改由头显显示字幕；SteamVR 退出而 VRChat 还在运行时，字幕回到 VRChat 窗口。控制台结束后组件立即退出，VRChat 关闭约 10 秒后退出。
- 启动失败时最多重试 3 次，VRChat 重新启动后再从头开始。
- 不显示字幕时，组件继续运行，页面是空的。

## 由其他程序启动时

带 [`--parent-pid`](../reference/web-console.md#启动选项) 启动控制台时，界面由启动本工具的程序显示。控制台启动组件时不写 `--url` 和 `--icon`：

- 组件不在 SteamVR 底部栏显示图标和面板，只在头显视野里显示字幕。
- 启动条件：SteamVR 在运行，选中了一份能用的字幕，并且字幕渲染器完整。控制台每 5 秒检查一次。
- 启动后不显示字幕时，组件继续运行，页面是空的。
- 字幕出错时组件退出，控制台重新启动它，重试的规则和有面板时相同。
- VRChat 窗口上的字幕和单独运行时相同。

## 构建

需要 Windows x64、Visual Studio 和 Python。安装 Visual Studio 时勾选“使用 C++ 的桌面开发”，其中包含 CMake。

在“Developer PowerShell for VS”里，从仓库根目录运行：

```powershell
uv run python packaging/build_overlay.py
```

完成后 `steamvr-overlay/dist/` 里正好有 5 个文件：

| 文件 | 内容 |
| --- | --- |
| `kanshasai-subtitle-renderer-steamvr-overlay.exe` | 组件程序 |
| `openvr_api.dll` | SteamVR 的接口库 |
| `kanshasai-subtitles.vrmanifest` | “随 SteamVR 自动启动‘感谢祭字幕渲染器！’”的登记文件 |
| `icon.png` | 底部栏图标，取自 `kanshasai_subtitle_renderer/static/favicon.ico` |
| `LICENSES.txt` | OpenVR 和 WebView2 的许可 |

从源码启动控制台时，会直接使用 `steamvr-overlay/dist/` 里的组件。打包时，这个文件夹会复制成发布包里的 `steamvr-overlay/`，见[制作与发布](releasing.md#本地构建)。

构建时会从官方地址下载 OpenVR 和 WebView2 的开发文件。版本和 SHA-256 写在 [`steamvr-overlay/third_party/dependencies.cmake`](../../steamvr-overlay/third_party/dependencies.cmake)，两者必须一起修改；没有填写或不一致时构建会停止。不能联网时，把环境变量 `KSUB_OPENVR_ROOT` 和 `KSUB_WEBVIEW2_ROOT` 设为本地已有的 OpenVR 仓库和解压后的 WebView2 包。

### 使用 CI 构建的组件

没有 Visual Studio 时，可以下载 CI 构建好的组件来测试：

1. 在 GitHub Actions 打开 [SteamVR 组件检查](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/actions/workflows/kanshasai-subtitle-renderer-overlay.yml) 的一次运行，下载构建产物 `kanshasai-subtitle-renderer-overlay`。构建产物保留 7 天。
2. 关闭控制台，把里面的 5 个文件解压到 `kanshasai-subtitle-renderer.exe` 旁边的 `steamvr-overlay` 文件夹；从源码运行时解压到 `steamvr-overlay/dist/`。
3. 重新启动控制台。

## 测试

`src/core/` 不依赖 Windows，在 Linux 和 macOS 上也能编译和测试。从仓库根目录运行：

```bash
cmake -S steamvr-overlay -B steamvr-overlay/build
cmake --build steamvr-overlay/build --parallel
ctest --test-dir steamvr-overlay/build --output-on-failure
```

在 Windows 上先运行 `build_overlay.py`，再运行 `ctest --test-dir steamvr-overlay/build --build-config Release --output-on-failure`。装有 Node.js 时，还会测试发给页面的输入框脚本。

自动测试不会打开 SteamVR。改了 `src/win/` 后，需要戴上头显检查：图标出现（用 Steam Frame 串流时可能显示为“?”）、页面显示清楚、点按和滚动位置正确、键盘能输入，以及退出 SteamVR 或关闭命令窗口后组件退出。还要带 `--parent-pid` 启动一次控制台，检查底部栏没有图标，头显里的字幕照常显示。改了 VRChat 窗口上的字幕后，还要在 VRChat 里检查：字幕跟随窗口、鼠标和键盘照常操作、切换到其他窗口时字幕被挡住。

## 目录

```text
steamvr-overlay/
├── CMakeLists.txt                           构建配置；程序版本取自 pyproject.toml
├── kanshasai-subtitles.vrmanifest   “随 SteamVR 自动启动‘感谢祭字幕渲染器！’”的登记文件
├── src/
│   ├── core/                                不依赖 Windows 的部分：启动参数、尺寸、窗口的位置和层次、输入换算、刷新节奏、键盘消息、状态文件
│   └── win/                                 Windows 部分：WebView2 页面、画面传递、SteamVR 面板、VRChat 窗口上的字幕和自动启动
├── tests/                                   src/core/ 的测试
├── third_party/
│   └── dependencies.cmake                   OpenVR 和 WebView2 的版本、校验值和下载
├── build/                                   编译中间文件（不进入 Git）
└── dist/                                    构建结果（不进入 Git）
```

控制台一侧的代码在 [`kanshasai_subtitle_renderer/steamvr_overlay.py`](../../kanshasai_subtitle_renderer/steamvr_overlay.py)，桌面字幕的部分在 [`kanshasai_subtitle_renderer/desktop_subtitles.py`](../../kanshasai_subtitle_renderer/desktop_subtitles.py)。

## 启动参数

控制台会自动填写这些参数，只有单独调试组件时才需要手动写：

| 参数 | 内容 |
| --- | --- |
| `--url` | 控制台地址，只接受本机地址。不写时没有图标和面板，只在视野里显示字幕，这时要写 `--subtitles-url` |
| `--icon` | 图标 PNG 的完整路径，写了 `--url` 时必填 |
| `--parent-pid` | 控制台的进程编号；这个进程结束时组件退出 |
| `--subtitles-url` | 在视野里显示一个透明的[字幕页面](subtitles.md#字幕页面)。写了 `--url` 时可选，必须和它同源 |
| `--desktop` | 不连接 SteamVR，只把字幕显示在 VRChat 窗口上。要同时写 `--subtitles-url` 和 `--parent-pid`，不能写 `--url`、`--icon`、`--autolaunch` 和 `--manifest` |
| `--status-file` | 可选。写入运行状态的文件 |
| `--autolaunch` | `on`、`off` 或 `query`：打开、关闭或读取“随 SteamVR 自动启动‘感谢祭字幕渲染器！’”，执行后立即退出；要同时写 `--manifest` |
| `--manifest` | `kanshasai-subtitles.vrmanifest` 的完整路径 |

退出代码和状态文件的内容见 [`steamvr-overlay/src/core/status_report.h`](../../steamvr-overlay/src/core/status_report.h)。修改时同步修改 `steamvr_overlay.py`。

## 相关

- [开发与测试](development.md)
- [字幕包与字幕格式](subtitles.md)
- [制作与发布](releasing.md)
