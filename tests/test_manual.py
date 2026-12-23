import json
import tempfile
import unittest
from pathlib import Path

from wander_content import config
from wander_content.catalog_io import load
from wander_content.geocode import Hit
from wander_content.manual import stage_research

BASE = load(config.DATA_DIR)
# The research below adds Pù Luông as new; the real catalog has it since
# December 2026, so it is taken out here.
BASE.destinations = [d for d in BASE.destinations if d["id"] != "puluong"]
BASE.places = [p for p in BASE.places if p.get("destinationId") != "puluong"]
DESC = "Một nơi có thật ở Pù Luông, được nhiều bạn trẻ ghé khi trekking qua các bản và ruộng bậc thang."


def place(name, kind="food", pin=None, outdoor=False):
    p = {"type": kind, "name": name, "pricePerPerson": 50000, "hours": "07:00 - 21:00",
         "description": DESC, "tags": ["chill"], "outdoor": outdoor, "photo": "pho",
         "sources": ["https://www.openstreetmap.org"]}
    if pin:
        p["pin"] = pin
    return p


class FakePinner:
    def __init__(self):
        self.asked = []

    def pin(self, name, address, dest, kind="sight", strict=False):
        self.asked.append(name)
        if "Không Có" in name:
            return None
        if name == "Pù Luông":
            return Hit(20.42, 105.17, "Xã Pù Luông")
        return Hit(dest["lat"] + 0.001 * len(self.asked), dest["lng"], name)


def research():
    foods = [place(f"Quán {i}") for i in range(4)] + [place("Quán Không Có")]
    return {
        "destination": {"name": "Pù Luông", "province": "Thanh Hóa", "region": "Miền Bắc",
                        "intro": "Khu bảo tồn với bản Thái và ruộng bậc thang.", "bestMonths": [9, 10, 12],
                        "tags": ["núi", "phượt"], "photo": "rice-terrace", "aliases": ["pu luong"],
                        "suggestedDays": 3},
        "places": foods + [
            place("Bản Đôn", "sight", pin={"lat": 20.4451, "lng": 105.1525, "source": "OSM"}, outdoor=True),
            place("Khu bảo tồn", "sight", outdoor=True),
            place("Homestay A", "stay"), place("Homestay B", "stay"),
            place("Bến xe Mỹ Đình", "transport", pin={"lat": 21.0283, "lng": 105.7775}),
            place("Bến xe Giáp Bát", "transport"),
        ],
        "templates": [
            {"days": 2, "dayPlaces": [["Bản Đôn", "Quán 0"], ["Khu bảo tồn", "Quán 1", "Tên lạ"]]},
            {"days": 3, "dayPlaces": [["Quán 0"], ["Quán 1"], ["Quán 2"]]},
            {"days": 4, "dayPlaces": [["Quán 0"], ["Quán 1"], ["Quán 2"], ["Quán 3"]]},
        ],
        "prepTodos": [{"group": "luggage", "title": "Giày trekking bám tốt"},
                      {"group": "booking", "title": "Đặt homestay trước cuối tuần"}],
    }


class ManualTest(unittest.TestCase):
    def test_new_destination_and_given_pins(self):
        pinner = FakePinner()
        s = stage_research(research(), BASE, pinner)
        self.assertEqual(s.destination["id"], "puluong")
        self.assertEqual((s.destination["lat"], s.destination["lng"]), (20.42, 105.17))
        don = next(p for p in s.places if p["name"] == "Bản Đôn")
        self.assertEqual((don["lat"], don["lng"]), (20.4451, 105.1525))
        self.assertNotIn("Bản Đôn", pinner.asked)  # a given pin is not looked up again
        self.assertNotIn("pin", don)
        self.assertEqual(don["sources"], ["https://www.openstreetmap.org"])
        self.assertEqual(len(s.prep_todos), 2)

    def test_unpinned_dropped_and_reported(self):
        s = stage_research(research(), BASE, FakePinner())
        self.assertNotIn("Quán Không Có", [p["name"] for p in s.places])
        self.assertTrue(any("Quán Không Có" in line for line in s.report))

    def test_templates_by_name(self):
        s = stage_research(research(), BASE, FakePinner())
        names = {f"#{i}": p["name"] for i, p in enumerate(s.places)}
        t2 = next(t for t in s.templates if t["days"] == 2)
        self.assertEqual([[names[r] for r in day] for day in t2["dayPlaceIds"]],
                         [["Bản Đôn", "Quán 0"], ["Khu bảo tồn", "Quán 1"]])
        self.assertEqual({t["days"] for t in s.templates}, {2, 3, 4})

    def test_unknown_rating_is_zero(self):
        s = stage_research(research(), BASE, FakePinner())
        self.assertTrue(all(p["rating"] == 0 for p in s.places))

    def test_existing_destination_keeps_its_centre(self):
        data = research()
        data["destination"] = {"name": "Đà Lạt"}
        data["templates"] = []
        data["prepTodos"] = []
        s = stage_research(data, BASE, FakePinner())
        self.assertEqual(s.destination, {"id": "dalat"})


class TrendMonthTest(unittest.TestCase):
    def test_month_added_to_current_trends(self):
        from wander_content.manual import stage_trend_month
        trends = stage_trend_month({"month": 12, "tiktokKeywords": ["săn mây Tà Xùa"],
                                    "seasonalDestinationIds": ["dalat"], "dishPlaceIds": [],
                                    "sampleTemplateIds": [], "reasons": {"dalat": "Mùa dã quỳ"}},
                                   BASE.trends)
        self.assertEqual(trends["months"]["12"]["tiktokKeywords"], ["săn mây Tà Xùa"])
        self.assertEqual(trends["tiktokKeywords"], BASE.trends["tiktokKeywords"])  # fallback unchanged
        self.assertNotIn("month", trends["months"]["12"])


if __name__ == "__main__":
    unittest.main()
