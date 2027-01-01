"""运行目录里各个文件的位置。"""

import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
if getattr(sys, "frozen", False):
    PROJECT_ROOT = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = PACKAGE_DIR.parent
# 字幕放在运行目录的这个文件夹里，可以是单个文件，也可以是字幕包文件夹。
SUBTITLES_DIR_NAME = "subtitles"
# 字幕渲染器在运行目录的这个文件夹里。
RENDERER_DIR_NAME = "subtitle-renderer"
