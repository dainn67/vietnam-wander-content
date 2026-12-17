"""Merges one researched destination into the catalog, keeping ids (spec §3)."""
import json
from dataclasses import asdict, dataclass, field

from .catalog_io import Catalog
from .text import similar_names, slug, town_words

# Fields of a place the merge never takes from research for a matched place.
KEEP_ON_MATCH = ("id", "destinationId", "name")
DEST_UPDATABLE = ("intro", "bestMonths", "tags")


@dataclass
class Staged:
    """One researched destination, written to out/<id>.json.

    templates refer to places as "#<index into places>" or by real id.
    moved maps an existing place id to a corrected [lat, lng].
    """
    destination: dict
    places: list = field(default_factory=list)
    templates: list = field(default_factory=list)
    prep_todos: list = field(default_factory=list)
    moved: dict = field(default_factory=dict)
    report: list = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=1)

    @classmethod
    def from_json(cls, text: str) -> "Staged":
        return cls(**json.loads(text))


def dest_id_for(name: str) -> str:
    """Destination ids are the name without accents or spaces: "Mộc Châu" -> "mocchau"."""
    return slug(name).replace("-", "")


def _dedupe(places: list, ignore: set[str]) -> tuple[list, dict]:
    """Drops near-identical staged places (same type), keeping the higher rating.

    Returns the kept places and a map from old index to new index.
    """
    kept: list = []
    where: dict[int, int] = {}
    for i, p in enumerate(places):
        twin = next((k for k, q in enumerate(kept)
                     if q["type"] == p["type"] and similar_names(q["name"], p["name"], ignore)), None)
        if twin is None:
            where[i] = len(kept)
            kept.append(p)
        else:
            where[i] = twin
            if p.get("rating", 0) > kept[twin].get("rating", 0):
                kept[twin] = p
    return kept, where


def _closest_weather(c: Catalog, region: str, lat: float) -> list:
    same = [d for d in c.destinations if d.get("region") == region and d["id"] in c.weather]
    pool = same or [d for d in c.destinations if d["id"] in c.weather]
    best = min(pool, key=lambda d: abs(d["lat"] - lat))
    return [dict(day) for day in c.weather[best["id"]]]


def merge(c: Catalog, s: Staged, today: str) -> tuple[Catalog, set[str]]:
    new = c.copy()
    changed: set[str] = set()
    d_in = dict(s.destination)
    did = d_in.get("id") or dest_id_for(d_in["name"])

    existing = new.destination(did)
    if existing:
        for k in DEST_UPDATABLE:
            if d_in.get(k):
                existing[k] = d_in[k]
        existing["aliases"] = existing["aliases"] + [
            a for a in d_in.get("aliases", []) if a not in existing["aliases"]]
        existing["updatedAt"] = today
    else:
        dest = {**d_in, "id": did, "updatedAt": today}
        new.destinations.append(dest)
        new.weather[did] = _closest_weather(c, dest["region"], dest["lat"])
        new.prep_todos[did] = list(s.prep_todos)
    changed.add(did)

    town = town_words(new.destination(did)["name"])
    taken = {p["id"] for p in new.places}
    old_here = [p for p in new.places if p["destinationId"] == did]
    staged, where = _dedupe(s.places, town)
    final_ids: list[str] = []
    for p in staged:
        match = next((o for o in old_here
                      if o["type"] == p["type"] and similar_names(o["name"], p["name"], town)), None)
        if match:
            for k, v in p.items():
                if k not in KEEP_ON_MATCH:
                    match[k] = v
            match["updatedAt"] = today
            final_ids.append(match["id"])
        else:
            base = f"{did}-{slug(p['name'])}"[:76].rstrip("-")
            pid, n = base, 2
            while pid in taken:
                pid, n = f"{base}-{n}", n + 1
            taken.add(pid)
            rec = {"id": pid, "destinationId": did, **{k: v for k, v in p.items() if k not in KEEP_ON_MATCH},
                   "name": p["name"], "updatedAt": today}
            new.places.append(rec)
            old_here.append(rec)
            final_ids.append(pid)
        changed.add(final_ids[-1])

    for pid, (lat, lng) in s.moved.items():
        p = next((p for p in new.places if p["id"] == pid), None)
        if p:
            p["lat"], p["lng"], p["updatedAt"] = lat, lng, today
            changed.add(pid)

    def resolve(ref: str) -> str:
        if ref.startswith("#"):
            return final_ids[where[int(ref[1:])]]
        return ref

    for t in s.templates:
        tid = f"{did}-{t['days']}d"
        seen: set[str] = set()
        days = []
        for day in t["dayPlaceIds"]:
            # "#n" and an old id can name the same place once resolved: keep the first.
            ids = [i for i in (resolve(r) for r in day) if not (i in seen or seen.add(i))]
            days.append(ids)
        rec = {"id": tid, "destinationId": did, "days": t["days"], "dayPlaceIds": days,
               "updatedAt": today}
        new.templates = [x for x in new.templates if x["id"] != tid] + [rec]
        changed.add(tid)
    return new, changed
