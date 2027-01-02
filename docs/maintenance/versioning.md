# 版本规范

版本号写成 `X.Y.Z`。下面的数字只是示例，当前版本以 `pyproject.toml` 为准。

| 位 | 什么时候升 | 示例 |
| --- | --- | --- |
| **X**（`major`） | 用法或格式和旧版不兼容 | 旧的字幕包要修改才能使用 |
| **Y**（`minor`） | 加了新功能，旧用法照样能用 | 支持一种新的字幕格式 |
| **Z**（`patch`） | 修 bug 或措辞，用法不变 | 修正一处错误提示 |

升一位时右边归零：从 `1.4.2` 升小版本是 `1.5.0`。稳定候选版加 `-RCx`，例如 `1.2.0-RC1`，稳定后成 `1.2.0`。

第一个发布的版本是 `1.0.0-RC1`，稳定后成 `1.0.0`。在那之前，仓库里的版本是 `0.0.0`，表示还没有发布过。

## 快照版

供测试的快照版写成 `X.Y.Z-alpha.YYYYMMDDHHMMSSmmm`。`alpha` 后面是北京时间（UTC+8）的年月日时分秒和三位毫秒，共 17 位。例如 `1.0.0-alpha.20261230014012345` 对应 2026-12-30 01:40:12.345（北京时间）。

时间戳由发布脚本生成。前面的 `X.Y.Z` 这样决定：

- 当前是稳定版：按待发布片段的最高升位计算；没有片段时升 Z。
- 当前是预发布版：沿用它的 `X.Y.Z`。

带 `-` 后缀的都是预发布版，在 GitHub 上标记为预发行版。稳定版不带后缀。

## 标签

Git 标签和 GitHub Release 的标题都是 `kanshasai-subtitle-renderer@<版本>`，例如 `kanshasai-subtitle-renderer@1.0.0`。不加 `v` 前缀，也不加系统或架构后缀。

## 版本记在哪里

版本写在三处，必须一致：

- `pyproject.toml` 的 `project.version`；
- `kanshasai_subtitle_renderer/__init__.py` 的 `__version__`；
- `uv.lock` 里 `kanshasai-subtitle-renderer` 包的 `version`。

平时不手动修改，发布时由 `scripts/release_changesets.py` 一起更新。升哪一位写在[发布片段](../../.changeset/README.md)里。

## 相关

- [制作与发布](releasing.md)
