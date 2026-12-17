#!/usr/bin/env python3
"""Vietnam Wander content tool. See README.md."""
import argparse
import sys

from wander_content import config


def _services(args):
    from wander_content.gemini import Gemini
    from wander_content.geocode import Pinner
    keys = config.load_keys()
    if not keys.gemini:
        sys.exit("Thiếu GEMINI_API_KEY (env.json của app) hoặc GEMINI_TOOL_KEY (env.json ở đây).")
    return Gemini(keys.gemini), Pinner.default(keys.maptiler)


def cmd_build(args) -> int:
    from wander_content.catalog_io import load
    from wander_content.research import build, research
    catalog = load(config.MOCK_DIR)
    targets = [d["id"] for d in catalog.destinations] if args.all else args.targets
    if not targets:
        sys.exit("Cho biết điểm đến (vd: dalat hoặc \"Mộc Châu\") hoặc dùng --all.")
    gemini, pinner = _services(args)
    return build(targets, catalog=catalog, out_dir=config.OUT_DIR, force=args.force,
                 run=lambda t: research(t, catalog, gemini, pinner, search=not args.no_search))


def _print_result(r) -> None:
    for w in r.warnings:
        print(f"cảnh báo: {w}")
    for e in r.errors:
        print(f"LỖI: {e}")
    print(f"{len(r.errors)} lỗi, {len(r.warnings)} cảnh báo")


def _today() -> str:
    from datetime import date
    return date.today().isoformat()


def cmd_trends(args) -> int:
    import json
    from wander_content.importer import merged
    from wander_content.trends import build_trends
    _, catalog, _ = merged(config.MOCK_DIR, config.OUT_DIR, _today())
    gemini, _ = _services(args)
    trends = build_trends(catalog, gemini, search=not args.no_search)
    config.OUT_DIR.mkdir(parents=True, exist_ok=True)
    (config.OUT_DIR / "trends.json").write_text(json.dumps(trends, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Đã ghi out/trends.json (12 tháng, {gemini.searches} lượt tìm Google)")
    return 0


def cmd_check(args, write: bool) -> int:
    from wander_content.importer import import_all
    r = import_all(config.MOCK_DIR, config.OUT_DIR, _today(), write=write)
    _print_result(r)
    if not r.ok:
        print("Không ghi gì vào app." if write else "Sửa lỗi trước khi import.")
        return 1
    print(f"Đã ghi vào {config.MOCK_DIR}" if write else "Ổn, có thể import.")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="content.py", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="research destinations into out/")
    b.add_argument("targets", nargs="*", help="destination ids or new names")
    b.add_argument("--all", action="store_true", help="every destination in the app")
    b.add_argument("--force", action="store_true", help="redo already staged ones")
    b.add_argument("--no-search", action="store_true",
                   help="don't use Google Search (free-tier keys); places still need a map match")
    t = sub.add_parser("trends", help="12 months of trends into out/trends.json")
    t.add_argument("--no-search", action="store_true")
    sub.add_parser("check", help="check staged data merged with the app's data")
    sub.add_parser("import", help="check, then write into the app's assets/mock")
    args = p.parse_args(argv)
    if args.cmd == "build":
        return cmd_build(args)
    if args.cmd == "trends":
        return cmd_trends(args)
    return cmd_check(args, write=args.cmd == "import")


if __name__ == "__main__":
    sys.exit(main())
