"""Photos downloaded with the content: allowed licenses and credits."""
import hashlib
import re
import time
from pathlib import Path

# Licenses that allow reuse with credit (design §3). NC and ND never.
ALLOWED = ("CC0", "Public domain", "CC BY", "CC BY-SA")

CREDIT_FIELDS = ("path", "width", "height", "title", "author", "license", "licenseUrl", "source")

_CC = re.compile(r"^cc[\s_-]*by(?P<sa>[\s_-]*sa)?(?:[\s_-]*(?P<ver>\d(?:\.\d)?))?(?P<rest>.*)$")


def license_name(raw: str) -> str | None:
    """A license as shown in credits ("CC BY-SA 4.0", "CC0", "Public
    domain"), or None when it doesn't allow reuse with credit."""
    s = " ".join((raw or "").strip().split())
    low = s.lower()
    if not low:
        return None
    if re.search(r"(^|[\s_-])(nc|nd)([\s_-]|$)", low):
        return None
    if low in ("pd", "public domain") or low.startswith("public domain"):
        return "Public domain"
    if low.startswith("cc0") or low.startswith("cc-zero"):
        return "CC0"
    m = _CC.match(low)
    if not m:
        return None
    name = "CC BY-SA" if m.group("sa") else "CC BY"
    if m.group("ver"):
        name += f" {m.group('ver')}"
    rest = m.group("rest").strip(" -_").upper()
    if rest:
        if rest != "IGO":
            return None
        name += " IGO"
    return name


MIN_WIDTH = 800
PLACE_WIDTH = 800
COVER_WIDTH = 960
# Bus stations and homestays rarely have good free photos: not searched.
PLACE_TYPES = ("sight", "food")


def pick(cands: list) -> "object | None":
    """The best match that is wide enough, landscape, with an allowed license."""
    for c in cands:
        if c.width >= MIN_WIDTH and c.width > c.height and license_name(c.license) and c.author:
            return c
    return None


def photo_id(record_id: str, source: str, photos: dict) -> str:
    """`<recordId>-<8 hex of the source>`; never the id of a different picture."""
    base = f"{record_id}-{hashlib.sha1(source.encode('utf-8')).hexdigest()[:8]}"
    pid, n = base, 2
    while pid in photos and photos[pid].get("source") != source:
        pid, n = f"{base}-{n}", n + 1
    return pid


def _record(c, record_id: str) -> dict:
    rec = c.destination(record_id) or next((p for p in c.places if p["id"] == record_id), None)
    if rec is None:
        raise KeyError(record_id)
    return rec


def _save(c, data_dir: Path, rec: dict, best, data: bytes, width: int) -> str:
    pid = photo_id(rec["id"], best.source, c.photos)
    path = f"photos/{pid}.jpg"
    (data_dir / "photos").mkdir(parents=True, exist_ok=True)
    (data_dir / path).write_bytes(data)
    c.photos[pid] = {
        # The size of the copy Commons actually sent.
        "path": path, "width": best.thumb_width or width,
        "height": best.thumb_height or round(width * best.height / best.width),
        "title": best.title, "author": best.author, "license": license_name(best.license),
        "licenseUrl": best.license_url, "source": best.source,
    }
    old = rec.get("photo")
    rec["photo"] = pid
    if old and old != pid:
        _drop_if_unused(c, data_dir, old)
    return f"- {rec['id']}: {best.title} · {best.author} · {license_name(best.license)}"


def _drop_if_unused(c, data_dir: Path, pid: str) -> None:
    if any(r.get("photo") == pid for r in c.destinations + c.places):
        return
    entry = c.photos.pop(pid, None)
    if entry:
        (data_dir / entry["path"]).unlink(missing_ok=True)


def set_photo(c, data_dir: Path, record_id: str, cand, download) -> str:
    """Uses a chosen Commons file for one destination or place."""
    rec = _record(c, record_id)
    if not license_name(cand.license):
        raise ValueError(f"license {cand.license!r} doesn't allow reuse")
    if not cand.author:
        raise ValueError("no author on Commons")
    data = download(cand.thumb_url)
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("not a JPEG")
    width = COVER_WIDTH if c.destination(record_id) else PLACE_WIDTH
    return _save(c, data_dir, rec, cand, data, width)


def clear_photo(c, data_dir: Path, record_id: str) -> None:
    """Back to the photo built into the app; the photo goes if nothing else uses it."""
    rec = _record(c, record_id)
    pid = rec.pop("photo", None)
    if pid:
        _drop_if_unused(c, data_dir, pid)


def fill(c, data_dir: Path, find, download, limit: int = 60, sleep=time.sleep) -> list[str]:
    """Finds a photo for destinations and places (sights, food) that have
    none. Sets `photo`, writes the file under data/photos/ and its credit in
    c.photos. At most `limit` searches. Returns report lines."""
    report, searches = [], 0
    names = {d["id"]: d["name"] for d in c.destinations}
    todo = [(d, f"{d['name']} Việt Nam", COVER_WIDTH) for d in c.destinations if not d.get("photo")]
    todo += [(p, f"{p['name']} {names.get(p['destinationId'], '')}".strip(), PLACE_WIDTH)
             for p in c.places if not p.get("photo") and p.get("type") in PLACE_TYPES]
    for rec, query, width in todo:
        if searches >= limit:
            report.append(f"- dừng sau {limit} lượt tìm; chạy lại để tìm tiếp")
            break
        if searches:
            sleep(1)
        searches += 1
        try:
            best = pick(find(query, width))
        except Exception as e:  # network trouble: skip this one
            report.append(f"- {rec['id']}: lỗi tìm ảnh ({e})")
            continue
        if best is None:
            report.append(f"- {rec['id']}: không có ảnh phù hợp, giữ ảnh có sẵn")
            continue
        try:
            data = download(best.thumb_url)
        except Exception as e:
            report.append(f"- {rec['id']}: lỗi tải ảnh ({e})")
            continue
        if not data.startswith(b"\xff\xd8"):
            report.append(f"- {rec['id']}: tệp tải về không phải JPEG, bỏ qua")
            continue
        report.append(_save(c, data_dir, rec, best, data, width))
    return report
