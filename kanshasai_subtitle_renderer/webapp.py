"""Kanshasai Subtitle Renderer 的 Flask 控制台和启动入口。"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import socket
import sys
import threading
import time
import uuid
import webbrowser
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any, Optional, cast
from urllib.parse import urlsplit

from flask import Flask, Response, abort, jsonify, render_template, request
from flask.json.provider import DefaultJSONProvider
from flask.typing import ResponseReturnValue
from jinja2 import DictLoader
from werkzeug.exceptions import HTTPException

from . import __version__, embedded_web
from .command_window import minimize_command_window
from .desktop_subtitles import create_desktop_subtitles
from .errors import error_summary, friendly_error
from .i18n import N_, Message, localize, page_context
from .live_cache import ToolError
from .processes import wait_for_exit
from .request_log import ConsoleRequestHandler
from .service import ConsoleService, loopback_base_url
from .settings import COLOR_SCHEMES, THEMES
from .specs import DEFAULT_PORT, ICON_ARTISTS, LIVE_EVENT_DURATION_SECONDS, THEME_DESIGNERS
from .steamvr_overlay import (
    FROM_STEAMVR_OPTION,
    OVERLAY_USER_AGENT,
    SERVER_START_DELAY,
    AutolaunchSetting,
    create_headset_subtitles,
    create_supervisor,
    find_helper,
)
from .subtitles import SubtitleState, create_subtitle_blueprint
from .subtitles.renderer import READY

# 再次启动时，靠这个路径和内容认出已经在运行的控制台。
HEALTH_PATH = "/api/health"
HEALTH_BODY = b"kanshasai-subtitle-renderer\n"
# 服务器开始监听后才写状态文件。等这么久还没有监听就不写了。
STATUS_FILE_WAIT_SECONDS = 30.0
DEFAULT_ALLOWED_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
WILDCARD_BIND_HOSTS = frozenset({"", "0.0.0.0", "::", "0:0:0:0:0:0:0:0"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
NO_STORE_ENDPOINTS = frozenset({"index", "about", "subtitles"})
API_ERROR_LOGS = {
    "api_status": "status failed",
    "api_cache_location": "cache location update failed",
    "api_config_get": "config read failed",
    "api_config_update": "config update failed",
    "api_steamvr_get": "SteamVR autostart read failed",
    "api_steamvr_update": "SteamVR autostart update failed",
}
API_ERROR_MESSAGES = {
    "api_config_get": N_("配置读取失败：{0}。"),
    "api_config_update": N_("配置保存失败：{0}。"),
}
JSON_OBJECT_ERROR = "请求体必须是 JSON 对象。"
ALLOWED_HOSTS_ENV_VAR = "KANSHASAI_SUBTITLE_RENDERER_ALLOWED_HOSTS"
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)
# 字幕渲染器是 WebAssembly，要多放行一项。只给字幕页面和渲染器的文件，控制台页面保持严格。
# 渲染器的文件也要带，因为 worker 遵守的是它自己脚本文件的 CSP，不是页面的。
WASM_CONTENT_SECURITY_POLICY = CONTENT_SECURITY_POLICY.replace(
    "script-src 'self'", "script-src 'self' 'wasm-unsafe-eval'"
)
WASM_ENDPOINTS = frozenset({"subtitles", "subtitles.renderer_file"})


class JsonObjectError(Exception):
    """API 请求的内容不是 JSON 对象。"""


def static_bytes(name: str) -> bytes:
    content = embedded_web.STATIC_FILES[name]
    return content if isinstance(content, bytes) else content.encode("utf-8")


def _parse_host(value: str) -> Optional[tuple[str, Optional[int]]]:
    """把 Host 请求头拆成小写的主机名和端口；没有写端口时为 None，格式不对时返回 None。"""
    host = value.strip().lower()
    port_text = ""
    if host.startswith("["):
        end = host.find("]")
        if end == -1:
            return None
        hostname = host[1:end]
        remainder = host[end + 1 :]
        if remainder.startswith(":"):
            port_text = remainder[1:]
        elif remainder:
            return None
    elif host.count(":") == 1:
        hostname, _, port_text = host.partition(":")
    else:
        hostname = host
    port: Optional[int] = None
    if port_text:
        if not port_text.isdigit():
            return None
        port = int(port_text)
        if not 1 <= port <= 65535:
            return None
    hostname = hostname.rstrip(".")
    if not hostname:
        return None
    return hostname, port


def _allowed_hosts(extra: Iterable[str]) -> frozenset[str]:
    allowed = set(DEFAULT_ALLOWED_HOSTS)
    for value in extra:
        parsed = _parse_host(str(value))
        if parsed is not None and parsed[0] not in WILDCARD_BIND_HOSTS:
            allowed.add(parsed[0])
    return frozenset(allowed)


def _bind_extra_allowed_hosts(host: str) -> tuple[str, ...]:
    """监听某个具体的非本机地址时，返回要额外放行的主机名。"""
    parsed = _parse_host(host)
    if parsed is None:
        return ()
    hostname = parsed[0]
    if hostname in WILDCARD_BIND_HOSTS or hostname in DEFAULT_ALLOWED_HOSTS:
        return ()
    return (hostname,)


def _configured_allowed_hosts(value: str) -> tuple[str, ...]:
    hosts = (part.strip() for part in value.replace(",", " ").split())
    return tuple(dict.fromkeys(host for host in hosts if host))


def _extra_allowed_hosts(host: str, configured: str) -> tuple[str, ...]:
    candidates = (*_bind_extra_allowed_hosts(host), *_configured_allowed_hosts(configured))
    return tuple(dict.fromkeys(candidates))


def _host_is_allowed(allowed_hosts: frozenset[str]) -> bool:
    parsed = _parse_host(request.host)
    return parsed is not None and parsed[0] in allowed_hosts


def _origin_is_same() -> bool:
    origin = request.headers.get("Origin")
    if origin is None or not origin.strip():
        return True
    try:
        parsed = urlsplit(origin)
        origin_host = parsed.hostname
        origin_port = parsed.port
    except ValueError:
        return False
    if parsed.scheme != request.scheme or not origin_host or parsed.username is not None or parsed.password is not None:
        return False
    request_host = _parse_host(request.host)
    if request_host is None:
        return False
    hostname, port = request_host
    if origin_host.rstrip(".").lower() != hostname:
        return False
    default_port = 443 if parsed.scheme == "https" else 80
    return (origin_port if origin_port is not None else default_port) == (port if port is not None else default_port)


def _is_api_request() -> bool:
    return request.path.startswith("/api/")


def _is_overlay_request() -> bool:
    return OVERLAY_USER_AGENT in request.headers.get("User-Agent", "")


def _json_object() -> dict[str, Any]:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise JsonObjectError
    return payload


def _reject_request(status: int, message: Optional[str]) -> ResponseReturnValue:
    if _is_api_request():
        return jsonify(ok=False, error=message), status
    return Response(message, status=status, mimetype="text/plain")


def _can_bind(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def _find_available_port(host: str, start_port: int) -> Optional[int]:
    for candidate in range(start_port, 65536):
        if _can_bind(host, candidate):
            return candidate
    return None


def _find_existing_console(host: str, start_port: int) -> Optional[int]:
    """在起始端口及其后连续被占用的端口里，查找已经运行的本工具控制台。"""
    for candidate in range(start_port, 65536):
        if _can_bind(host, candidate):
            return None
        if _existing_console(candidate):
            return candidate
    return None


def _existing_console(port: int) -> bool:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.7)
        try:
            conn.request("GET", HEALTH_PATH)
            response = conn.getresponse()
            body = response.read(128)
            return response.status == 200 and body == HEALTH_BODY
        finally:
            conn.close()
    except (OSError, http.client.HTTPException):
        return False


def _options(arguments: Sequence[str]) -> argparse.Namespace:
    """启动选项。后三个给启动本工具的其他程序使用。"""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument(FROM_STEAMVR_OPTION, action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--parent-pid", type=int)
    parser.add_argument("--status-file", type=Path)
    return parser.parse_known_args(arguments)[0]


def _write_status(path: Optional[Path], url: str, process_id: Optional[int]) -> None:
    """把控制台的地址写进状态文件。先写临时文件再改名，读的一方不会读到半个文件。"""
    if path is None:
        return
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps({"url": url, "pid": process_id}), encoding="utf-8")
        os.replace(temporary, path)
    except OSError as exc:
        print(f"无法写入状态文件：{error_summary(exc)}。")


def _write_status_when_listening(path: Path, url: str, port: int) -> None:
    deadline = time.monotonic() + STATUS_FILE_WAIT_SECONDS
    while not _existing_console(port):
        if time.monotonic() >= deadline:
            return
        time.sleep(0.1)
    _write_status(path, url, os.getpid())


def _stop_with(parent: int, stop_helpers: Callable[[], None]) -> None:
    """启动本工具的程序结束后，本工具也结束。

    直接退出，不模拟 Ctrl+C：被其他程序在后台启动时，Ctrl+C 可能已被忽略。
    """
    wait_for_exit(parent)
    stop_helpers()
    os._exit(0)


def _in_background(function: Any, *args: object) -> None:
    threading.Thread(target=function, args=args, daemon=True).start()


def _pause_before_close() -> None:
    print("按 Enter 键关闭此窗口。")
    try:
        input()
    except (EOFError, KeyboardInterrupt):
        pass


def create_app(
    service: Optional[ConsoleService] = None,
    *,
    extra_allowed_hosts: Iterable[str] = (),
    autolaunch: Optional[AutolaunchSetting] = None,
    subtitle_state: Optional[SubtitleState] = None,
) -> Flask:
    app = Flask(
        __name__,
        template_folder=None,
        static_folder=None,
    )
    app.jinja_loader = DictLoader(embedded_web.TEMPLATES)
    cast(DefaultJSONProvider, app.json).ensure_ascii = False
    svc = service or ConsoleService()
    steamvr_autolaunch = autolaunch if autolaunch is not None else AutolaunchSetting(find_helper())

    def localized(message: Optional[str]) -> Optional[str]:
        """把错误或警告翻译成页面的语言。没有消息时返回 None。"""
        return None if message is None else localize(message, svc.language())

    def config_answer(config: dict[str, Any]) -> ResponseReturnValue:
        config = {
            key: localized(value) if key in ("load_error", "save_error") else value for key, value in config.items()
        }
        return jsonify(ok=True, **config)

    @app.context_processor
    def page_variables() -> dict[str, Any]:
        config = svc.get_config()["config"]
        return {
            **page_context(config["language"]),
            "color_schemes": COLOR_SCHEMES,
            "color_scheme": config["color_scheme"],
            "themes": THEMES,
            "theme": config["theme"],
            # 戴着头显时看不到桌面上的对话框和浏览器，所以面板里不放会打开它们的按钮和链接。
            "in_overlay": _is_overlay_request(),
        }

    allowed_hosts = _allowed_hosts(extra_allowed_hosts)

    @app.after_request
    def add_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        needs_wasm = request.endpoint in WASM_ENDPOINTS
        response.headers.setdefault(
            "Content-Security-Policy", WASM_CONTENT_SECURITY_POLICY if needs_wasm else CONTENT_SECURITY_POLICY
        )
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=()")
        if _is_api_request() or request.endpoint in NO_STORE_ENDPOINTS:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.before_request
    def validate_request() -> Optional[ResponseReturnValue]:
        if not _host_is_allowed(allowed_hosts):
            app.logger.warning("rejected request with untrusted Host header: %r", request.host)
            return _reject_request(400, localized(N_("Host 不在允许列表内。")))
        if request.method not in SAFE_METHODS and not _origin_is_same():
            app.logger.warning("rejected request with untrusted Origin header: %r", request.headers.get("Origin"))
            return _reject_request(403, localized(N_("Origin 与当前站点不一致。")))
        return None

    @app.errorhandler(JsonObjectError)
    def handle_json_object_error(_exc: JsonObjectError) -> ResponseReturnValue:
        return jsonify(ok=False, error=JSON_OBJECT_ERROR), 400

    @app.errorhandler(ToolError)
    def handle_tool_error(exc: ToolError) -> ResponseReturnValue:
        if not _is_api_request():
            raise exc
        return jsonify(ok=False, error=localized(exc.args[0])), 400

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception) -> ResponseReturnValue:
        if isinstance(exc, HTTPException):
            return exc.get_response()
        if not _is_api_request():
            raise exc
        endpoint = request.endpoint or ""
        app.logger.exception(API_ERROR_LOGS.get(endpoint, "api request failed"))
        source = API_ERROR_MESSAGES.get(endpoint)
        message = Message(source, error_summary(exc)) if source else friendly_error(exc)
        return jsonify(ok=False, error=localized(message)), 500

    @app.get("/")
    def index() -> ResponseReturnValue:
        return render_template("index.html")

    @app.get("/about")
    def about() -> ResponseReturnValue:
        return render_template(
            "about.html",
            icon_artists=ICON_ARTISTS,
            live_duration=LIVE_EVENT_DURATION_SECONDS,
            theme_designers=THEME_DESIGNERS,
            version=__version__,
            schedule=svc.event_schedule(),
        )

    @app.get("/subtitles")
    def subtitles() -> ResponseReturnValue:
        """只显示字幕的页面。在组件里或带 ``?transparent=1`` 时背景透明。"""
        transparent = _is_overlay_request() or request.args.get("transparent") == "1"
        return render_template("subtitles.html", transparent=transparent)

    @app.get("/api/status")
    def api_status() -> ResponseReturnValue:
        status = svc.status()
        return jsonify({**status, "cache_location_error": localized(status["cache_location_error"])})

    @app.get("/favicon.ico")
    def favicon() -> ResponseReturnValue:
        response = Response(embedded_web.FAVICON_ICO, mimetype="image/x-icon")
        response.headers["Cache-Control"] = "no-cache"
        response.set_etag(hashlib.sha256(embedded_web.FAVICON_ICO).hexdigest())
        return response.make_conditional(request)

    @app.post("/api/cache-location")
    def api_cache_location() -> ResponseReturnValue:
        payload = _json_object()
        if payload.get("browse") is True:
            if _is_overlay_request():
                raise ToolError(N_("SteamVR 面板里不能选择文件夹，请直接填写缓存位置。"))
            selected = svc.pick_cache_folder(payload.get("path"))
            if selected is None:
                return jsonify(ok=True, cancelled=True)
            location = svc.set_cache_location(selected)
        else:
            location = svc.set_cache_location(payload.get("path"))
        result: dict[str, Any] = {"ok": True, "cache_location": location}
        if svc.settings_error:
            result["warning"] = localized(svc.settings_error)
        return jsonify(result)

    @app.get("/api/config")
    def api_config_get() -> ResponseReturnValue:
        return config_answer(svc.get_config())

    @app.post("/api/config")
    def api_config_update() -> ResponseReturnValue:
        payload = _json_object()
        return config_answer(svc.update_config(payload))

    @app.get("/api/steamvr")
    def api_steamvr_get() -> ResponseReturnValue:
        available = steamvr_autolaunch.available
        return jsonify(ok=True, available=available, autolaunch=steamvr_autolaunch.read() if available else None)

    @app.post("/api/steamvr")
    def api_steamvr_update() -> ResponseReturnValue:
        enabled = _json_object().get("autolaunch")
        if not isinstance(enabled, bool):
            raise ToolError("autolaunch 必须是 true 或 false。")
        if not steamvr_autolaunch.available:
            raise ToolError(N_("找不到 SteamVR 组件。\n请重新解压下载的压缩包。"))
        if not steamvr_autolaunch.write(enabled):
            raise ToolError(N_("SteamVR 没有保存这项设置。\n请启动 SteamVR，然后重试。"))
        return jsonify(ok=True, available=True, autolaunch=enabled)

    @app.get(HEALTH_PATH)
    def health() -> ResponseReturnValue:
        return Response(HEALTH_BODY, mimetype="text/plain")

    @app.get("/static/<path:filename>")
    def static(filename: str) -> ResponseReturnValue:
        if filename not in embedded_web.STATIC_FILES or filename not in embedded_web.STATIC_MIMETYPES:
            abort(404)
        encoded = static_bytes(filename)
        response = Response(encoded, mimetype=embedded_web.STATIC_MIMETYPES[filename])
        response.headers["Cache-Control"] = "no-cache"
        response.set_etag(hashlib.sha256(encoded).hexdigest())
        return response.make_conditional(request)

    app.register_blueprint(create_subtitle_blueprint(subtitle_state or SubtitleState(svc)))
    return app


def main(argv: Optional[Sequence[str]] = None) -> int:
    options = _options(sys.argv[1:] if argv is None else argv)
    from_steamvr = options.from_steamvr
    # 带 --parent-pid 时，本工具是另一个程序的一部分：随它结束，不等用户按键，不登记随 SteamVR 启动，
    # 在 SteamVR 里也没有自己的面板。
    parent = options.parent_pid
    if parent is not None and wait_for_exit(parent, 0):
        return 0
    if from_steamvr:
        minimize_command_window()
    open_pages = os.environ.get("KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER") != "1"
    open_browser = open_pages and not options.no_browser
    host = os.environ.get("KANSHASAI_SUBTITLE_RENDERER_HOST", "127.0.0.1")
    try:
        port = int(os.environ.get("KANSHASAI_SUBTITLE_RENDERER_PORT", str(DEFAULT_PORT)))
    except ValueError:
        print("KANSHASAI_SUBTITLE_RENDERER_PORT 必须是整数。")
        return 1
    if not 1 <= port <= 65535:
        print("端口必须在 1 到 65535 之间。")
        return 1

    existing_port = _find_existing_console(host, port)
    if existing_port is not None:
        url = loopback_base_url(existing_port)
        _write_status(options.status_file, url, None)
        if from_steamvr or parent is not None:
            # 正在运行的控制台启动时已经打开过页面，SteamVR 面板也由它显示。命令窗口可能已经最小化或没有显示，
            # 用户看不到提示，等待 Enter 会一直留着这个进程，所以直接退出。
            return 0
        print(f"“感谢祭字幕渲染器！”控制台已在运行：{url}")
        print("本次启动不会重复开启服务，请使用已运行的控制台。")
        if open_browser:
            webbrowser.open(url)
        _pause_before_close()
        return 0

    if not _can_bind(host, port):
        selected = _find_available_port(host, port + 1) if port < 65535 else None
        if selected is None:
            print(f"端口 {port} 被占用，后面没有可用端口。")
            return 1
        print(f"端口 {port} 被占用，改用 {selected}。")
        port = selected
    url = loopback_base_url(port)

    service = ConsoleService(port=port)
    extra_allowed_hosts = _extra_allowed_hosts(host, os.environ.get(ALLOWED_HOSTS_ENV_VAR, ""))
    subtitles = SubtitleState(service)
    autolaunch = AutolaunchSetting(None) if parent is not None else None
    app = create_app(service, extra_allowed_hosts=extra_allowed_hosts, autolaunch=autolaunch, subtitle_state=subtitles)
    print("“感谢祭字幕渲染器！”控制台")
    print(f"地址：{url}")
    print("演出结束前请保持这个窗口打开。")
    print("按 Ctrl+C 停止。")
    # KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER 表示只要服务，不要任何界面，所以组件也不启动。
    if not open_pages:
        overlay = None
    elif parent is None:
        overlay = create_supervisor(url, subtitles=lambda: subtitles.renderer.state() == READY)
    else:
        # 界面由启动本工具的程序显示，所以组件只在头显视野里显示字幕。
        overlay = create_headset_subtitles(url, wanted=subtitles.active)
    desktop = create_desktop_subtitles(url, wanted=subtitles.active) if open_pages else None
    supervisors = [supervisor for supervisor in (overlay, desktop) if supervisor is not None]
    for supervisor in supervisors:
        supervisor.start()
    if open_browser:
        opener = threading.Timer(SERVER_START_DELAY, webbrowser.open, args=(url,))
        opener.daemon = True
        opener.start()
    if options.status_file is not None:
        _in_background(_write_status_when_listening, options.status_file, url, port)
    if parent is not None:
        _in_background(_stop_with, parent, lambda: [supervisor.stop() for supervisor in supervisors])
    try:
        app.run(
            host=host,
            port=port,
            debug=False,
            use_reloader=False,
            threaded=True,
            request_handler=ConsoleRequestHandler,
        )
    except OSError as exc:
        print(f"无法启动服务：{error_summary(exc)}。")
        return 1
    finally:
        for supervisor in supervisors:
            supervisor.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
