"""Blocks bad data before it reaches the app (design §5.4)."""
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .catalog_io import Catalog, haversine_km
from .photos import CREDIT_FIELDS, license_name
from .text import similar_names, town_words

ID_RE = re.compile(r"^[a-z0-9-]{3,80}$")
EMOJI_RE = re.compile(f"[{chr(0x1F000)}-{chr(0x1FAFF)}{chr(0x2600)}-{chr(0x27BF)}]")

# Content spec §5.4: VND per person, upper bounds of levels 1-3.
PRICE_BOUNDS = {
    "food": (50_000, 150_000, 400_000),
    "stay": (250_000, 700_000, 1_800_000),
    "sight": (50_000, 200_000, 600_000),
    "transport": (50_000, 200_000, 600_000),
}

DEST_FIELDS = {"id": str, "name": str, "region": str, "lat": (int, float), "lng": (int, float),
               "image": str, "intro": str, "bestMonths": list, "tags": list, "aliases": list}
PLACE_FIELDS = {"id": str, "destinationId": str, "type": str, "name": str, "lat": (int, float),
                "lng": (int, float), "priceLevel": int, "pricePerPerson": int, "hours": str,
                "rating": (int, float), "image": str, "tiktokQuery": str, "description": str,
                "tags": list, "outdoor": bool}
TEMPLATE_FIELDS = {"id": str, "destinationId": str, "days": int, "dayPlaceIds": list}
TREND_LISTS = ["tiktokKeywords", "seasonalDestinationIds", "dishPlaceIds", "sampleTemplateIds"]


@dataclass
class CheckResult:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def expected_level(kind: str, price: int) -> int:
    a, b, c = PRICE_BOUNDS[kind]
    return 1 if price < a else 2 if price < b else 3 if price <= c else 4


