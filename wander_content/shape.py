"""Turns Gemini's JSON into records the app reads, and the schemas it answers in."""
import re

from . import config
from .checker import expected_level
from .text import nfc

FALLBACK_PHOTO = {"food": "pho", "stay": "hotel", "sight": "pagoda", "transport": "bus"}


def _clean(s) -> str:
    return nfc(re.sub(r"\s+", " ", s).strip()) if isinstance(s, str) else ""


def vnd(v) -> int | None:
    """"40.000đ" -> 40000, "45k" -> 45000, "1,2 triệu" -> 1200000, "Miễn phí" -> 0."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    if not isinstance(v, str):
        return None
    s = v.lower()
    if "miễn phí" in s or "free" in s:
        return 0
    m = re.search(r"(\d+(?:[.,]\d+)*)\s*(triệu|tr\b|k\b|nghìn|ngàn)?", s)
    if not m:
        return None
    num, unit = m.group(1), m.group(2)
    if unit in ("triệu", "tr"):
        return int(float(num.replace(".", "").replace(",", ".")) * 1_000_000)
    if unit in ("k", "nghìn", "ngàn"):
        return int(float(num.replace(",", ".")) * 1000)
    return int(num.replace(".", "").replace(",", ""))


def _num(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        m = re.search(r"\d+(?:[.,]\d+)?", v)
        if m:
            return float(m.group(0).replace(",", "."))
    return None


def place(raw: dict, dest: dict) -> dict | None:
    name = _clean(raw.get("name"))
    kind = raw.get("type")
    if not name or kind not in config.TYPES:
        return None
    price = vnd(raw.get("pricePerPerson"))
    price = 0 if price is None else max(0, int(round(price / 5000.0)) * 5000)
    level = _num(raw.get("priceLevel"))
    level = expected_level(kind, price) if level is None else min(4, max(1, int(level)))
    rating = _num(raw.get("rating"))
    rating = 0.0 if rating is None else round(min(5.0, max(0.0, rating)), 1)
    photo = raw.get("photo")
    photo = photo if photo in config.PHOTOS else FALLBACK_PHOTO[kind]
    tags = [t for t in raw.get("tags") or [] if t in config.TAGS][:3]
    out = {
        "type": kind,
        "name": name,
        "priceLevel": level,
        "pricePerPerson": price,
        "hours": _clean(raw.get("hours")),
        "rating": rating,
        "image": f"images/places/{photo}.jpg",
        "tiktokQuery": _clean(raw.get("tiktokQuery")) or f"{name} {dest['name']}",
        "description": _clean(raw.get("description")),
        "tags": tags,
        "outdoor": bool(raw.get("outdoor")) and kind not in ("food", "stay"),
        "address": _clean(raw.get("address")),
    }
    if raw.get("category"):
        out["category"] = _clean(raw["category"])
    return out


_S, _I, _N, _B = {"type": "STRING"}, {"type": "INTEGER"}, {"type": "NUMBER"}, {"type": "BOOLEAN"}


def _arr(items: dict) -> dict:
    return {"type": "ARRAY", "items": items}


def _obj(props: dict, required: list) -> dict:
    return {"type": "OBJECT", "properties": props, "required": required}


PLACE_SCHEMA = _obj({"places": _arr(_obj({
    "name": _S, "address": _S, "category": _S,
    "pricePerPerson": _I, "priceLevel": _I, "hours": _S, "rating": _N,
    "description": _S, "tiktokQuery": _S, "outdoor": _B,
    "tags": _arr({"type": "STRING", "enum": config.TAGS}),
    "photo": {"type": "STRING", "enum": config.PHOTOS},
}, ["name", "address", "pricePerPerson", "description", "outdoor", "photo"]))}, ["places"])

DESTINATION_SCHEMA = _obj({
    "found": _B, "name": _S, "province": _S,
    "region": {"type": "STRING", "enum": config.REGIONS},
    "intro": _S, "bestMonths": _arr(_I),
    "tags": _arr({"type": "STRING", "enum": config.TAGS}),
    "photo": {"type": "STRING", "enum": config.PHOTOS},
    "island": _B, "suggestedDays": _I, "aliases": _arr(_S),
}, ["found"])

TEMPLATES_SCHEMA = _obj({"templates": _arr(_obj({
    "days": _I, "dayPlaceIds": _arr(_arr(_S)),
}, ["days", "dayPlaceIds"]))}, ["templates"])

TODOS_SCHEMA = _obj({"todos": _arr(_obj({
    "group": {"type": "STRING", "enum": config.TODO_GROUPS}, "title": _S,
}, ["group", "title"]))}, ["todos"])

MONTH_TRENDS_SCHEMA = _obj({
    "tiktokKeywords": _arr(_S),
    "seasonalDestinationIds": _arr(_S),
    "dishPlaceIds": _arr(_S),
    "sampleTemplateIds": _arr(_S),
    "reasons": _arr(_obj({"id": _S, "reason": _S}, ["id", "reason"])),
}, ["tiktokKeywords", "seasonalDestinationIds", "dishPlaceIds", "sampleTemplateIds"])
