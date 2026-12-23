"""Reads and writes the catalog files in data/ (the app's assets/mock
format) plus photos.json."""
import copy
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

FILES = ["destinations", "places", "templates", "weather", "trends", "prep_todos"]


@dataclass
class Catalog:
    destinations: list = field(default_factory=list)
    places: list = field(default_factory=list)
    templates: list = field(default_factory=list)
    weather: dict = field(default_factory=dict)
    trends: dict = field(default_factory=dict)
    prep_todos: dict = field(default_factory=dict)
    # photo id -> {path, width, height, title, author, license, licenseUrl, source}
    photos: dict = field(default_factory=dict)

    def copy(self) -> "Catalog":
        return copy.deepcopy(self)

    def destination(self, dest_id: str) -> dict | None:
        return next((d for d in self.destinations if d["id"] == dest_id), None)

    def places_in(self, dest_id: str) -> list:
        return [p for p in self.places if p["destinationId"] == dest_id]


def load(mock_dir: Path) -> Catalog:
    data = {
        name: json.loads((mock_dir / f"{name}.json").read_text(encoding="utf-8"))
        for name in FILES
    }
    photos = mock_dir / "photos.json"
    data["photos"] = json.loads(photos.read_text(encoding="utf-8")) if photos.exists() else {}
    return Catalog(**data)


def save(c: Catalog, mock_dir: Path) -> None:
    mock_dir.mkdir(parents=True, exist_ok=True)
    for name in FILES + ["photos"]:
        text = json.dumps(getattr(c, name), ensure_ascii=False, indent=1)
        (mock_dir / f"{name}.json").write_text(text + "\n", encoding="utf-8")


def haversine_km(a_lat: float, a_lng: float, b_lat: float, b_lng: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lng - a_lng)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))
