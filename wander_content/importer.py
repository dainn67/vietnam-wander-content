"""Merges everything in out/ with the app's data, checks it, then writes it."""
import json
from pathlib import Path

from . import config
from .catalog_io import Catalog, load, save
from .checker import CheckResult, check
from .merge import Staged, merge


def merged(mock_dir: Path, out_dir: Path, today: str) -> tuple[Catalog, Catalog, set[str]]:
    """(old, new, changed ids): every out/<id>.json merged in, plus out/trends.json."""
    old = load(mock_dir)
    new, changed = old, set()
    for f in sorted(out_dir.glob("*.json")):
        if f.name == "trends.json":
            continue
        new, ch = merge(new, Staged.from_json(f.read_text(encoding="utf-8")), today)
        changed |= ch
    trends = out_dir / "trends.json"
    if trends.exists():
        new = new.copy()
        new.trends = json.loads(trends.read_text(encoding="utf-8"))
    return old, new, changed


def import_all(mock_dir: Path, out_dir: Path, today: str, write: bool = True,
               bundled: set[str] | None = None) -> CheckResult:
    old, new, changed = merged(mock_dir, out_dir, today)
    r = check(new, old, changed, bundled, published_ids=config.published_ids(mock_dir), data_dir=mock_dir)
    if r.ok and write:
        save(new, mock_dir)
    return r
