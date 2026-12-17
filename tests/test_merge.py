import unittest

from wander_content import config
from wander_content.catalog_io import load
from wander_content.merge import Staged, merge, dest_id_for

BASE = load(config.MOCK_DIR)
TODAY = "2026-12-17"


def food(name, lat=11.9422, lng=108.4352, rating=4.5, **kw):
    p = {"type": "food", "name": name, "lat": lat, "lng": lng, "priceLevel": 1,
         "pricePerPerson": 40000, "hours": "06:00 - 11:00", "rating": rating,
         "image": "images/places/banh-can.jpg", "tiktokQuery": name + " Đà Lạt",
         "description": "Mô tả đủ dài cho quán ăn này để qua được kiểm tra độ dài sáu mươi ký tự.",
         "tags": ["ẩm thực"], "outdoor": False, "address": "Đà Lạt"}
    p.update(kw)
    return p


def staged_dalat(places, templates=()):
    return Staged(destination={"id": "dalat", "intro": "Mới", "bestMonths": [12, 1], "tags": ["núi"],
                               "aliases": ["dl", "xu ngan hoa"]},
                  places=places, templates=list(templates))


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.c = BASE.copy()

    def by_name(self, c, name):
        return [p for p in c.places if p["name"] == name]

    def test_match_keeps_id_and_name(self):
        s = staged_dalat([food("Quán bánh căn Nhà Chung", rating=4.7)])
        new, changed = merge(self.c, s, TODAY)
        p = next(p for p in new.places if p["id"] == "dalat-banh-can-nha-chung")
        self.assertEqual(p["name"], "Bánh căn Nhà Chung")
        self.assertEqual(p["rating"], 4.7)
        self.assertEqual(p["updatedAt"], TODAY)
        self.assertIn("dalat-banh-can-nha-chung", changed)
        self.assertEqual(len(new.places), len(self.c.places))

    def test_old_pin_far_off_still_matches(self):
        s = staged_dalat([food("Bánh căn Nhà Chung", lat=11.99)])  # ~5 km away
        new, _ = merge(self.c, s, TODAY)
        p = next(p for p in new.places if p["id"] == "dalat-banh-can-nha-chung")
        self.assertEqual(p["lat"], 11.99)

    def test_match_needs_same_type(self):
        s = staged_dalat([food("Bánh căn Nhà Chung", type="sight", outdoor=True)])
        new, _ = merge(self.c, s, TODAY)
        self.assertEqual(len(new.places), len(self.c.places) + 1)

    def test_new_id_slug_and_clash(self):
        self.c.places.append({**food("x"), "id": "dalat-quan-moi", "destinationId": "dalat", "name": "Cửa hàng ABC"})
        s = staged_dalat([food("Quán Mới", lat=11.95)])
        new, changed = merge(self.c, s, TODAY)
        p = self.by_name(new, "Quán Mới")[0]
        self.assertEqual(p["id"], "dalat-quan-moi-2")
        self.assertEqual(p["destinationId"], "dalat")
        self.assertIn("dalat-quan-moi-2", changed)

    def test_unmatched_old_place_kept(self):
        new, _ = merge(self.c, staged_dalat([food("Quán Mới")]), TODAY)
        self.assertTrue(any(p["id"] == "dalat-banh-can-nha-chung" for p in new.places))

    def test_merge_dedupes_near_identical_names(self):
        s = staged_dalat([food("Lẩu gà lá é Tao Ngộ", rating=4.2),
                          food("Quán Lẩu gà lá é Tao Ngộ", rating=4.6)])
        new, _ = merge(self.c, s, TODAY)
        got = [p for p in new.places if "Tao Ngộ" in p["name"]]
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["rating"], 4.6)

    def test_moved_pin_applied(self):
        s = staged_dalat([], ())
        s.moved = {"dalat-banh-can-nha-chung": [11.9430, 108.4360]}
        new, changed = merge(self.c, s, TODAY)
        p = next(p for p in new.places if p["id"] == "dalat-banh-can-nha-chung")
        self.assertEqual((p["lat"], p["lng"]), (11.9430, 108.4360))
        self.assertIn(p["id"], changed)

    def test_existing_destination_keeps_aliases_union(self):
        new, _ = merge(self.c, staged_dalat([]), TODAY)
        d = new.destination("dalat")
        old = self.c.destination("dalat")
        self.assertEqual(d["name"], old["name"])
        self.assertEqual(d["image"], old["image"])
        self.assertEqual(d["aliases"], old["aliases"] + ["xu ngan hoa"])
        self.assertEqual(d["intro"], "Mới")
        self.assertEqual(new.prep_todos["dalat"], self.c.prep_todos["dalat"])

    def test_new_destination_gets_weather_and_todos(self):
        dest = {"name": "Mộc Châu", "region": "Miền Bắc", "lat": 20.85, "lng": 104.63,
                "image": "images/places/tea-hill.jpg", "intro": "Cao nguyên chè.",
                "bestMonths": [11, 12], "tags": ["núi"], "aliases": ["moc chau"]}
        s = Staged(destination=dest, places=[], templates=[],
                   prep_todos=[{"group": "luggage", "title": "Áo ấm"}, {"group": "other", "title": "Tiền mặt"}])
        new, changed = merge(self.c, s, TODAY)
        self.assertEqual(dest_id_for("Mộc Châu"), "mocchau")
        d = new.destination("mocchau")
        self.assertIsNotNone(d)
        self.assertIn("mocchau", changed)
        # Closest-latitude northern destination is Ninh Bình (20.25) / Hà Nội (21.03).
        self.assertEqual(len(new.weather["mocchau"]), 7)
        self.assertEqual(len(new.prep_todos["mocchau"]), 2)

    def test_template_refs_resolved(self):
        s = staged_dalat([food("Quán Mới", lat=11.95), food("Quán Hai", lat=11.951)],
                         [{"days": 2, "dayPlaceIds": [["#0", "dalat-ho-xuan-huong"], ["#1"]]}])
        new, changed = merge(self.c, s, TODAY)
        t = next(t for t in new.templates if t["id"] == "dalat-2d")
        self.assertEqual(t["destinationId"], "dalat")
        self.assertEqual(t["dayPlaceIds"], [["dalat-quan-moi", "dalat-ho-xuan-huong"], ["dalat-quan-hai"]])
        self.assertEqual(sum(1 for t in new.templates if t["id"] == "dalat-2d"), 1)
        self.assertIn("dalat-2d", changed)

    def test_template_ref_to_deduped_place_follows_winner(self):
        s = staged_dalat([food("Lẩu Tao Ngộ", rating=4.2), food("Quán Lẩu Tao Ngộ", rating=4.6)],
                         [{"days": 2, "dayPlaceIds": [["#0"], ["#1"]]}])
        new, _ = merge(self.c, s, TODAY)
        t = next(t for t in new.templates if t["id"] == "dalat-2d")
        winner = next(p["id"] for p in new.places if "Tao Ngộ" in p["name"])
        self.assertEqual(t["dayPlaceIds"], [[winner], []])  # the repeat is dropped

    def test_station_does_not_take_over_cable_car(self):
        c = BASE.copy()
        nt = c.destination("nhatrang")
        ga = {**food("Ga Nha Trang", lat=12.2481, lng=109.1848), "type": "transport",
              "tiktokQuery": "Ga Nha Trang"}
        s = Staged(destination={"id": "nhatrang"}, places=[ga])
        new, _ = merge(c, s, TODAY)
        cable = next(p for p in new.places if p["id"] == "nhatrang-cap-treo-vinpearl")
        old_cable = next(p for p in c.places if p["id"] == "nhatrang-cap-treo-vinpearl")
        self.assertEqual((cable["lat"], cable["lng"]), (old_cable["lat"], old_cable["lng"]))
        station = next(p for p in new.places if p["id"] == "nhatrang-ga-nha-trang")
        self.assertEqual(station["lat"], 12.2481)

    def test_template_repeat_after_resolving_is_removed(self):
        s = staged_dalat([food("Bánh căn Nhà Chung"), food("Quán Hai", lat=11.951)],
                         [{"days": 2, "dayPlaceIds": [["#0", "dalat-ho-xuan-huong"], ["dalat-banh-can-nha-chung", "#1"]]}])
        new, _ = merge(self.c, s, TODAY)
        t = next(t for t in new.templates if t["id"] == "dalat-2d")
        flat = [i for day in t["dayPlaceIds"] for i in day]
        self.assertEqual(len(flat), len(set(flat)))
        self.assertEqual(t["dayPlaceIds"][1], ["dalat-quan-hai"])

    def test_staged_round_trip(self):
        s = staged_dalat([food("Quán Mới")])
        s.report = ["a"]
        self.assertEqual(Staged.from_json(s.to_json()), s)


if __name__ == "__main__":
    unittest.main()
