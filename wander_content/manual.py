"""Stages research written by hand (or by another agent) instead of Gemini.

Input (JSON):
  destination: name, plus for a new one: province, region, intro, bestMonths, tags, photo,
               aliases, suggestedDays, island, optional pin {lat, lng, source}
  places:      type, name, address, pricePerPerson, priceLevel, hours, rating, description,
               tags, outdoor, photo, category, sources, optional pin {lat, lng, source}
               (a pin taken from map data, e.g. OpenStreetMap; otherwise looked up by name)
  templates:   [{days, dayPlaces: [[place name, ...], ...]}]
  prepTodos:   [{group, title}]  (new destinations)
"""
from . import config, shape
from .catalog_io import Catalog
from .merge import Staged, dest_id_for
from .research import _months, fit_description, fix_template
from .text import strip_accents


TREND_KEYS = ["tiktokKeywords", "seasonalDestinationIds", "dishPlaceIds", "sampleTemplateIds", "reasons"]


def stage_trend_month(data: dict, current: dict) -> dict:
    """Adds one month (data["month"]) to the trends; the top-level fallback lists stay."""
    out = {**current, "months": dict(current.get("months") or {})}
    out["months"][str(int(data["month"]))] = {k: data[k] for k in TREND_KEYS if k in data}
    return out


def _given_pin(p: dict):
    pin = p.get("pin") or {}
    lat, lng = pin.get("lat"), pin.get("lng")
    if isinstance(lat, (int, float)) and isinstance(lng, (int, float)) and config.in_vietnam(lat, lng):
        return round(float(lat), 6), round(float(lng), 6)
    return None


def stage_research(data: dict, c: Catalog, pinner) -> Staged | None:
    d_in = data["destination"]
    name = " ".join(d_in["name"].split())
    existing = c.destination(dest_id_for(name))
    report = [f"## {name} ({existing['id'] if existing else dest_id_for(name)}) — nghiên cứu thủ công"]
    if existing:
        dest = existing
        staged_dest = {"id": existing["id"]}
    else:
        centre = _given_pin(d_in)
        if centre is None:
            hit = pinner.pin(name, d_in.get("province", ""),
                             {"id": "_vn", "name": d_in.get("province", ""), "lat": 16.0, "lng": 106.0},
                             kind="transport")
            if hit is None:
                report.append("- Bỏ qua: không xác định được vị trí điểm đến")
                return None
            centre = (round(hit.lat, 6), round(hit.lng, 6))
        photo = d_in.get("photo") if d_in.get("photo") in config.PHOTOS else "old-town"
        dest = {
            "id": dest_id_for(name), "name": name,
            "region": d_in.get("region") if d_in.get("region") in config.REGIONS else "Miền Bắc",
            "lat": centre[0], "lng": centre[1],
            "image": f"images/places/{photo}.jpg",
            "intro": " ".join((d_in.get("intro") or "").split()),
            "bestMonths": _months(d_in.get("bestMonths")),
            "tags": [t for t in d_in.get("tags") or [] if t in config.TAGS][:3],
            "aliases": list(dict.fromkeys([strip_accents(name).lower()] + list(d_in.get("aliases") or []))),
        }
        if d_in.get("island"):
            dest["island"] = True
        if isinstance(d_in.get("suggestedDays"), int):
            dest["suggestedDays"] = d_in["suggestedDays"]
        staged_dest = dest

    places, dropped = [], []
    for raw in data.get("places") or []:
        p = shape.place(raw, dest)
        if p is None:
            continue
        desc = fit_description(p["description"])
        if desc is None:
            dropped.append(f"{p['name']} (mô tả quá ngắn)")
            continue
        p["description"] = desc
        given = _given_pin(raw)
        if given:
            p["lat"], p["lng"] = given
            if (raw.get("pin") or {}).get("source"):
                p["pinSource"] = raw["pin"]["source"]
        else:
            hit = pinner.pin(p["name"], p.get("address", ""), dest, kind=p["type"])
            if hit is None:
                dropped.append(f"{p['name']} — {p.get('address') or 'không có địa chỉ'}")
                continue
            p["lat"], p["lng"] = round(hit.lat, 6), round(hit.lng, 6)
        if raw.get("sources"):
            p["sources"] = list(raw["sources"])[:5]
        places.append(p)

    ref = {p["name"]: f"#{i}" for i, p in enumerate(places)}
    pool = {f"#{i}": p["type"] for i, p in enumerate(places)}
    for o in c.places_in(dest["id"]):
        ref.setdefault(o["name"], o["id"])
        pool[o["id"]] = o["type"]
    templates = []
    for t in data.get("templates") or []:
        days = [[ref[n] for n in day if n in ref] for day in t.get("dayPlaces") or []]
        fixed = fix_template({"days": t.get("days"), "dayPlaceIds": days}, pool)
        if fixed and fixed["days"] not in {x["days"] for x in templates}:
            templates.append(fixed)
    if not existing and {x["days"] for x in templates} != {2, 3, 4}:
        report.append("- Thiếu lịch trình 2, 3 hoặc 4 ngày: checker sẽ chặn")

    todos = [{"group": t["group"], "title": " ".join(t["title"].split())}
             for t in data.get("prepTodos") or []
             if t.get("group") in config.TODO_GROUPS and 0 < len(t.get("title", "")) <= 80][:4]
    for k in config.TYPES:
        report.append(f"- {k}: {sum(1 for p in places if p['type'] == k)} nơi")
    report += [f"- Không xác định được vị trí / bỏ: {line}" for line in dropped]
    return Staged(destination=staged_dest, places=places, templates=templates,
                  prep_todos=[] if existing else todos, report=report)
