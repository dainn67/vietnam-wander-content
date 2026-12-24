import unittest

from wander_content import config
from wander_content.catalog_io import load
from wander_content.checker import check

BASE = load(config.DATA_DIR)


def place(c, pid):
    return next(p for p in c.places if p["id"] == pid)


class CheckerTest(unittest.TestCase):
    def setUp(self):
        self.old = BASE.copy()
        self.new = BASE.copy()

    def errors(self, changed=frozenset()):
        return check(self.new, self.old, set(changed)).errors

    def assertError(self, needle, changed=frozenset()):
        errs = self.errors(changed)
        self.assertTrue(any(needle in e for e in errs), f"{needle!r} not in {errs}")

    def test_current_data_passes(self):
        r = check(self.new, self.old, set())
        self.assertEqual(r.errors, [])
        self.assertTrue(r.ok)

    def test_missing_old_place_id(self):
        self.new.places.pop(0)
        self.assertError("missing")

    def test_missing_old_destination_id(self):
        self.new.destinations = [d for d in self.new.destinations if d["id"] != "sapa"]
        self.assertError("sapa")

    def test_pin_far_from_destination(self):
        place(self.new, "dalat-banh-can-nha-chung")["lat"] += 1.0
        self.assertError("km")

    def test_transport_may_be_far(self):
        p = next(p for p in self.new.places if p["destinationId"] == "dalat" and p["type"] == "transport")
        p["lat"], p["lng"] = 10.8188, 106.6519  # Tân Sơn Nhất
        self.assertEqual(self.errors(), [])

    def test_pin_outside_vietnam(self):
        p = place(self.new, "dalat-banh-can-nha-chung")
        p["lat"], p["lng"] = 13.75, 100.5  # Bangkok
        self.assertError("Vietnam")

    def test_template_day_without_food(self):
        t = next(t for t in self.new.templates if t["id"] == "dalat-3d")
        foods = {p["id"] for p in self.new.places if p["type"] == "food"}
        t["dayPlaceIds"][0] = [i for i in t["dayPlaceIds"][0] if i not in foods]
        self.assertError("food")

    def test_template_unknown_place(self):
        self.new.templates[0]["dayPlaceIds"][0].append("hanoi-nowhere")
        self.assertError("hanoi-nowhere")

    def test_template_with_stay(self):
        t = next(t for t in self.new.templates if t["id"] == "dalat-3d")
        stay = next(p["id"] for p in self.new.places if p["destinationId"] == "dalat" and p["type"] == "stay")
        t["dayPlaceIds"][0].append(stay)
        self.assertError("stay")

    def test_food_outdoor(self):
        place(self.new, "dalat-banh-can-nha-chung")["outdoor"] = True
        self.assertError("outdoor")

    def test_bad_type(self):
        place(self.new, "dalat-banh-can-nha-chung")["type"] = "shop"
        self.assertError("type")

    def test_missing_field(self):
        del place(self.new, "dalat-banh-can-nha-chung")["hours"]
        self.assertError("hours")

    def test_unknown_photo(self):
        place(self.new, "dalat-banh-can-nha-chung")["image"] = "images/places/nope.jpg"
        self.assertError("image")

    def test_duplicate_within_30m(self):
        p = dict(place(self.new, "dalat-banh-can-nha-chung"))
        p["id"], p["name"] = "dalat-banh-can-nha-chung-2", "Quán bánh căn Nhà Chung"
        self.new.places.append(p)
        self.assertError("duplicate")

    def test_duplicate_id(self):
        self.new.places.append(dict(self.new.places[0]))
        self.assertError("twice")

    def test_ai_prefix(self):
        p = dict(place(self.new, "dalat-banh-can-nha-chung"))
        p["id"], p["name"] = "ai-dalat-x", "Quán Xyz"
        p["lat"] += 0.01
        self.new.places.append(p)
        self.assertError("ai-")

    def test_ai_infix(self):
        p = dict(place(self.new, "dalat-banh-can-nha-chung"))
        p["id"], p["name"] = "dalat-ai-quan-x", "Quán Xyz"
        p["lat"] += 0.01
        self.new.places.append(p)
        self.assertError("-ai-")

    def test_bad_id_chars(self):
        p = dict(place(self.new, "dalat-banh-can-nha-chung"))
        p["id"], p["name"] = "Dalat_X", "Quán Xyz"
        p["lat"] += 0.01
        self.new.places.append(p)
        self.assertError("Dalat_X")

    def test_old_long_description_is_warning(self):
        place(self.new, "dalat-banh-can-nha-chung")["description"] = "x" * 300
        r = check(self.new, self.old, set())
        self.assertTrue(r.ok)
        self.assertTrue(any("description" in w for w in r.warnings))

    def test_changed_long_description_is_error(self):
        place(self.new, "dalat-banh-can-nha-chung")["description"] = "x" * 300
        self.assertError("description", {"dalat-banh-can-nha-chung"})

    def test_best_months_bool_rejected(self):
        self.new.destination("dalat")["bestMonths"] = [True, 12]
        self.assertError("bestMonths")

    def test_rating_out_of_range(self):
        place(self.new, "dalat-banh-can-nha-chung")["rating"] = 6
        self.assertError("rating")

    def test_trend_unknown_id(self):
        self.new.trends["seasonalDestinationIds"].append("atlantis")
        self.assertError("atlantis")

    def test_trend_dish_must_be_food(self):
        sight = next(p["id"] for p in self.new.places if p["type"] == "sight")
        self.new.trends["dishPlaceIds"].append(sight)
        self.assertError(sight)

    def test_month_trends_unknown_id(self):
        self.new.trends["months"] = {"12": {**self.new.trends, "seasonalDestinationIds": ["atlantis"]}}
        self.assertError("atlantis")

    def test_weather_missing_for_destination(self):
        del self.new.weather["dalat"]
        self.assertError("weather")

    def test_prep_todos_count(self):
        self.new.prep_todos["dalat"] = self.new.prep_todos["dalat"][:1]
        self.assertError("to-do")

    def test_too_few_of_a_type(self):
        keep = next(p for p in self.new.places if p["destinationId"] == "hue" and p["type"] == "transport")
        self.new.places = [p for p in self.new.places
                           if not (p["destinationId"] == "hue" and p["type"] == "transport" and p is not keep)]
        self.old = self.new.copy()
        self.assertError("transport")

    def test_price_level_mismatch_is_warning(self):
        p = place(self.new, "dalat-banh-can-nha-chung")
        p["priceLevel"], p["pricePerPerson"] = 4, 30000
        r = check(self.new, self.old, {p["id"]})
        self.assertTrue(r.ok, r.errors)
        self.assertTrue(any("priceLevel" in w for w in r.warnings))


if __name__ == "__main__":
    unittest.main()
