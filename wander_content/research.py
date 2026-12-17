"""Researches one destination into a Staged record (design §5.2)."""
import json
from pathlib import Path

from . import config, shape
from .catalog_io import Catalog, haversine_km
from .gemini import GeminiError, SearchRefused
from .merge import Staged, dest_id_for
from .text import similar_names, strip_accents, town_words

GROUPS = {"food": (15, 25), "sight": (15, 25), "stay": (6, 10), "transport": (4, 6)}
GROUP_LABEL = {"food": "quán ăn, món đặc sản, cà phê", "sight": "điểm tham quan, check-in, trải nghiệm",
               "stay": "khách sạn, homestay, resort", "transport": "cách đi tới và đi lại (bến xe, ga, sân bay, thuê xe)"}
MOVE_KM = 0.5       # an existing pin further off than this gets corrected
MAX_MOVE_KM = 10.0  # ...but a "correction" this large is more likely a wrong match
SAME_PIN_KM = 0.015

SYSTEM = """Bạn là chuyên gia du lịch Việt Nam, viết cho người Việt đi du lịch trong nước.
Chỉ nêu nơi có thật, đang hoạt động, đúng địa chỉ. Không bịa. Không chép nguyên văn từ blog hay review: viết bằng lời của bạn.
Giá tính bằng VND cho một người. Trả lời bằng tiếng Việt."""


def _months(v) -> list[int]:
    return sorted({m for m in v or [] if type(m) is int and 1 <= m <= 12})


def fit_description(s: str) -> str | None:
    """60-220 chars: too short -> None; too long -> cut at a sentence, else a word."""
    s = " ".join((s or "").split())
    if len(s) < 60:
        return None
    if len(s) <= 220:
        return s
    cut = s[:220]
    end = cut.rfind(". ")
    if end + 1 >= 60:
        return cut[:end + 1]
    return cut[:219].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def fix_template(t: dict, pool: dict[str, str]) -> dict | None:
    """Keeps known non-stay refs, no repeats, ≤6 a day, and a food place every day."""
    days = t.get("days")
    day_lists = t.get("dayPlaceIds") or []
    if not isinstance(days, int) or len(day_lists) != days:
        return None
    used: set[str] = set()
    out = []
    for day in day_lists:
        keep = []
        for r in day:
            if r in pool and pool[r] != "stay" and r not in used and len(keep) < 6:
                keep.append(r)
                used.add(r)
        if not any(pool[r] == "food" for r in keep):
            spare = next((r for r, k in pool.items() if k == "food" and r not in used), None)
            if spare is None:
                return None
            keep = keep[:5] + [spare]
            used.add(spare)
        out.append(keep)
    return {"days": days, "dayPlaceIds": out}


def _ask_json(gemini, prompt: str, schema: dict, search: bool, temperature: float = 0.3):
    """With search: research notes first, then shape them (search + schema in one call is unreliable)."""
    sources = []
    if search:
        notes = gemini.ask(SYSTEM, prompt, search=True, temperature=temperature)
        sources = notes.sources
        prompt = (f"{prompt}\n\nGhi chú tìm được trên web (chỉ dùng thông tin trong đây):\n{notes.text}")
    a = gemini.ask(SYSTEM, prompt, schema=schema, temperature=temperature)
    return json.loads(a.text), sources


def _destination_info(gemini, name: str, search: bool) -> dict:
    data, _ = _ask_json(gemini, (
        f'Nơi du lịch: "{name}" ở Việt Nam.\n'
        "Cho biết: found (có thật ở Việt Nam không), tên ngắn gọn người Việt hay gọi (không kèm tỉnh), tỉnh, vùng, "
        "giới thiệu 1-2 câu (80-200 ký tự), các tháng đẹp nhất (1-12), tối đa 3 phong cách nổi bật, ảnh gần giống nhất, "
        "có phải đảo không, số ngày nên đi (1-7), và 2-4 cách người ta gõ tìm nơi này (không dấu, viết tắt)."),
        shape.DESTINATION_SCHEMA, search, temperature=0.2)
    return data


