"""可选的字幕功能：字幕格式、字幕文件夹、演出进度和接口。

字幕是第三方内容，工具不制作、不附带、也不分发。没有字幕时其他功能不受影响，页面也不提字幕。
"""

from .routes import create_subtitle_blueprint
from .state import SubtitleState

__all__ = ["SubtitleState", "create_subtitle_blueprint"]
