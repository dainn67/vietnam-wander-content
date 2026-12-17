"""What Vietnamese travellers go for, month by month (design §5.3)."""
from datetime import datetime, timezone

from . import shape
from .catalog_io import Catalog
from .research import SYSTEM, _ask_json

LIMITS = {"tiktokKeywords": 12, "seasonalDestinationIds": 6, "dishPlaceIds": 8, "sampleTemplateIds": 6}


def month_trends(month: int, c: Catalog, gemini, search: bool = True) -> dict:
    dests = {d["id"]: d for d in c.destinations}
    foods = {p["id"]: p for p in c.places if p["type"] == "food"}
    templates = {t["id"] for t in c.templates}
    listing = "\n".join(
        [f"Điểm đến: {d['id']} = {d['name']} (tháng đẹp: {d.get('bestMonths')})" for d in dests.values()]
        + [f"Món/quán: {p['id']} = {p['name']} ({dests[p['destinationId']]['name']})"
           for p in foods.values() if p["destinationId"] in dests]
        + [f"Lịch trình: {t}" for t in sorted(templates)])
    prompt = (f"Người Việt đi du lịch trong nước vào tháng {month} thường đi đâu, ăn gì, tìm gì trên TikTok? "
              "Nghĩ tới mùa, thời tiết, lễ hội, kỳ nghỉ của tháng đó. Chọn: 6-12 từ khoá TikTok người ta hay gõ, "
              "3-6 điểm đến hợp tháng này, 4-8 món/quán đang được nhắc nhiều, 3-6 lịch trình mẫu, và lý do ngắn "
              "(dưới 120 ký tự) cho mỗi điểm đến. Chỉ dùng mã có trong danh sách:\n" + listing)
    data, _ = _ask_json(gemini, prompt, shape.MONTH_TRENDS_SCHEMA, search, temperature=0.4)

    def keep(key, ok):
        out = []
        for i in data.get(key) or []:
            if isinstance(i, str) and ok(i) and i not in out:
                out.append(i)
        return out[:LIMITS[key]]

    seasonal = keep("seasonalDestinationIds", lambda i: i in dests)
    for d in sorted(dests.values(), key=lambda d: d["id"]):
        if len(seasonal) >= 3:
            break
        if month in d.get("bestMonths", []) and d["id"] not in seasonal:
            seasonal.append(d["id"])
    for d in dests:
        if len(seasonal) >= 3:
            break
        if d not in seasonal:
            seasonal.append(d)

    dishes = keep("dishPlaceIds", lambda i: i in foods)
    extra = sorted((p for p in foods.values() if p["destinationId"] in seasonal and p["id"] not in dishes),
                   key=lambda p: -p.get("rating", 0))
    dishes += [p["id"] for p in extra[:max(0, 4 - len(dishes))]]

    samples = keep("sampleTemplateIds", lambda i: i in templates)
    for d in seasonal:
        if len(samples) >= 3:
            break
        for days in (3, 2, 4):
            if f"{d}-{days}d" in templates and f"{d}-{days}d" not in samples:
                samples.append(f"{d}-{days}d")
                break

    keywords = keep("tiktokKeywords", lambda i: bool(i.strip()))
    reasons = {r["id"]: " ".join(r["reason"].split())[:120]
               for r in data.get("reasons") or []
               if isinstance(r, dict) and r.get("id") in dests and r.get("reason")}
    return {"tiktokKeywords": keywords, "seasonalDestinationIds": seasonal,
            "dishPlaceIds": dishes, "sampleTemplateIds": samples, "reasons": reasons}


def build_trends(c: Catalog, gemini, search: bool = True, now_month: int | None = None) -> dict:
    now_month = now_month or datetime.now().month
    months = {}
    for m in range(1, 13):
        print(f"Xu hướng tháng {m}…", flush=True)
        months[str(m)] = month_trends(m, c, gemini, search)
    current = months[str(now_month)]
    return {
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **{k: current[k] for k in LIMITS},
        "months": months,
    }
