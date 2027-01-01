# 更新世界版本

感谢祭 Live 地图更新后，VRChat 会下载新的缓存，控制台认不出它，“Live 缓存”显示“未找到”。这时要更新两组数值：

| 数值 | 位置 | 怎样取得 |
| --- | --- | --- |
| 缓存里开演设置的位置和官方场次 | [`live_cache.py`](../../kanshasai_subtitle_renderer/live_cache.py) 开头的常量 | [用命令从新缓存取得](#更新缓存的常量) |
| 演出阶段和时长 | [`vrchat_log.py`](../../kanshasai_subtitle_renderer/subtitles/vrchat_log.py) 开头和 [`specs.py`](../../kanshasai_subtitle_renderer/specs.py) | [看一场演出，用日志核对](#核对演出时间) |

当前支持的世界版本写在 `live_cache.py` 常量上方的注释里。

## 取得官方原版缓存

1. 启动 VRChat，进入感谢祭 Live 地图，等新版本下载并载入完成，然后退出 VRChat。
2. 在[缓存文件夹](../reference/files.md#live-缓存的位置)里找到新的 `__data`。它约 1.7 GB，修改时间就是刚才下载的时间。
3. 把它复制到仓库以外的位置。

必须是 VRChat 下载的原样文件，否则取得的官方场次可能是错的。缓存文件不能提交到仓库。

## 更新缓存的常量

1. 在仓库根目录运行：

   ```powershell
   uv run python -m kanshasai_subtitle_renderer.live_cache "<复制出来的缓存文件>"
   ```

   命令只读取这个文件，输出这些常量：

   | 常量 | 内容 |
   | --- | --- |
   | `TARGET_NODE_LAYOUT` | 缓存里各部分的名称、偏移、大小和标志，用来认出这个世界版本 |
   | `EVENT_TABLE_OFFSET`、`EVENT_TABLE_LENGTH` | 场次所在的变量表 |
   | `OFFICIAL_EVENTS` | 官方场次，日本时间 |
   | `EVENT_TEXT_POSITIONS` | 各场次在变量表里的位置 |
   | `DEBUG_ACTIVE_OFFSET`、`DEBUG_TABLE_OFFSET`、`DEBUG_TABLE_LENGTH`、`DEBUG_TIME_POSITION` | 地图里 `DebugLive` 对象的开演设置 |

2. 用输出替换 `live_cache.py` 里的同名常量，并修改上方注释里的世界版本。运行 `uv run ruff format .` 整理格式。
3. 核对 `OFFICIAL_EVENTS` 和官方公布的场次一致。
4. 运行[全部检查](development.md#检查)。

命令报错时，说明地图的结构变了，或解不开缓存：

- “应该只有一个变量表含有 …”或“找不到 DebugLive。”：地图里的名称或对象变了，要先修改 `derive_constants()` 和 `read_installed_show()`。
- “记录 AES-GCM 校验失败 …”：密钥由 `WORLD_ID` 和 `WORLD_PEPPER` 算出。地图换了世界编号时，要修改 `WORLD_ID`，日志也靠它认出 Live 地图。

## 核对演出时间

看完一场官方场次，再打开 VRChat 的[日志](../reference/files.md#只读取的文件)，搜索 `[LivePhase]`。每一行是一次阶段变化：

```text
[LivePhase] ShowBeforeRay -> ShowRay (now=1798642490.4, event=0)
```

`now` 是 Unix 时间，`event` 是场次在 `OFFICIAL_EVENTS` 里的序号，从 0 开始。把这一场的开演时间换成 Unix 时间，然后核对：

| 数值 | 怎样核对 |
| --- | --- |
| `SHOW_BEFORE_RAY`、`SHOW_RAY` | 演出中的两个阶段的名称没有变 |
| `RAY_SECONDS` | 等于 `ShowBeforeRay -> ShowRay` 这一行的 `now` 减去开演时间，再减 0.1 秒 |
| `LIVE_EVENT_DURATION_SECONDS`（`specs.py`） | 等于离开 `ShowRay` 那一行的 `now` 减去开演时间 |

日志的误差在 0.2 秒以内，差别更大时才需要修改。`RAY_SECONDS` 相差超过 1 秒时，命令窗口也会提示“VRChat 日志里的演出进度与开演时间相差 … 秒”。

`specs.py` 的 `BROADCAST_SHOW_START_SECONDS` 是官方直播录像里演出开始的时间，只和录像有关，地图更新时不用改。

## 在 VRChat 里确认

1. 控制台的“状态详情”里，“Live 缓存”是“官方原版”。
2. 关于页的官方场次正确。
3. 进入 Live 地图，状态从“等待进入 Live 地图”变成“等待开演，还有 …”。
4. 官方场次开始后，字幕和演出对得上，Ray 开始以后也对得上。

最后按[制作与发布](releasing.md)写发布片段，发布新版本。

## 相关

- [演出进度](subtitles.md#演出进度)
- [开发与测试](development.md)
