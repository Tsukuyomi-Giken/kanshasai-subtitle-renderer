from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

from werkzeug.serving import WSGIRequestHandler

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from kanshasai_subtitle_renderer.request_log import ConsoleRequestHandler  # noqa: E402


class RequestLogTest(unittest.TestCase):
    def test_only_failures_are_logged(self) -> None:
        for code, logged in ((200, False), (304, False), (404, True), (500, True)):
            with self.subTest(code=code):
                handler = ConsoleRequestHandler.__new__(ConsoleRequestHandler)
                with mock.patch.object(WSGIRequestHandler, "log_request") as log_request:
                    handler.log_request(code)
                self.assertEqual(log_request.called, logged)


if __name__ == "__main__":
    unittest.main()
