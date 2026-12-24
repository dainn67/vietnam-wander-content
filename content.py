#!/usr/bin/env python3
"""Vietnam Wander content tool. See README.md."""
import argparse
import sys
from pathlib import Path

from wander_content import config


def _services(args):
    from wander_content.gemini import Gemini
    from wander_content.geocode import Pinner
    keys = config.load_keys()
    if not keys.gemini:
        sys.exit("Thiếu GEMINI_API_KEY: đặt biến môi trường hoặc ghi vào env.json ở đây (không commit).")
    return Gemini(keys.gemini), Pinner.default(keys.maptiler)


def cmd_build(args) -> int:
    from wander_content.catalog_io import load
    from wander_content.research import build, research
    catalog = load(config.DATA_DIR)
    targets = [d["id"] for d in catalog.destinations] if args.all else args.targets
    if not targets:
        sys.exit("Cho biết điểm đến (vd: dalat hoặc \"Mộc Châu\") hoặc dùng --all.")
    gemini, pinner = _services(args)
    return build(targets, catalog=catalog, out_dir=config.OUT_DIR, force=args.force,
                 run=lambda t: research(t, catalog, gemini, pinner, search=not args.no_search))


def cmd_stage(args) -> int:
    import json
    from wander_content.catalog_io import load
    from wander_content.geocode import Pinner
    from wander_content.manual import stage_research, stage_trend_month
    data, out_dir = args.data or config.DATA_DIR, args.out or config.OUT_DIR
    catalog = load(data)
    pinner = Pinner.default(config.load_keys().maptiler)
    out_dir.mkdir(parents=True, exist_ok=True)
    for path in args.files:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if "month" in data:
            out = out_dir / "trends.json"
            current = json.loads(out.read_text(encoding="utf-8")) if out.exists() else catalog.trends
            out.write_text(json.dumps(stage_trend_month(data, current), ensure_ascii=False, indent=1),
                           encoding="utf-8")
            print(f"{path}: xu hướng tháng {data['month']} → out/trends.json")
            continue
        s = stage_research(data, catalog, pinner)
        lines = s.report if s else [f"## {path}", "- Không ghi được"]
        if s:
            (out_dir / f"{s.destination['id']}.json").write_text(s.to_json(), encoding="utf-8")
            print(f"{path}: {s.destination['id']}, {len(s.places)} nơi")
        with (out_dir / "report.md").open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n\n")
    print(f"Đọc {out_dir / 'report.md'}, sửa ghim hoặc bỏ nơi sai, rồi chạy: python3 content.py check")
    return 0


def cmd_photos(args) -> int:
    from wander_content import commons
    from wander_content.catalog_io import load, save
    from wander_content.photos import fill
    data = args.data or config.DATA_DIR
    c = load(data)
    from wander_content.photos import COVER_WIDTH, clear_photo, set_photo
    if args.clear:
        clear_photo(c, data, args.clear)
        save(c, data)
        print(f"{args.clear}: dùng lại ảnh có sẵn trong app")
        return 0
    if args.set:
        record_id, title = args.set
        cand = commons.file_info(title, COVER_WIDTH if c.destination(record_id) else 800)
        if cand is None:
            sys.exit(f"Không tìm thấy {title} (phải là ảnh JPEG trên Commons)")
        try:
            line = set_photo(c, data, record_id, cand, download=commons.download)
        except (KeyError, ValueError) as e:
            sys.exit(f"Không dùng được: {e}")
        save(c, data)
        print(line)
        return 0
    report = fill(c, data, find=lambda q, w: commons.search(q, w), download=commons.download,
                  limit=args.limit)
    save(c, data)
    print("\n".join(report) or "Mọi nơi đều đã có ảnh.")
    config.OUT_DIR.mkdir(parents=True, exist_ok=True)
    with (config.OUT_DIR / "report.md").open("a", encoding="utf-8") as f:
        f.write("## Ảnh\n" + "\n".join(report) + "\n\n")
    return 0


