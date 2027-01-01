"""命令窗口的请求日志。"""

from __future__ import annotations

from werkzeug.serving import WSGIRequestHandler


class ConsoleRequestHandler(WSGIRequestHandler):
    """只显示出错的请求。

    页面会不断检查状态，全部显示会把控制台地址和停止方法刷出命令窗口。
    """

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        if int(code) >= 400:
            super().log_request(code, size)
