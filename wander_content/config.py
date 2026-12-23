"""Paths, keys and the values the app accepts."""
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
# The source of truth: the catalog files the app reads, plus photos.
DATA_DIR = TOOL_ROOT / "data"
# What GitHub Pages serves (built by `content.py publish`).
PUBLIC_DIR = TOOL_ROOT / "public"
OUT_DIR = TOOL_ROOT / "out"


def published_ids(data_dir: Path = DATA_DIR) -> set[str]:
    """Every destination and place id ever published (never removed)."""
    f = data_dir / "published_ids.txt"
    if not f.exists():
        return set()
    return {line.strip() for line in f.read_text(encoding="utf-8").splitlines() if line.strip()}


def bundled_images(data_dir: Path = DATA_DIR) -> set[str]:
    """Photos built into the app (`images/places/pho.jpg`, …), listed in
    data/bundled_images.txt."""
    text = (data_dir / "bundled_images.txt").read_text(encoding="utf-8")
    return {line.strip() for line in text.splitlines() if line.strip()}

# Photos packaged with the app (assets/images/places/<name>.jpg); same list
# as PlaceDiscovery.photos in the app.
PHOTOS = [
    "airport", "banh-can", "banh-mi", "banh-xeo", "bay", "beach", "boat",
    "bun-bo-hue", "bun-cha", "bungalow", "bus", "ca-phe-trung", "cable-car",
    "cao-lau", "cave", "che", "citadel", "com-tam", "cyclo", "dragon-bridge",
    "goi-cuon", "homestay", "hostel", "hotel", "lake", "lau", "market",
    "mi-quang", "motorbike", "mountain-pass", "nem-nuong", "old-town",
    "pagoda", "pho", "resort", "rice-terrace", "seafood", "tea-hill", "train",
    "waterfall",
]
REGIONS = ["Miền Bắc", "Miền Trung", "Tây Nguyên", "Miền Nam"]
TAGS = ["biển", "núi", "ẩm thực", "văn hoá", "chill", "phượt"]
TYPES = ["stay", "food", "sight", "transport"]
TODO_GROUPS = ["papers", "luggage", "booking", "other"]

# Rough box around Vietnam (same as PlaceDiscovery.inVietnam).
VN_BOX = (8.0, 23.6, 102.0, 110.0)  # lat min, lat max, lng min, lng max
RADIUS_KM = 60
# Destinations that are a region, not a town: Hà Giang's loop runs to Lũng Cú.
RADIUS_OVERRIDES = {"hagiang": 130}


def radius_km(dest_id: str) -> float:
    return RADIUS_OVERRIDES.get(dest_id, RADIUS_KM)

GEMINI_MODEL = "gemini-3.1-flash-lite"
GEMINI_BACKUP_MODEL = "gemini-3.5-flash-lite"


def in_vietnam(lat: float, lng: float) -> bool:
    a, b, c, d = VN_BOX
    return a <= lat <= b and c <= lng <= d


@dataclass(frozen=True)
class Keys:
    gemini: str
    maptiler: str


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def load_keys(env: Mapping[str, str] = os.environ, tool_root: Path = TOOL_ROOT) -> Keys:
    """Environment first, then a git-ignored env.json beside the tool.
    Missing keys are ''. Only the Gemini commands need them."""
    file = _read(tool_root / "env.json")
    gemini = (env.get("GEMINI_API_KEY") or file.get("GEMINI_API_KEY")
              or file.get("GEMINI_TOOL_KEY") or "")
    maptiler = env.get("MAPTILER_KEY") or file.get("MAPTILER_KEY") or ""
    return Keys(gemini=gemini, maptiler=maptiler)
