"""``/api/subtitles`` 接口：字幕列表、当前选择、字幕文件、字体、渲染器和演出进度。"""

from __future__ import annotations

import logging
from typing import Any

from flask import Blueprint, Response, jsonify, request, url_for
from flask.typing import ResponseReturnValue

from ..folder_picker import pick_file, pick_folder
from ..i18n import N_, localize
from ..settings import SettingsError
from ..steamvr_overlay import OVERLAY_USER_AGENT
from .formats import FORMATS, SubtitleError
from .importer import import_subtitles
from .packs import FONT_TYPES, PackEntry
from .state import SubtitleState

TRACK_CONTENT_TYPE = "text/x-ssa; charset=utf-8"
FILE_PICKER_TITLE = "选择字幕文件"
FILE_PICKER_FILTER = "字幕文件|" + ";".join(f"*{suffix}" for item in FORMATS for suffix in item.suffixes)
FOLDER_PICKER_TITLE = "选择放着字幕的文件夹"

logger = logging.getLogger(__name__)


def _describe_pack(entry: PackEntry) -> dict[str, Any]:
    pack, info = entry.pack, entry.info
    if pack is None or info is None:
        return {"id": entry.id, "ok": False, "error": entry.error}
    return {
        "id": pack.id,
        "ok": True,
        "title": pack.title,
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

    @blueprint.post("/import")
    def import_files() -> ResponseReturnValue:
        """把 ``path`` 里的字幕复制到字幕文件夹。``browse`` 为 file 或 folder 时，先打开选择窗口。"""
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            raise SubtitleError("请求体必须是 JSON 对象。")
        path, browse = payload.get("path"), payload.get("browse")
        if browse not in (None, "file", "folder") or not isinstance(path, str if browse is None else (str, type(None))):
            raise SubtitleError("path 必须是文字，browse 只能是 file 或 folder。")
        # 戴着头显时看不到桌面上的选择窗口。
        if browse is not None and OVERLAY_USER_AGENT in request.headers.get("User-Agent", ""):
            raise SubtitleError("SteamVR 面板里不能打开选择窗口，请直接填写位置。")
        try:
            if browse == "file":
                path = pick_file(FILE_PICKER_TITLE, FILE_PICKER_FILTER, path)
            elif browse == "folder":
                path = pick_folder(path, FOLDER_PICKER_TITLE)
            if path is None:
                return jsonify(ok=True, cancelled=True)
            return jsonify(ok=True, imported=import_subtitles(path, state.library))
        except (SubtitleError, RuntimeError) as exc:
            logger.warning("字幕导入失败：%s", exc)
            raise SubtitleError(N_("具体原因写在控制台命令行窗口里。\n请检查路径和“字幕文件要求”，然后重试。")) from exc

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
