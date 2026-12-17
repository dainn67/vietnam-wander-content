#!/usr/bin/env python3
"""Vietnam Wander content tool. See README.md."""
import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="content.py", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="research destinations into out/")
    b.add_argument("targets", nargs="*", help="destination ids or new names")
    b.add_argument("--all", action="store_true", help="every destination in the app")
    b.add_argument("--force", action="store_true", help="redo already staged ones")
    sub.add_parser("trends", help="12 months of trends into out/trends.json")
    sub.add_parser("check", help="check staged data merged with the app's data")
    sub.add_parser("import", help="check, then write into the app's assets/mock")
    args = p.parse_args(argv)
    print(f"{args.cmd}: not implemented yet", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
