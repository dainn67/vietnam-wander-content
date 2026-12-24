"""Writes the versioned bundle GitHub Pages serves (design §5.2)."""
import hashlib
import json
import shutil
from datetime import date, datetime, timezone
from pathlib import Path

from . import config
from .catalog_io import FILES, Catalog, load

SCHEMA = 1
KEEP = 3


def next_version(today: date, existing: list[str]) -> str:
    """`YYYY-MM-<letter>`: the letter after the highest one used this month,
    so the new version always sorts after every existing one (apps compare
    versions as text). Raises if it would not be newer."""
    month = today.strftime("%Y-%m")
    used = [v.rsplit("-", 1)[1] for v in existing if v.startswith(month + "-")]
    letters = "abcdefghijklmnopqrstuvwxyz"
    nxt = letters.index(max(used)) + 1 if used else 0
    if nxt >= len(letters):
        raise ValueError(f"more than 26 versions in {month}")
    version = f"{month}-{letters[nxt]}"
    latest = max(existing, default="")
    if version <= latest:
        raise ValueError(f"{version} is not newer than the published {latest}")
    return version


def _versions(v1: Path) -> list[str]:
    return sorted(p.stem.removeprefix("catalog-") for p in v1.glob("catalog-*.json"))


def _bundle(c: Catalog) -> dict:
    out = {name: getattr(c, name) for name in FILES}
    out["photos"] = c.photos
    return out


def publish(data_dir: Path, public_dir: Path, today: date) -> str:
    """Writes public/v1/: the catalog, its photos and the manifest. Returns
    the new version. Call only after the checker passed."""
    c = load(data_dir)
    v1 = public_dir / "v1"
    (v1 / "photos").mkdir(parents=True, exist_ok=True)
    existing = _versions(v1)
    manifest_file = v1 / "manifest.json"
    if manifest_file.exists():
        existing.append(json.loads(manifest_file.read_text(encoding="utf-8")).get("version", ""))
    version = next_version(today, existing)

    for pid, entry in c.photos.items():
        target = v1 / entry["path"]
        if not target.exists():
            shutil.copyfile(data_dir / entry["path"], target)

    name = f"catalog-{version}.json"
    body = json.dumps(_bundle(c), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    (v1 / name).write_bytes(body)

    min_build = int((data_dir / "min_app_build.txt").read_text(encoding="utf-8").strip() or 1)
    manifest = {
        "schema": SCHEMA, "version": version, "minAppBuild": min_build, "catalog": name,
        "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
        "publishedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    # The manifest last, after everything it names is in place.
    tmp = v1 / "manifest.json.tmp"
    tmp.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    tmp.replace(manifest_file)

    ids = config.published_ids(data_dir) | {d["id"] for d in c.destinations} | {p["id"] for p in c.places}
    (data_dir / "published_ids.txt").write_text("\n".join(sorted(ids)) + "\n", encoding="utf-8")

    _prune(v1)
    return version


def _prune(v1: Path) -> None:
    """Keeps the newest KEEP catalogs (a phone mid-download still finds its
    file) and the photos they use."""
    versions = _versions(v1)
    for old in versions[:-KEEP]:
        (v1 / f"catalog-{old}.json").unlink()
    used = set()
    for v in versions[-KEEP:]:
        j = json.loads((v1 / f"catalog-{v}.json").read_text(encoding="utf-8"))
        used |= {e["path"] for e in j.get("photos", {}).values()}
    for f in (v1 / "photos").glob("*"):
        if f"photos/{f.name}" not in used:
            f.unlink()


def diff(data_dir: Path, public_dir: Path) -> list[str]:
    """What data/ would change compared with the published catalog."""
    v1 = public_dir / "v1"
    manifest_file = v1 / "manifest.json"
    new = _bundle(load(data_dir))
    if not manifest_file.exists():
        return [f"Chưa xuất bản bản nào: {len(new['destinations'])} điểm đến, "
                f"{len(new['places'])} địa điểm, {len(new['photos'])} ảnh sẽ là bản đầu tiên."]
    m = json.loads(manifest_file.read_text(encoding="utf-8"))
    old = json.loads((v1 / m["catalog"]).read_text(encoding="utf-8"))
    lines = []
    for kind, label in (("destinations", "điểm đến"), ("places", "địa điểm")):
        before = {r["id"]: r for r in old[kind]}
        after = {r["id"]: r for r in new[kind]}
        for rid in sorted(after.keys() - before.keys()):
            lines.append(f"- Mới ({label}): {rid} · {after[rid]['name']}")
        for rid in sorted(after.keys() & before.keys()):
            if after[rid] != before[rid]:
                keys = sorted(k for k in after[rid].keys() | before[rid].keys()
                              if after[rid].get(k) != before[rid].get(k))
                lines.append(f"- Đổi ({label}): {rid} · {after[rid]['name']} ({', '.join(keys)})")
        for rid in sorted(before.keys() - after.keys()):
            lines.append(f"- BỊ XOÁ ({label}): {rid} · {before[rid]['name']} (không được phép)")
    for pid in sorted(new["photos"].keys() - old["photos"].keys()):
        p = new["photos"][pid]
        lines.append(f"- Ảnh mới: {pid} · {p['title']} · {p['author']} · {p['license']}")
    old_months, new_months = old["trends"].get("months", {}), new["trends"].get("months", {})
    for month in sorted(old_months.keys() | new_months.keys(), key=int):
        if old_months.get(month) != new_months.get(month):
            lines.append(f"- Xu hướng tháng {month} thay đổi")
    rest = {k: v for k, v in new["trends"].items() if k != "months"}
    if rest != {k: v for k, v in old["trends"].items() if k != "months"}:
        lines.append("- Xu hướng chung thay đổi")
    for name in ("templates", "weather", "prep_todos"):
        if new[name] != old[name]:
            lines.append(f"- {name} thay đổi")
    return lines or ["Không có gì mới so với bản đã xuất bản."]