def cmd_publish(args) -> int:
    from datetime import date
    from wander_content.catalog_io import load
    from wander_content.checker import check
    from wander_content.publish import publish
    data, public = args.data or config.DATA_DIR, args.public or config.PUBLIC_DIR
    c = load(data)
    r = check(c, c, set(), published_ids=config.published_ids(data), data_dir=data)
    _print_result(r)
    if not r.ok:
        print("Không xuất bản: sửa lỗi trước.")
        return 1
    version = publish(data, public, date.today())
    print(f"Đã ghi {public / 'v1'}: phiên bản {version}. Chờ người phát triển đồng ý rồi mới commit và push.")
    return 0


def cmd_diff(args) -> int:
    from wander_content.publish import diff
    print("\n".join(diff(args.data or config.DATA_DIR, args.public or config.PUBLIC_DIR)))
    return 0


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
    _, catalog, _ = merged(config.DATA_DIR, config.OUT_DIR, _today())
    gemini, _ = _services(args)
    trends = build_trends(catalog, gemini, search=not args.no_search)
    config.OUT_DIR.mkdir(parents=True, exist_ok=True)
    (config.OUT_DIR / "trends.json").write_text(json.dumps(trends, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Đã ghi out/trends.json (12 tháng, {gemini.searches} lượt tìm Google)")
    return 0


def cmd_check(args, write: bool) -> int:
    from wander_content.importer import import_all
    data, out_dir = args.data or config.DATA_DIR, args.out or config.OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    r = import_all(data, out_dir, _today(), write=write)
    _print_result(r)
    if not r.ok:
        print("Không ghi gì vào data/." if write else "Sửa lỗi trước khi import.")
        return 1
    if not write:
        print("Ổn, có thể import: python3 content.py import")
        return 0
    # Staged files are done: moved aside so a later import doesn't apply them again.
    done = out_dir / "imported" / _today()
    done.mkdir(parents=True, exist_ok=True)
    for f in list(out_dir.glob("*.json")) + list(out_dir.glob("report.md")):
        f.replace(done / f.name)
    print(f"Đã ghi vào {data}. Tiếp theo: python3 content.py photos")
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
    st = sub.add_parser("stage", help="stage research written by hand (no Gemini) into out/")
    st.add_argument("files", nargs="+", help="research JSON files (see research/README.md)")
    hidden = argparse.SUPPRESS  # path overrides, used by the tests
    ph = sub.add_parser("photos", help="find free Commons photos (with credits) for places without one")
    ph.add_argument("--limit", type=int, default=60, help="most searches this run")
    ph.add_argument("--set", nargs=2, metavar=("ID", "FILE"), help='use this Commons file for one id, e.g. --set sapa "File:Sa Pa.jpg"')
    ph.add_argument("--clear", metavar="ID", help="drop the photo of one id (back to the built-in one)")
    ph.add_argument("--data", type=Path, help=argparse.SUPPRESS)
    for name, text in (("publish", "check data/, then write the versioned bundle into public/v1"),
                       ("diff", "what data/ changes compared with the published version")):
        x = sub.add_parser(name, help=text)
        x.add_argument("--data", type=Path, help=argparse.SUPPRESS)
        x.add_argument("--public", type=Path, help=argparse.SUPPRESS)
    ck = sub.add_parser("check", help="check staged data (out/) merged with data/")
    im = sub.add_parser("import", help="check, then write into data/")
    for x in (st, ck, im):
        x.add_argument("--data", type=Path, help=hidden)
        x.add_argument("--out", type=Path, help=hidden)
    args = p.parse_args(argv)
    if args.cmd == "build":
        return cmd_build(args)
    if args.cmd == "stage":
        return cmd_stage(args)
    if args.cmd == "trends":
        return cmd_trends(args)
    if args.cmd == "photos":
        return cmd_photos(args)
    if args.cmd == "publish":
        return cmd_publish(args)
    if args.cmd == "diff":
        return cmd_diff(args)
    return cmd_check(args, write=args.cmd == "import")


if __name__ == "__main__":
    sys.exit(main())
