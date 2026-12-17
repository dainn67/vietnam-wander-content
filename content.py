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
    print(f"{args.cmd}: not implemented yet", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
