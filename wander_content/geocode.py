"""Exact pins: look a place up by name on MapTiler, then OpenStreetMap."""
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from . import config
from .catalog_io import haversine_km
from .text import key_words, slug, strip_accents

# Words in many place names that say what a place is, not which one it is.
TRAVEL_GENERIC = {
    "resort", "hotel", "homestay", "villa", "villas", "hostel", "lake", "house", "coffee",
    "spa", "garden", "view", "hill", "the", "and", "inn", "boutique", "motel", "apartment",
    "tho", "chua", "thac", "den", "dinh", "cong", "vien", "khu", "lich", "nghi", "tiem", "hem",
    "duong", "phuong", "lau", "kem", "nuong", "com", "che", "hai", "ben", "xe", "bay",
}

USER_AGENT = "vietnam-wander-content-tool/1.0"


@dataclass(frozen=True)
class Hit:
    lat: float
    lng: float
    label: str


def urllib_get(url: str, headers: dict, timeout: int) -> tuple[int, str]:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


class MapTiler:
    def __init__(self, key: str, get=urllib_get, types: str | None = None):
        """types="poi" finds named places (shops, sights); None also finds addresses."""
        self.key, self.get, self.types = key, get, types

    def search(self, query: str, near: tuple[float, float]) -> list[Hit]:
        q = urllib.parse.quote(query, safe="")
        query_params = {
            "key": self.key, "country": "vn", "language": "vi", "limit": 5,
            "proximity": f"{near[1]},{near[0]}",
        }
        if self.types:
            query_params["types"] = self.types
        params = urllib.parse.urlencode(query_params, safe=",")
        try:
            status, text = self.get(f"https://api.maptiler.com/geocoding/{q}.json?{params}",
                                    {"User-Agent": USER_AGENT}, 20)
        except OSError:
            return []
        if status != 200:
            return []
        out = []
        for f in json.loads(text).get("features", []):
            c = f.get("center") or (f.get("geometry") or {}).get("coordinates")
            if c and len(c) >= 2:
                out.append(Hit(float(c[1]), float(c[0]), f.get("place_name") or f.get("text") or ""))
        return out


class Nominatim:
    """OpenStreetMap search; at most one request a second (its usage policy)."""

    def __init__(self, get=urllib_get, sleep=time.sleep, clock=time.monotonic):
        self.get, self.sleep, self.clock = get, sleep, clock
        self._last: float | None = None

    def search(self, query: str, near: tuple[float, float]) -> list[Hit]:
        if self._last is not None:
            wait = 1.1 - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
        params = urllib.parse.urlencode({"format": "jsonv2", "countrycodes": "vn", "limit": 5, "q": query})
        try:
            status, text = self.get(f"https://nominatim.openstreetmap.org/search?{params}",
                                    {"User-Agent": USER_AGENT, "Accept-Language": "vi"}, 20)
        except OSError:
            return []
        finally:
            self._last = self.clock()
        if status != 200:
            return []
        return [Hit(float(r["lat"]), float(r["lon"]), r.get("display_name") or r.get("name") or "")
                for r in json.loads(text)]


def _plain(s: str) -> str:
    return " ".join(strip_accents(s).lower().replace(",", " ").split())


def accept(hit: Hit, place_name: str, dest: dict, kind: str = "sight", strict: bool = False) -> bool:
    """A hit counts only near the destination and when it names the place.

    Normal: at least half of the place's own distinctive words are in the hit's
    label. strict (for moving an existing pin): every word of the name is.
    """
    if not config.in_vietnam(hit.lat, hit.lng):
        return False
    if kind != "transport":
        if haversine_km(hit.lat, hit.lng, dest["lat"], dest["lng"]) > config.radius_km(dest["id"]):
            return False
    label = key_words(hit.label)
    words = key_words(place_name) - key_words(dest["name"])
    if strict:
        return words <= label if words else _plain(place_name) in _plain(hit.label)
    dest_words = {slug(dest["name"]).replace("-", ""), dest.get("id", "")}
    own = words - TRAVEL_GENERIC - dest_words
    if own:
        return len(own & label) >= max(1, math.ceil(len(own) / 2))
    return _plain(place_name) in _plain(hit.label)


class Pinner:
    def __init__(self, services: list):
        self.services = services

    @classmethod
    def default(cls, maptiler_key: str) -> "Pinner":
        """Named places on MapTiler, then OpenStreetMap, then MapTiler addresses."""
        services = [Nominatim()]
        if maptiler_key:
            services = [MapTiler(maptiler_key, types="poi"), Nominatim(), MapTiler(maptiler_key)]
        return cls(services)

    def pin(self, name: str, address: str, dest: dict, kind: str = "sight",
            strict: bool = False) -> Hit | None:
        queries = []
        for q in (f"{name}, {address}" if address.strip() else "", f"{name}, {dest['name']}"):
            if q and q not in queries:
                queries.append(q)
        for svc in self.services:
            for q in queries:
                for hit in svc.search(q, (dest["lat"], dest["lng"])):
                    if accept(hit, name, dest, kind, strict):
                        return hit
        return None
