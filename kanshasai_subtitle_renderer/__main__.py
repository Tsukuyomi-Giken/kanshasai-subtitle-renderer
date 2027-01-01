try:
    from .webapp import main
except ModuleNotFoundError as exc:
    if exc.name == "flask":
        raise SystemExit("缺少 Flask。请先在仓库根目录运行：uv sync") from exc
    raise


if __name__ == "__main__":
    raise SystemExit(main())