def research(target: str, c: Catalog, gemini, pinner, search: bool = True) -> Staged | None:
    report: list[str] = []
    searches_before = getattr(gemini, "searches", 0)
    dest = c.destination(target) or c.destination(dest_id_for(target))
    new_dest = dest is None

    info = _destination_info(gemini, dest["name"] if dest else target, search)
    if new_dest:
        if not info.get("found") or not info.get("name"):
            return None
        name = " ".join(info["name"].split())
        province = info.get("province") or ""
        hit = pinner.pin(name, province, {"id": "_vn", "name": province, "lat": 16.0, "lng": 106.0},
                         kind="transport")
        if hit is None:
            return None
        photo = info.get("photo") if info.get("photo") in config.PHOTOS else "old-town"
        aliases = [strip_accents(name).lower()] + [a for a in info.get("aliases") or [] if a]
        dest = {
            "id": dest_id_for(name), "name": name,
            "region": info.get("region") if info.get("region") in config.REGIONS else "Miền Trung",
            "lat": round(hit.lat, 6), "lng": round(hit.lng, 6),
            "image": f"images/places/{photo}.jpg",
            "intro": " ".join((info.get("intro") or "").split()),
            "bestMonths": _months(info.get("bestMonths")),
            "tags": [t for t in info.get("tags") or [] if t in config.TAGS][:3],
            "aliases": list(dict.fromkeys(aliases)),
        }
        if info.get("island"):
            dest["island"] = True
        if isinstance(info.get("suggestedDays"), int) and 1 <= info["suggestedDays"] <= 10:
            dest["suggestedDays"] = info["suggestedDays"]
        staged_dest = dest
    else:
        staged_dest = {"id": dest["id"]}
        if info.get("found") is not False:
            if info.get("intro"):
                staged_dest["intro"] = " ".join(info["intro"].split())
            months = _months(info.get("bestMonths"))
            if months:
                staged_dest["bestMonths"] = months
            tags = [t for t in info.get("tags") or [] if t in config.TAGS][:3]
            if tags:
                staged_dest["tags"] = tags
            staged_dest["aliases"] = [a for a in info.get("aliases") or [] if a]

    report.append(f"## {dest['name']} ({dest['id']}){' — mới' if new_dest else ''}")
    if not search:
        report.append("- Chế độ: không dùng Google Search (chỉ kiến thức của Gemini, vị trí vẫn tra bản đồ)")

    town = town_words(dest["name"])
    places: list[dict] = []
    dropped: list[str] = []
    for group, (lo, hi) in GROUPS.items():
        prompt = (f"[{group}] Liệt kê {lo}-{hi} {GROUP_LABEL[group]} nổi tiếng và được người Việt yêu thích nhất ở "
                  f"{dest['name']} hiện nay. Mỗi nơi: tên như người địa phương gọi, địa chỉ cụ thể (số nhà, đường, "
                  "phường), giá trung bình một người (VND; chỗ ở: một đêm chia hai người; tham quan miễn phí: 0), "
                  "giờ mở cửa dạng HH:mm - HH:mm (hoặc 'Cả ngày'), điểm đánh giá 0-5, mô tả 80-200 ký tự bằng lời của "
                  "bạn, có ngoài trời không (mưa thì hỏng), tối đa 3 phong cách, ảnh gần giống nhất.")
        try:
            data, sources = _ask_json(gemini, prompt, shape.PLACE_SCHEMA, search)
        except SearchRefused:
            raise
        except (GeminiError, ValueError) as e:
            report.append(f"- {group}: lỗi Gemini, bỏ qua nhóm này ({str(e)[:120]})")
            continue
        for raw in data.get("places") or []:
            p = shape.place({**raw, "type": group}, dest)
            if p is None:
                continue
            desc = fit_description(p["description"])
            if desc is None:
                dropped.append(f"{p['name']} (mô tả quá ngắn)")
                continue
            p["description"] = desc
            hit = pinner.pin(p["name"], p.get("address", ""), dest, kind=group)
            if hit is None:
                dropped.append(f"{p['name']} — {p.get('address') or 'không có địa chỉ'}")
                continue
            twin = next((q for q in places if haversine_km(q["lat"], q["lng"], hit.lat, hit.lng) < SAME_PIN_KM
                         and not similar_names(q["name"], p["name"], town)), None)
            if twin:
                dropped.append(f"{p['name']} (trùng vị trí với {twin['name']}, có thể tra nhầm)")
                continue
            p["lat"], p["lng"] = round(hit.lat, 6), round(hit.lng, 6)
            if sources:
                p["sources"] = sources[:5]
            places.append(p)

    old = c.places_in(dest["id"])
    moved: dict[str, list] = {}
    for o in old:
        if any(p["type"] == o["type"] and similar_names(p["name"], o["name"], town) for p in places):
            continue
        hit = pinner.pin(o["name"], "", dest, kind=o["type"], strict=True)
        if hit and MOVE_KM < haversine_km(hit.lat, hit.lng, o["lat"], o["lng"]) <= MAX_MOVE_KM:
            moved[o["id"]] = [round(hit.lat, 6), round(hit.lng, 6)]
            report.append(f"- Dời vị trí {o['name']}: khớp \"{hit.label[:80]}\"")

    for t in config.TYPES:
        have = sum(1 for p in places if p["type"] == t) + sum(1 for o in old if o["type"] == t)
        if have < 2:
            report.append(f"- Bỏ qua: chỉ có {have} nơi loại {t} có vị trí xác định")
            return None
    if not any(p["type"] == "sight" and p["outdoor"] for p in places + old):
        report.append("- Bỏ qua: không có điểm tham quan ngoài trời")
        return None

    pool = {f"#{i}": p["type"] for i, p in enumerate(places)}
    pool.update({o["id"]: o["type"] for o in old})
    names = {f"#{i}": p["name"] for i, p in enumerate(places)}
    names.update({o["id"]: o["name"] for o in old})
    listing = "\n".join(f"{r}: {names[r]} ({k})" for r, k in pool.items() if k != "stay")
    templates = []
    try:
        data = json.loads(gemini.ask(SYSTEM, (
            f"Lập 3 lịch trình mẫu ở {dest['name']}: 2, 3 và 4 ngày. Chỉ dùng mã trong danh sách dưới đây. "
            "Mỗi ngày 2-6 nơi, theo thứ tự đi hợp lý (gần nhau), mỗi ngày ít nhất một quán ăn (food), "
            f"không lặp lại nơi nào, không có chỗ ở.\n{listing}"),
            schema=shape.TEMPLATES_SCHEMA, temperature=0.4).text)
        for t in data.get("templates") or []:
            fixed = fix_template(t, pool)
            if fixed and fixed["days"] in (2, 3, 4) and fixed["days"] not in {x["days"] for x in templates}:
                templates.append(fixed)
    except (GeminiError, ValueError) as e:
        report.append(f"- Lịch trình: lỗi Gemini ({str(e)[:120]})")
    if new_dest and {x["days"] for x in templates} != {2, 3, 4}:
        report.append("- Bỏ qua: không lập được đủ lịch trình 2, 3, 4 ngày")
        return None

    todos = []
    if new_dest:
        try:
            data = json.loads(gemini.ask(SYSTEM, (
                f"Gợi ý 3-4 việc cần chuẩn bị riêng cho chuyến đi {dest['name']} (thời tiết, đồ mang theo, đặt chỗ, giấy tờ). "
                "Mỗi việc dưới 60 ký tự."), schema=shape.TODOS_SCHEMA, temperature=0.3).text)
            todos = [{"group": t["group"], "title": " ".join(t["title"].split())}
                     for t in data.get("todos") or []
                     if t.get("group") in config.TODO_GROUPS and 0 < len(t.get("title", "")) <= 80][:4]
        except (GeminiError, ValueError):
            pass
        if len(todos) < 2:
            todos = [{"group": "luggage", "title": "Mang áo khoác và giày đi bộ"},
                     {"group": "booking", "title": f"Đặt chỗ ở {dest['name']} trước"}]

    for t in config.TYPES:
        report.append(f"- {t}: {sum(1 for p in places if p['type'] == t)} nơi tìm được")
    for line in dropped:
        report.append(f"- Không xác định được vị trí / bỏ: {line}")
    for pid, (lat, lng) in moved.items():
        report.append(f"- Dời vị trí: {pid} → {lat}, {lng}")
    report.append(f"- Lượt tìm Google: {getattr(gemini, 'searches', 0) - searches_before}")
    return Staged(destination=staged_dest, places=places, templates=templates,
                  prep_todos=todos, moved=moved, report=report)


def build(targets: list[str], *, catalog: Catalog, out_dir: Path, force: bool, run) -> int:
    """Researches each target into out_dir/<id>.json; appends to out_dir/report.md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "report.md"
    for target in targets:
        known = catalog.destination(target)
        sid = known["id"] if known else dest_id_for(target)
        if (out_dir / f"{sid}.json").exists() and not force:
            print(f"{sid}: đã có trong out/, bỏ qua (dùng --force để làm lại)")
            continue
        print(f"{target}: đang tìm…", flush=True)
        try:
            s = run(target)
        except SearchRefused as e:
            print(e)
            return 1
        except (GeminiError, OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            lines = [f"## {target}", f"- Lỗi: {str(e)[:300]}"]
            s = None
        else:
            lines = s.report if s else [f"## {target}", "- Không đủ dữ liệu, không ghi"]
        if s is not None:
            sid = s.destination.get("id") or sid
            (out_dir / f"{sid}.json").write_text(s.to_json(), encoding="utf-8")
            print(f"{sid}: xong, {len(s.places)} nơi")
        else:
            print(f"{target}: bỏ qua")
        with report.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n\n")
    return 0
