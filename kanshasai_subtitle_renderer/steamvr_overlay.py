"""启动并看护可选的 SteamVR 组件，也就是 Windows 小程序 kanshasai-subtitle-renderer-steamvr-overlay.exe。

组件是单独的进程，控制台只启动它、读它的状态文件。组件缺失或出错时，控制台照常使用。
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

from .elevation import is_admin
from .paths import PROJECT_ROOT
from .processes import OVERLAY_EXE_NAME, overlay_running, steamvr_process_id, steamvr_running

NO_OVERLAY_ENV = "KANSHASAI_SUBTITLE_RENDERER_NO_OVERLAY"
FROM_STEAMVR_OPTION = "--from-steamvr"
OVERLAY_USER_AGENT = "Kanshasai-Subtitle-Renderer-Overlay"
CONSOLE_EXE_NAME = "kanshasai-subtitle-renderer.exe"

# 状态文件里 state 的取值。与 steamvr-overlay/src/core/status_report.h 一致，要一起修改。
STATE_READY = "ready"
STATE_STOPPED = "stopped"
STATE_AUTOLAUNCH_ON = "autolaunch_on"
STATE_AUTOLAUNCH_OFF = "autolaunch_off"
STATE_ALREADY_RUNNING = "already_running"
STATE_OVERLAY_FAILED = "overlay_failed"
STATE_INVALID_ARGUMENTS = "invalid_arguments"
EXIT_INVALID_ARGUMENTS = 2
RETRY_STATES = frozenset({"openvr_unavailable", "webview2_unavailable", STATE_OVERLAY_FAILED})
KNOWN_STATES = RETRY_STATES | {
    STATE_READY,
    STATE_STOPPED,
    STATE_AUTOLAUNCH_ON,
    STATE_AUTOLAUNCH_OFF,
    STATE_ALREADY_RUNNING,
    STATE_INVALID_ARGUMENTS,
    "autolaunch_failed",
}

# 组件和浏览器一启动就会打开页面，所以先等服务器开始监听。
SERVER_START_DELAY = 0.8
CHECK_INTERVAL = 5.0
# 每次 SteamVR 运行期间最多重试这几次，避免一直启动坏掉的组件。
RETRY_DELAYS = (5.0, 20.0, 60.0)
# 运行超过这么久就算正常，以后再出错时重新计算重试次数。
HEALTHY_RUN = 600.0
ALREADY_RUNNING_DELAY = 30.0
AUTOLAUNCH_TIMEOUT = 10.0
AUTOLAUNCH_RETRY_DELAY = 60.0
RUN_FOLDER_PREFIX = "kanshasai-subtitle-renderer-overlay-"
STATUS_FILE_NAME = "status.json"

logger = logging.getLogger(__name__)


def _is_windows() -> bool:
    return os.name == "nt"


@dataclass(frozen=True)
class HelperFiles:
    """控制台要用到的组件文件。"""

    exe: Path
    icon: Path
    manifest: Path


@dataclass(frozen=True)
class HelperStatus:
    """一个组件进程最后一次报告的状态。"""

    state: str
    detail: str = ""


def helper_folder() -> Path:
    """返回组件所在的文件夹。发布包和源码里的位置不同。"""
    folder = PROJECT_ROOT / "steamvr-overlay"
    return folder if getattr(sys, "frozen", False) else folder / "dist"


def find_helper() -> Optional[HelperFiles]:
    """返回组件的文件。没有组件或缺少文件时返回 None。

    组件要显示网页，不能用管理员权限运行，所以控制台以管理员身份运行时也当作没有组件。
    """
    if not _is_windows() or is_admin():
        return None
    folder = helper_folder()
    helper = HelperFiles(folder / OVERLAY_EXE_NAME, folder / "icon.png", folder / "kanshasai-subtitles.vrmanifest")
    required = (helper.exe, helper.icon, helper.manifest, folder / "openvr_api.dll")
    return helper if all(path.is_file() for path in required) else None


def enabled_helper() -> Optional[HelperFiles]:
    """返回组件的文件。没有组件，或用环境变量关闭了组件时返回 None。"""
    return None if os.environ.get(NO_OVERLAY_ENV) == "1" else find_helper()


def subtitles_page(url: str) -> str:
    """返回字幕页面的地址。``url`` 是控制台地址。"""
    return urljoin(url, "/subtitles")


def run_command(helper: HelperFiles, url: str, *, subtitles: bool = False) -> list[str]:
    """生成启动命令：在 SteamVR 面板里显示控制台，需要时再把字幕显示在视野里。"""
    command = [
        str(helper.exe),
        "--url",
        url,
        "--icon",
        str(helper.icon),
        "--parent-pid",
        str(os.getpid()),
    ]
    return [*command, "--subtitles-url", subtitles_page(url)] if subtitles else command


def headset_command(helper: HelperFiles, url: str) -> list[str]:
    """生成只在头显视野里显示字幕的启动命令。没有控制台地址，组件就不在 SteamVR 底部栏显示图标和面板。"""
    return [
        str(helper.exe),
        "--subtitles-url",
        subtitles_page(url),
        "--parent-pid",
        str(os.getpid()),
    ]


def autolaunch_command(helper: HelperFiles, action: str) -> list[str]:
    """生成读取或修改“随 SteamVR 自动启动‘感谢祭字幕渲染器！’”的命令。``action`` 是 ``on``、``off`` 或 ``query``。"""
    return [str(helper.exe), "--autolaunch", action, "--manifest", str(helper.manifest)]


def read_status(path: Path) -> Optional[HelperStatus]:
    """读取状态文件。文件还没写好或内容不认识时，都当作组件还没有回答。"""
    try:
        report = json.loads(path.read_bytes())
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(report, dict):
        return None
    state = report.get("state")
    if not isinstance(state, str) or state not in KNOWN_STATES:
        return None
    detail = report.get("detail")
    return HelperStatus(state, detail if isinstance(detail, str) else "")


def _remove_leftover_folders() -> None:
    """删除以前留下的临时文件夹。直接关掉命令窗口时，控制台来不及清理。"""
    # 有组件在运行时，其中一个文件夹可能正在使用。
    if overlay_running():
        return
    for folder in Path(tempfile.gettempdir()).glob(f"{RUN_FOLDER_PREFIX}*"):
        shutil.rmtree(folder, ignore_errors=True)


class HelperRun:
    """一个组件进程，以及存放它的状态文件的临时文件夹。"""

    def __init__(self, folder: Path, process: subprocess.Popen[bytes]) -> None:
        self._folder = folder
        self._process = process

    def alive(self) -> bool:
        return self._process.poll() is None

    def status(self) -> Optional[HelperStatus]:
        status = read_status(self._folder / STATUS_FILE_NAME)
        if status is None and self._process.poll() == EXIT_INVALID_ARGUMENTS:
            # 参数有误时，组件不知道状态文件在哪里，只能看退出代码。
            return HelperStatus(STATE_INVALID_ARGUMENTS)
        return status

    def end(self) -> None:
        """结束组件进程。"""
        self._process.kill()

    def close(self) -> None:
        """删除临时文件夹，不结束进程。"""
        shutil.rmtree(self._folder, ignore_errors=True)


def start_helper(command: Sequence[str]) -> HelperRun:
    """启动组件，启动不了时抛出 OSError。"""
    folder = Path(tempfile.mkdtemp(prefix=RUN_FOLDER_PREFIX))
    full_command = [*command, "--status-file", str(folder / STATUS_FILE_NAME)]
    try:
        process = subprocess.Popen(
            full_command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return HelperRun(folder, process)
    except OSError:
        shutil.rmtree(folder, ignore_errors=True)
        raise


class OverlaySupervisor:
    """SteamVR 或桌面上的 VRChat 运行期间，让一个组件保持运行。后台线程定时调用 ``check()``。

    ``session`` 返回 SteamVR 或 VRChat 的进程编号，没有运行时返回 None。用编号而不用“是否在运行”，
    这样两次检查之间的快速重启也能发现。``wanted`` 为真时才启动组件。组件以 ``retry_states`` 里的
    状态结束时，在同一次运行期间再次启动。
    """

    def __init__(
        self,
        start: Callable[[], HelperRun],
        *,
        session: Callable[[], Optional[int]] = steamvr_process_id,
        other_overlay: Callable[[], bool] = overlay_running,
        wanted: Callable[[], bool] = lambda: True,
        retry_states: Collection[str] = RETRY_STATES,
        name: str = "steamvr-overlay",
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._start_helper = start
        self._find_session = session
        self._other_overlay = other_overlay
        self._wanted = wanted
        self._retry_states = retry_states
        self._name = name
        self._clock = clock
        self._stopping = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._session: Optional[int] = None
        self._run: Optional[HelperRun] = None
        self._run_session: Optional[int] = None
        self._run_started = 0.0
        # 下一次启动组件的时间。None 表示 SteamVR 或 VRChat 重新启动前不再启动组件。
        self._next_start: Optional[float] = None
        self._failures = 0
        self._place_taken = False

    def start(self) -> None:
        self._thread = threading.Thread(target=self._watch, name=self._name, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """停止检查并清理。组件发现控制台结束后会自己退出，所以这里不结束它。"""
        self._stopping.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        if self._run is not None:
            self._run.close()

    def _watch(self) -> None:
        delay = SERVER_START_DELAY
        while not self._stopping.wait(delay):
            try:
                self.check()
            except Exception:
                logger.debug("%s: check failed", self._name, exc_info=True)
            delay = CHECK_INTERVAL

    def check(self) -> None:
        """做这一刻该做的事。"""
        session = self._find_session()
        if session != self._session:
            self._session = session
            self._failures = 0
            self._next_start = None if session is None else self._clock()
        if self._run is not None and self._still_running(self._run):
            return
        if self._next_start is None or self._clock() < self._next_start or not self._wanted():
            return
        # 组件只能运行一个。别的控制台启动的组件还在时，再启动也会马上退出。
        if self._place_taken and self._other_overlay():
            self._next_start = self._clock() + ALREADY_RUNNING_DELAY
            return
        self._place_taken = False
        self._run_session = self._session
        self._run_started = self._clock()
        try:
            self._run = self._start_helper()
        except OSError as exc:
            self._handle_end(HelperStatus(STATE_OVERLAY_FAILED, detail=str(exc)))

    def _still_running(self, run: HelperRun) -> bool:
        """读取组件的报告。组件已经结束时返回 False。"""
        alive = run.alive()
        status = run.status()
        if alive and (status is None or status.state == STATE_READY):
            return True
        self._run = None
        run.close()
        if status is None or status.state == STATE_READY:
            status = HelperStatus(STATE_OVERLAY_FAILED, detail="The helper ended without a report.")
        self._handle_end(status)
        return False

    def _handle_end(self, status: HelperStatus) -> None:
        logger.info("%s: helper ended: %s %s", self._name, status.state, status.detail)
        self._place_taken = status.state == STATE_ALREADY_RUNNING
        if self._clock() - self._run_started >= HEALTHY_RUN:
            self._failures = 0
        # 结束的是上一次 SteamVR 或 VRChat 运行期间的组件，下一次启动已经由 check() 安排好。
        if self._run_session != self._session:
            return
        if self._place_taken:
            self._next_start = self._clock() + ALREADY_RUNNING_DELAY
        elif status.state in self._retry_states and self._failures < len(RETRY_DELAYS):
            self._next_start = self._clock() + RETRY_DELAYS[self._failures]
            self._failures += 1
        else:
            self._next_start = None


def create_supervisor(url: str, *, subtitles: Callable[[], bool] = lambda: False) -> Optional[OverlaySupervisor]:
    """返回看护 SteamVR 组件的对象。没有组件或关闭了组件时返回 None。

    每次启动组件时调用 ``subtitles``，决定是否同时打开字幕页面。
    """
    helper = enabled_helper()
    if helper is None:
        return None
    _remove_leftover_folders()
    return OverlaySupervisor(lambda: start_helper(run_command(helper, url, subtitles=subtitles())))


def create_headset_subtitles(url: str, *, wanted: Callable[[], bool]) -> Optional[OverlaySupervisor]:
    """返回看护头显字幕的对象：组件只在视野里显示字幕，没有 SteamVR 面板。没有组件或关闭了组件时返回 None。

    ``wanted`` 表示有没有字幕可以显示，只在启动时检查，和桌面字幕一样：没有字幕时组件没有东西可显示，
    所以不启动；之后关掉字幕，组件继续运行，显示空页面。
    """
    helper = enabled_helper()
    if helper is None:
        return None
    _remove_leftover_folders()
    return OverlaySupervisor(lambda: start_helper(headset_command(helper, url)), wanted=wanted)


class AutolaunchSetting:
    """是否随 SteamVR 自动启动。设置由 SteamVR 保存，这里不另存一份。"""

    def __init__(
        self,
        helper: Optional[HelperFiles],
        *,
        steamvr: Callable[[], bool] = steamvr_running,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        # 登记文件指向组件文件夹旁边的 kanshasai-subtitle-renderer.exe。从源码运行时没有这个文件，也就不能设置。
        startable = helper is not None and (helper.exe.parent.parent / CONSOLE_EXE_NAME).is_file()
        self._helper = helper if startable else None
        self._steamvr_running = steamvr
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._next_read = 0.0

    @property
    def available(self) -> bool:
        return self._helper is not None

    def read(self) -> Optional[bool]:
        """返回这项设置。SteamVR 没有运行或没有回答时返回 None。

        SteamVR 没有运行时不去读，因为读取本身可能会启动 SteamVR。
        """
        with self._lock:
            if self._clock() < self._next_read or not self._steamvr_running():
                return None
            # 在 SteamVR 自己的设置里也能改，所以每次都重新读。
            enabled = self._ask("query")
            if enabled is None:
                # 没有回答时可能要等满 AUTOLAUNCH_TIMEOUT，所以过一会儿才再问。
                self._next_read = self._clock() + AUTOLAUNCH_RETRY_DELAY
            return enabled

    def write(self, enabled: bool) -> bool:
        """修改这项设置，返回 SteamVR 是否存下了。"""
        with self._lock:
            answer = self._ask("on" if enabled else "off")
            if answer is not None:
                self._next_read = 0.0
            return answer is enabled

    def _ask(self, action: str) -> Optional[bool]:
        if self._helper is None:
            return None
        try:
            run = start_helper(autolaunch_command(self._helper, action))
        except OSError:
            return None
        try:
            deadline = self._clock() + AUTOLAUNCH_TIMEOUT
            while run.status() is None and run.alive():
                if self._clock() >= deadline:
                    run.end()
                    break
                self._sleep(0.1)
            status = run.status()
        finally:
            run.close()
        states = {STATE_AUTOLAUNCH_ON: True, STATE_AUTOLAUNCH_OFF: False}
        return states.get(status.state) if status is not None else None
