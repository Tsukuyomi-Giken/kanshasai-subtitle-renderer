"""``/api/subtitles`` 接口：字幕列表、当前选择、字幕文件、字体、渲染器和演出进度。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import IO, Any, Optional

from flask import Blueprint, Response, jsonify, request, url_for
from flask.typing import ResponseReturnValue
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.formparser import FormDataParser

from ..folder_picker import open_folder, pick_files, pick_folder
from ..i18n import N_, localize
from ..settings import SettingsError
from ..steamvr_overlay import OVERLAY_USER_AGENT
from .formats import FORMATS, SubtitleError
from .importer import MAX_IMPORT_BYTES, MAX_IMPORT_FILES, import_subtitles, import_upload, importable_suffixes
from .packs import FONT_TYPES, MANIFEST_NAME, PackEntry, is_safe_name
from .state import SubtitleState

TRACK_CONTENT_TYPE = "text/x-ssa; charset=utf-8"
IMPORT_SUFFIXES = importable_suffixes(FORMATS)
# 页面上传前据此去掉用不到的文件，免得把文件夹里的视频也传上来。
UPLOAD_LIMITS = {
    "suffixes": IMPORT_SUFFIXES,
    "names": [MANIFEST_NAME],
    "max_bytes": MAX_IMPORT_BYTES,
    "max_files": MAX_IMPORT_FILES,
}
FILE_PICKER_TITLE = "选择字幕文件"
FILE_PICKER_FILTER = "字幕、字体和压缩包|" + ";".join(f"*{suffix}" for suffix in IMPORT_SUFFIXES)
FOLDER_PICKER_TITLE = "选择放着字幕的文件夹"
# 上传的正文里，不是文件的部分最多占这么多内存。页面只上传文件。
MAX_UPLOAD_FIELD_BYTES = 500_000
IMPORT_FAILED = N_("具体原因写在控制台命令行窗口里。\n请检查路径和“字幕文件要求”，然后重试。")

logger = logging.getLogger(__name__)


def _describe_pack(entry: PackEntry) -> dict[str, Any]:
    pack, info = entry.pack, entry.info
    if pack is None or info is None:
        return {"id": entry.id, "ok": False, "error": entry.error}
    return {
        "id": pack.id,
        "ok": True,
        "title": pack.title,
        "file": pack.file.name,
        "languages": pack.languages,
        "author": pack.author,
        "license": pack.license,
        "format": pack.format.name,
        "time_base": entry.time_base,
        "track": {
            "url": url_for(".track", pack_id=pack.id),
            "play_res": info.play_res,
            "styles": info.styles,
            "events": info.event_count,
            "first_time": info.first_time,
            "last_time": info.last_time,
        },
        "fonts": [
            {"name": font.name, "size": font.size, "url": url_for(".font", pack_id=pack.id, index=index)}
            for index, font in enumerate(pack.fonts)
        ],
    }


def _receive_upload(folder: Path) -> None:
    """把上传的文件写进 ``folder``，位置是各自的文件名，里面可以带文件夹。正文边读边写，不整个放进内存。"""
    opened: list[IO[bytes]] = []

    def create(
        total_content_length: Optional[int],
        content_type: Optional[str],
        filename: Optional[str],
        content_length: Optional[int] = None,
    ) -> IO[bytes]:
        parts = (filename or "").split("/")
        if not all(is_safe_name(part) for part in parts):
            raise SubtitleError(f"上传的文件名不能使用：{(filename or '')[:80]}")
        path = folder.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        opened.append(open(path, "wb"))
        return opened[-1]

    parser = FormDataParser(
        create, MAX_UPLOAD_FIELD_BYTES, MAX_IMPORT_BYTES, silent=False, max_form_parts=MAX_IMPORT_FILES
    )
    try:
        parser.parse_from_environ(request.environ)
    except RequestEntityTooLarge as exc:
        size = MAX_IMPORT_BYTES // (1024 * 1024)
        raise SubtitleError(f"上传的内容太多，最多 {size} MB、{MAX_IMPORT_FILES} 个文件。", 413) from exc
    except ValueError as exc:
        raise SubtitleError(f"上传的内容不是 multipart/form-data：{exc}") from exc
    finally:
        # 不关闭的话，Windows 上这些文件不能移动，也不能删除。
        for file in opened:
            file.close()


def create_subtitle_blueprint(state: SubtitleState) -> Blueprint:
    blueprint = Blueprint("subtitles", __name__, url_prefix="/api/subtitles")

    @blueprint.errorhandler(SubtitleError)
    def handle_subtitle_error(exc: SubtitleError) -> ResponseReturnValue:
        return jsonify(ok=False, error=localize(exc.args[0], state.language())), exc.status

    @blueprint.get("")
    def packs() -> ResponseReturnValue:
        entries, skipped = state.entries()
        font = state.system_font
        # 渲染器有了默认字体就不用自带的字体，下载失败时什么都画不出来，所以先确认文件读得到。
        if font is not None and not font.readable():
            font = None
        return jsonify(
            ok=True,
            packs=[_describe_pack(entry) for entry in entries],
            skipped=skipped,
            upload=UPLOAD_LIMITS,
            renderer=state.renderer.state(),
            system_font=None if font is None else {"name": font.name, "url": url_for(".system_font")},
            selection=state.selection(),
        )

    @blueprint.post("/selection")
    def select() -> ResponseReturnValue:
        """为所有页面选择字幕和语言。``pack`` 为 null 时不显示字幕。"""
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or "pack" not in payload or not set(payload) <= {"pack", "language"}:
            raise SubtitleError("请求里要有 pack，还可以有 language。")
        try:
            state.select(payload["pack"], payload.get("language"))
        except SettingsError as exc:
            raise SubtitleError(exc.args[0], 500) from exc
        return jsonify(ok=True, selection=state.selection())

    def import_failed(exc: Exception) -> SubtitleError:
        """页面只显示一句通用的提示，具体原因要懂字幕格式才看得明白，写在命令窗口里。"""
        logger.warning("字幕导入失败：%s", exc)
        return SubtitleError(IMPORT_FAILED, exc.status if isinstance(exc, SubtitleError) else 400)

    @blueprint.post("/import")
    def import_files() -> ResponseReturnValue:
        """把 ``paths``（或一个 ``path``）里的字幕复制到字幕文件夹。``browse`` 为 file 或 folder 时，先打开选择窗口。"""
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            raise SubtitleError("请求体必须是 JSON 对象。")
        path, browse = payload.get("path"), payload.get("browse")
        paths = payload.get("paths", [path]) if browse is None else []
        if (
            browse not in (None, "file", "folder")
            or not isinstance(path, (str, type(None)))
            or not isinstance(paths, list)
            or not all(isinstance(item, str) for item in paths)
            or (browse is None and not paths)
        ):
            raise SubtitleError("path 必须是文字，paths 必须是文字的列表，browse 只能是 file 或 folder。")
        # 戴着头显时看不到桌面上的选择窗口。
        if browse is not None and OVERLAY_USER_AGENT in request.headers.get("User-Agent", ""):
            raise SubtitleError("SteamVR 面板里不能打开选择窗口，请直接填写位置。")
        try:
            if browse == "file":
                paths = pick_files(FILE_PICKER_TITLE, FILE_PICKER_FILTER, path)
            elif browse == "folder":
                folder = pick_folder(path, FOLDER_PICKER_TITLE)
                paths = [] if folder is None else [folder]
            if not paths:
                return jsonify(ok=True, cancelled=True)
            return jsonify(ok=True, imported=import_subtitles(paths, state.library))
        except (SubtitleError, RuntimeError) as exc:
            raise import_failed(exc) from exc

    @blueprint.post("/upload")
    def upload() -> ResponseReturnValue:
        """导入随请求上传的文件，规则和按位置导入一样。浏览器拖进页面的文件没有本机的位置，只能这样导入。"""
        try:
            return jsonify(ok=True, imported=import_upload(_receive_upload, state.library))
        except SubtitleError as exc:
            raise import_failed(exc) from exc

    @blueprint.post("/open-folder")
    def open_subtitles_folder() -> ResponseReturnValue:
        """在资源管理器里打开字幕文件夹，用户可以自己把文件放进去。"""
        # 戴着头显时看不到桌面上的窗口。
        if OVERLAY_USER_AGENT in request.headers.get("User-Agent", ""):
            raise SubtitleError("SteamVR 面板里不能打开文件夹。")
        state.library.root.mkdir(exist_ok=True)
        open_folder(state.library.root)
        return jsonify(ok=True)

    @blueprint.get("/renderer/<path:name>")
    def renderer_file(name: str) -> ResponseReturnValue:
        data, content_type = state.renderer.read(name)
        return Response(data, content_type=content_type)

    @blueprint.get("/packs/<pack_id>/track")
    def track(pack_id: str) -> ResponseReturnValue:
        data = state.library.track(state.library.pack(pack_id), request.args.get("language"))
        return Response(data, content_type=TRACK_CONTENT_TYPE)

    @blueprint.get("/packs/<pack_id>/fonts/<int:index>")
    def font(pack_id: str, index: int) -> ResponseReturnValue:
        data, content_type = state.library.font(state.library.pack(pack_id), index)
        return Response(data, content_type=content_type)

    @blueprint.get("/system-font")
    def system_font() -> ResponseReturnValue:
        # 文件由 find_system_font() 决定，请求不能指定。
        font = state.system_font
        if font is None or not font.readable():
            raise SubtitleError("找不到电脑的默认字体。", 404)
        return Response(font.path.read_bytes(), content_type=FONT_TYPES[font.path.suffix.lower()])

    @blueprint.get("/clock")
    def clock() -> ResponseReturnValue:
        # 连同当前选择一起返回，字幕页面每秒只需要一次请求。
        return jsonify(ok=True, clock=state.clock.describe(), selection=state.selection())

    return blueprint
