"""Windows 发布包里 Kanshasai Subtitle Renderer 的启动入口。"""

from __future__ import annotations

import sys


def _self_check() -> int:
    """检查打包进去的资源和依赖，不启动控制台。"""
    import json
    from pathlib import Path

    checks: list[dict[str, object]] = []

    def record(name: str, ok: bool, detail: object = None) -> None:
        entry: dict[str, object] = {"name": name, "ok": bool(ok)}
        if detail is not None:
            entry["detail"] = detail
        checks.append(entry)

    try:
        from kanshasai_subtitle_renderer import __version__, embedded_web, i18n, live_cache, paths, webapp
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, indent=2))
        return 1

    exe_dir = Path(sys.executable).resolve().parent
    record("frozen application", bool(getattr(sys, "frozen", False)))
    record(
        "paths.PROJECT_ROOT is the executable directory",
        paths.PROJECT_ROOT == exe_dir,
        str(paths.PROJECT_ROOT),
    )
    readme_path = exe_dir / "README.txt"
    record(
        "README.txt is beside the executable",
        readme_path.is_file() and readme_path.stat().st_size > 0,
        str(readme_path),
    )
    overlay_dir = exe_dir / "steamvr-overlay"
    overlay_files = (
        "kanshasai-subtitle-renderer-steamvr-overlay.exe",
        "openvr_api.dll",
        "kanshasai-subtitles.vrmanifest",
        "icon.png",
        "LICENSES.txt",
    )
    # 组件可以没有，但不能缺一部分。
    overlay_present = overlay_dir.exists()
    overlay_missing = [name for name in overlay_files if overlay_present and not (overlay_dir / name).is_file()]
    record(
        "optional SteamVR overlay folder is absent or complete",
        not overlay_missing,
        {"present": overlay_present, "missing": overlay_missing},
    )
    record("pycryptodome AES imported", live_cache.AES is not None)
    record("lz4.block imported", live_cache.lz4 is not None)

    try:
        import lz4.block
        from Crypto.Cipher import AES

        key = b"\x00" * 16
        nonce = b"\x00" * 12
        ciphertext, tag = AES.new(key, AES.MODE_GCM, nonce=nonce).encrypt_and_digest(b"kanshasai-subtitle-renderer")
        plaintext = AES.new(key, AES.MODE_GCM, nonce=nonce).decrypt_and_verify(ciphertext, tag)
        record("AES-GCM round trip", plaintext == b"kanshasai-subtitle-renderer")

        sample = b"kanshasai-subtitle-renderer" * 64
        compressed = lz4.block.compress(sample, store_size=False)
        record(
            "lz4.block round trip",
            lz4.block.decompress(compressed, uncompressed_size=len(sample)) == sample,
        )
    except Exception as exc:
        record("crypto and lz4 round trips", False, f"{type(exc).__name__}: {exc}")

    try:
        import importlib

        importlib.import_module("werkzeug.serving")
        record("werkzeug.serving imported", True)
    except Exception as exc:
        record("werkzeug.serving imported", False, f"{type(exc).__name__}: {exc}")

    try:
        app = webapp.create_app()
        with app.test_client() as client:
            index = client.get("/")
            about = client.get("/about")
            subtitles = client.get("/subtitles")
            static_files = {name: client.get(f"/static/{name}") for name in embedded_web.STATIC_FILES}
            favicon = client.get("/favicon.ico")
        record(
            "Flask renders the embedded template",
            index.status_code == 200 and b"app.js" in index.data,
            {"status": index.status_code},
        )
        record(
            "Flask renders the embedded about page",
            about.status_code == 200 and b"about.js" in about.data,
            {"status": about.status_code},
        )
        record(
            "Flask renders the embedded subtitle page",
            subtitles.status_code == 200 and b"subtitles.js" in subtitles.data,
            {"status": subtitles.status_code},
        )
        record(
            "Flask serves embedded static files",
            all(
                response.status_code == 200 and response.data == webapp.static_bytes(name)
                for name, response in static_files.items()
            ),
            {name: response.status_code for name, response in static_files.items()},
        )
        record(
            "Flask serves the embedded favicon",
            favicon.status_code == 200
            and favicon.data == embedded_web.FAVICON_ICO
            and favicon.headers.get("Content-Type", "").startswith("image/x-icon"),
            {"favicon.ico": favicon.status_code},
        )
        catalog_sizes = {language: len(i18n.messages_for(language)) for language in i18n.CATALOG_LANGUAGES}
        record(
            "embedded gettext catalogs load",
            all(catalog_sizes.values()),
            catalog_sizes,
        )
        loose_web_data = [
            path.relative_to(paths.PACKAGE_DIR).as_posix()
            for path in (
                paths.PACKAGE_DIR / "templates",
                paths.PACKAGE_DIR / "static",
                paths.PACKAGE_DIR / "locale",
            )
            if path.exists()
        ]
        record(
            "templates, static files and catalogs are embedded",
            not loose_web_data,
            {"loose": loose_web_data} if loose_web_data else None,
        )
    except Exception as exc:
        record("Flask template and static files", False, f"{type(exc).__name__}: {exc}")

    passed = all(bool(item["ok"]) for item in checks)
    summary = {
        "ok": passed,
        "version": __version__,
        "executable": str(Path(sys.executable).resolve()),
        "project_root": str(paths.PROJECT_ROOT),
        "checks": checks,
    }
    print(json.dumps(summary, indent=2))
    if not passed:
        print("Self-check failed.", file=sys.stderr)
        return 1
    print("Self-check passed.")
    return 0


def main() -> int:
    if "--self-check" in sys.argv[1:]:
        return _self_check()

    from kanshasai_subtitle_renderer.webapp import main as run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())
