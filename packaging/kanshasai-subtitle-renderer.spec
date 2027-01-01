# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir build for the Kanshasai Subtitle Renderer Windows x64 package."""

import shutil
import sys
from pathlib import Path

PACKAGING_ROOT = Path(SPECPATH).resolve()
sys.path.insert(0, str(PACKAGING_ROOT))
from build_overlay import OVERLAY_FILES, missing_overlay_files  # noqa: E402
from package_release import read_package_version  # noqa: E402
from plugin_files import stage_plugin_files  # noqa: E402

PACKAGE_ROOT = PACKAGING_ROOT.parent
SOURCE_ROOT = PACKAGE_ROOT / "kanshasai_subtitle_renderer"
ENTRY_SCRIPT = PACKAGING_ROOT / "entrypoint.py"
APP_NAME = "kanshasai-subtitle-renderer"
ICON_PATH = SOURCE_ROOT / "static" / "favicon.ico"
RELEASE_README = PACKAGING_ROOT / "README.txt"
LICENSE_FILE = PACKAGE_ROOT / "LICENSE"
OVERLAY_DIST = PACKAGE_ROOT / "steamvr-overlay" / "dist"
RENDERER_DIR = PACKAGE_ROOT / "subtitle-renderer"


def _fail(message):
    raise SystemExit(f"kanshasai-subtitle-renderer packaging: {message}")


if not ICON_PATH.is_file():
    _fail(f"missing application icon: {ICON_PATH}")
if not RELEASE_README.is_file():
    _fail(f"missing release README: {RELEASE_README}")
if not LICENSE_FILE.is_file():
    _fail(f"missing license: {LICENSE_FILE}")
# SteamVR 组件可以没有，但不能缺一部分：不完整的组件会在用户的电脑上启动失败。
INCLUDE_OVERLAY = OVERLAY_DIST.exists()
if INCLUDE_OVERLAY:
    missing_overlay = missing_overlay_files(OVERLAY_DIST)
    if missing_overlay:
        _fail(
            f"the SteamVR overlay build in {OVERLAY_DIST} is incomplete; missing: {', '.join(missing_overlay)}. "
            "Run: python packaging/build_overlay.py, or delete the folder to build without the overlay."
        )
if not RENDERER_DIR.is_dir():
    _fail(f"missing subtitle renderer: {RENDERER_DIR}. Run: python packaging/build_renderer.py")


a = Analysis(
    [str(ENTRY_SCRIPT)],
    pathex=[str(PACKAGE_ROOT)],
    binaries=[],
    # Console templates and static files are embedded in kanshasai_subtitle_renderer/embedded_web.py
    # and compiled into the PYZ inside the exe; do not collect them as data files.
    datas=[],
    hiddenimports=[
        "Crypto.Cipher.AES",
        "Crypto.Cipher._mode_gcm",
        "Crypto.Cipher._mode_ctr",
        "Crypto.Util._raw_api",
        "lz4.block",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "Crypto.PublicKey",
        "Crypto.Hash",
        "Crypto.Math",
        "Crypto.Protocol",
        "Crypto.Signature",
    ],
    noarchive=False,
    optimize=2,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    icon=str(ICON_PATH),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    contents_directory="_internal",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

RUN_DIR = Path(DISTPATH) / APP_NAME


def _stage_runtime_files():
    """Put runtime files next to the exe, outside PyInstaller's _internal directory."""
    if not (RUN_DIR / f"{APP_NAME}.exe").is_file():
        _fail(f"PyInstaller did not create {RUN_DIR / (APP_NAME + '.exe')}")

    internal = RUN_DIR / "_internal"

    # PyCryptodome's PyInstaller hook copies every cipher and hash binary. The
    # runtime only uses AES-GCM (which loads GCM's GHASH and CTR helpers) and
    # hashlib for SHA-256. The console is HTTP-only, so OpenSSL's TLS provider
    # is not shipped either; libcrypto remains for hashlib.
    for relative in ("Crypto/PublicKey", "Crypto/Math", "Crypto/Protocol"):
        shutil.rmtree(internal / relative, ignore_errors=True)
    retained = {
        "Crypto/Cipher": {"_raw_aes.pyd", "_raw_aesni.pyd", "_raw_ctr.pyd", "_raw_ecb.pyd"},
        "Crypto/Hash": {"_ghash_portable.pyd", "_ghash_clmul.pyd"},
    }
    for relative, keep in retained.items():
        directory = internal / relative
        if not directory.is_dir():
            continue
        for path in directory.iterdir():
            if path.is_file() and path.name not in keep:
                path.unlink()
    for relative in ("_ssl.pyd", "libssl-3-x64.dll"):
        path = internal / relative
        if path.is_file():
            path.unlink()

    internal_package = internal / "kanshasai_subtitle_renderer"
    loose_web_data = [
        str(path)
        for path in (
            internal_package / "templates",
            internal_package / "static",
            internal_package / "locale",
        )
        if path.exists()
    ]
    if loose_web_data:
        _fail(
            "Flask templates, static files and message catalogs must be embedded in the exe; found loose files: "
            + ", ".join(loose_web_data)
        )

    shutil.copy2(RELEASE_README, RUN_DIR / RELEASE_README.name)
    shutil.copy2(LICENSE_FILE, RUN_DIR / "LICENSE.txt")

    overlay_dest = RUN_DIR / "steamvr-overlay"
    shutil.rmtree(overlay_dest, ignore_errors=True)
    if INCLUDE_OVERLAY:
        overlay_dest.mkdir()
        for name in OVERLAY_FILES:
            shutil.copy2(OVERLAY_DIST / name, overlay_dest / name)

    # 其他程序靠 plugin.json 和 panel/ 加载本工具。页面组件在 exe 里也有一份，这里的给那个程序直接读取。
    stage_plugin_files(RUN_DIR, read_package_version(PACKAGE_ROOT))

    # 字幕文件夹是空的，等用户放入自己的字幕。
    shutil.copytree(RENDERER_DIR, RUN_DIR / RENDERER_DIR.name)
    (RUN_DIR / "subtitles").mkdir()


_stage_runtime_files()
