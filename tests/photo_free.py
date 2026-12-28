"""The real data without its photos, for tests that add their own."""
import shutil
from pathlib import Path

from wander_content import config
from wander_content.catalog_io import load, save


def _strip(c):
    c.photos = {}
    for r in c.destinations + c.places:
        r.pop("photo", None)
    return c


def base():
    return _strip(load(config.DATA_DIR))


def copy_data(dest: Path) -> None:
    shutil.copytree(config.DATA_DIR, dest, ignore=shutil.ignore_patterns("photos"))
    save(_strip(load(dest)), dest)