def check(new: Catalog, old: Catalog, changed_ids: set[str],
          bundled: set[str] | None = None, published_ids: set[str] = frozenset(),
          data_dir: Path = config.DATA_DIR) -> CheckResult:
    images = config.bundled_images() if bundled is None else bundled
    r = CheckResult()
    err, warn = r.errors.append, r.warnings.append

    def text_rule(rid: str, msg: str):
        (err if rid in changed_ids else warn)(f"{rid}: {msg}")

    def fields(rec: dict, spec: dict, label: str) -> bool:
        rid = rec.get("id", "?")
        good = True
        for name, kind in spec.items():
            v = rec.get(name)
            if v is None or (isinstance(v, bool) and kind is not bool) or not isinstance(v, kind):
                err(f"{rid}: {label} field {name} missing or wrong type")
                good = False
        return good

    def ids(records: list, label: str):
        seen = set()
        for rec in records:
            rid = rec.get("id", "")
            if rid in seen:
                err(f"{rid}: {label} id used twice")
            seen.add(rid)
            if not ID_RE.match(rid):
                err(f"{rid}: {label} id must match [a-z0-9-]{{3,80}}")
            if rid.startswith("ai-") or "-ai-" in rid:
                err(f"{rid}: ids starting with ai- or containing -ai- are reserved for the app")

    def is_nfc(s: str) -> bool:
        return unicodedata.is_normalized("NFC", s)

    ids(new.destinations, "destination")
    ids(new.places, "place")
    ids(new.templates, "template")

    # Published ids never disappear (spec §3).
    new_dest_ids = {d["id"] for d in new.destinations}
    new_place_ids = {p["id"] for p in new.places}
    for d in old.destinations:
        if d["id"] not in new_dest_ids:
            err(f"{d['id']}: destination missing (published ids must stay)")
    for p in old.places:
        if p["id"] not in new_place_ids:
            err(f"{p['id']}: place missing (published ids must stay)")
    for pid in sorted(set(published_ids) - new_dest_ids - new_place_ids):
        err(f"{pid}: published id missing (published ids must stay)")

    # Photos: every reference exists, every photo has its file and a credit
    # with a license that allows reuse.
    for rec in new.destinations + new.places:
        ref = rec.get("photo")
        if ref is not None and (not isinstance(ref, str) or ref not in new.photos):
            err(f"{rec.get('id', '?')}: photo {ref!r} not in photos")
    for photo_id, c in new.photos.items():
        if not isinstance(c, dict):
            err(f"photo {photo_id}: not an object")
            continue
        missing = [k for k in CREDIT_FIELDS if not isinstance(c.get(k), (str, int)) or c.get(k) in ("", None)]
        # Public-domain photos may have no license link.
        missing = [k for k in missing if not (k == "licenseUrl" and isinstance(c.get(k), str))]
        if missing:
            err(f"photo {photo_id}: credit field(s) {', '.join(missing)} missing")
        if license_name(str(c.get("license", ""))) is None:
            err(f"photo {photo_id}: license {c.get('license')!r} not allowed")
        path = c.get("path")
        if isinstance(path, str) and not (data_dir / path).is_file():
            err(f"photo {photo_id}: file {path} missing")

    dests = {}
    for d in new.destinations:
        if not fields(d, DEST_FIELDS, "destination"):
            continue
        dests[d["id"]] = d
        did = d["id"]
        if d["region"] not in config.REGIONS:
            err(f"{did}: region {d['region']!r} not allowed")
        if not config.in_vietnam(d["lat"], d["lng"]):
            err(f"{did}: centre outside Vietnam")
        months = d["bestMonths"]
        if any(isinstance(m, bool) or not isinstance(m, int) or not 1 <= m <= 12 for m in months) \
                or len(set(months)) != len(months):
            err(f"{did}: bestMonths must be 1-12 without repeats")
        bad_tags = [t for t in d["tags"] if t not in config.TAGS]
        if bad_tags:
            err(f"{did}: tags {bad_tags} not allowed")
        if len(d["tags"]) > 3:
            text_rule(did, "more than 3 tags")
        if d["image"] not in images:
            err(f"{did}: image {d['image']} not in the app")
        if len(new.weather.get(did, [])) != 7:
            err(f"{did}: needs 7 weather days")
        todos = new.prep_todos.get(did, [])
        if not 2 <= len(todos) <= 4:
            err(f"{did}: needs 2-4 prep to-dos, has {len(todos)}")

    places = {}
    for p in new.places:
        if not fields(p, PLACE_FIELDS, "place"):
            continue
        pid = p["id"]
        places[pid] = p
        d = dests.get(p["destinationId"])
        if d is None:
            err(f"{pid}: destination {p['destinationId']} does not exist")
            continue
        if p["type"] not in config.TYPES:
            err(f"{pid}: type {p['type']!r} not allowed")
            continue
        if not config.in_vietnam(p["lat"], p["lng"]):
            err(f"{pid}: pin outside Vietnam")
        elif p["type"] != "transport":  # buses and planes start elsewhere
            km = haversine_km(p["lat"], p["lng"], d["lat"], d["lng"])
            limit = config.radius_km(d["id"])
            if km > limit:
                err(f"{pid}: pin {km:.0f} km from {d['id']} (max {limit:.0f} km)")
        if p["type"] in ("food", "stay") and p["outdoor"]:
            err(f"{pid}: food and stay places must not be outdoor")
        if not 1 <= p["priceLevel"] <= 4:
            err(f"{pid}: priceLevel must be 1-4")
        if p["pricePerPerson"] < 0:
            err(f"{pid}: pricePerPerson must be >= 0")
        elif expected_level(p["type"], p["pricePerPerson"]) != p["priceLevel"]:
            warn(f"{pid}: priceLevel {p['priceLevel']} does not match {p['pricePerPerson']} VND")
        if not 0 <= p["rating"] <= 5:
            err(f"{pid}: rating must be 0-5")
        bad_tags = [t for t in p["tags"] if t not in config.TAGS]
        if bad_tags:
            err(f"{pid}: tags {bad_tags} not allowed")
        if p["image"] not in images:
            err(f"{pid}: image {p['image']} not in the app")
        if not 60 <= len(p["description"]) <= 220:
            text_rule(pid, f"description is {len(p['description'])} chars (60-220)")
        if EMOJI_RE.search(p["name"]):
            text_rule(pid, "emoji in name")
        if not all(is_nfc(p[k]) for k in ("name", "description", "tiktokQuery")):
            text_rule(pid, "text is not NFC")

    # Duplicates: same destination, within 30 m, near-identical names.
    by_dest: dict[str, list] = {}
    for p in places.values():
        by_dest.setdefault(p["destinationId"], []).append(p)
    for did, ps in by_dest.items():
        town = town_words(dests[did]["name"]) if did in dests else set()
        for i, a in enumerate(ps):
            for b in ps[i + 1:]:
                if haversine_km(a["lat"], a["lng"], b["lat"], b["lng"]) < 0.03 and similar_names(a["name"], b["name"], town):
                    err(f"{b['id']}: duplicate of {a['id']} (within 30 m, same name)")

    # Every destination needs enough of each kind for the app's planner.
    for did in dests:
        ps = by_dest.get(did, [])
        for t in config.TYPES:
            if sum(1 for p in ps if p["type"] == t) < 2:
                err(f"{did}: fewer than 2 {t} places")
        if not any(p["type"] == "sight" and p["outdoor"] for p in ps):
            err(f"{did}: needs at least one outdoor sight")

    template_ids = set()
    days_by_dest: dict[str, set] = {}
    for t in new.templates:
        if not fields(t, TEMPLATE_FIELDS, "template"):
            continue
        tid = t["id"]
        template_ids.add(tid)
        days_by_dest.setdefault(t["destinationId"], set()).add(t["days"])
        if t["destinationId"] not in dests:
            err(f"{tid}: destination {t['destinationId']} does not exist")
        if len(t["dayPlaceIds"]) != t["days"]:
            err(f"{tid}: has {len(t['dayPlaceIds'])} days, says {t['days']}")
        seen = []
        for n, day in enumerate(t["dayPlaceIds"], 1):
            day_places = []
            for i in day:
                p = places.get(i)
                if p is None:
                    err(f"{tid}: day {n} place {i} does not exist")
                    continue
                if p["destinationId"] != t["destinationId"]:
                    err(f"{tid}: day {n} place {i} is in another destination")
                if p["type"] == "stay":
                    err(f"{tid}: day {n} has a stay ({i}); the app adds stays itself")
                day_places.append(p)
            if not any(p["type"] == "food" for p in day_places):
                err(f"{tid}: day {n} has no food place")
            seen += day
        if len(set(seen)) != len(seen):
            err(f"{tid}: repeats a place")
    for did in dests:
        if not {2, 3, 4} <= days_by_dest.get(did, set()):
            err(f"{did}: needs plans for 2, 3 and 4 days")

    def trend_lists(tr: dict, label: str):
        for i in tr.get("seasonalDestinationIds", []):
            if i not in dests:
                err(f"trends {label}: destination {i} does not exist")
        for i in tr.get("dishPlaceIds", []):
            if places.get(i, {}).get("type") != "food":
                err(f"trends {label}: {i} is not a food place")
        for i in tr.get("sampleTemplateIds", []):
            if i not in template_ids:
                err(f"trends {label}: template {i} does not exist")

    for key in TREND_LISTS:
        if not isinstance(new.trends.get(key), list):
            err(f"trends: {key} missing")
    trend_lists(new.trends, "top")
    for month, tr in new.trends.get("months", {}).items():
        trend_lists(tr, f"month {month}")

    for group, todos in new.prep_todos.items():
        for todo in todos:
            if todo.get("group") not in config.TODO_GROUPS:
                err(f"{group}: to-do group {todo.get('group')!r} not allowed")
            if len(todo.get("title", "")) > 80:
                text_rule(group, f"to-do title over 80 chars: {todo.get('title')}")
    return r
