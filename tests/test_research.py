import json
import tempfile
import unittest
from pathlib import Path

from wander_content import config, shape
from wander_content.catalog_io import load
from wander_content.gemini import Answer, SearchRefused
from wander_content.geocode import Hit
from wander_content.merge import Staged
from wander_content import research
from wander_content.research import fix_template, fit_description

BASE = load(config.MOCK_DIR)
DALAT = BASE.destination("dalat")


def raw_place(name, i, outdoor=False):
    return {"name": name, "address": f"{i} Đường A", "pricePerPerson": 50000, "priceLevel": 2,
            "hours": "07:00 - 21:00", "rating": 4.4, "outdoor": outdoor, "photo": "pho",
            "description": "Một nơi thật ở Đà Lạt, được nhiều người địa phương giới thiệu và quay lại nhiều lần.",
            "tags": ["chill"]}


class FakeGemini:
    def __init__(self, refuse=False, empty_group=None):
        self.calls = []
        self.refuse, self.empty_group = refuse, empty_group
        self.searches = 0

    def ask(self, system, prompt, *, search=False, schema=None, temperature=0.3, timeout=90):
        self.calls.append((prompt, search, schema))
        if search and self.refuse:
            raise SearchRefused("billing")
        if schema is None:
            return Answer("Ghi chú nghiên cứu", ["https://nguon.vn"], 2)
        if schema is shape.DESTINATION_SCHEMA:
            return Answer(json.dumps({"found": True, "name": "Mộc Châu", "province": "Sơn La", "region": "Miền Bắc",
                                      "intro": "Cao nguyên chè xanh.", "bestMonths": [11, 12, 1],
                                      "tags": ["núi", "chill"], "photo": "tea-hill", "island": False,
                                      "suggestedDays": 2, "aliases": ["moc chau"]}))
        if schema is shape.PLACE_SCHEMA:
            group = next(g for g in config.TYPES if f"[{g}]" in prompt)
            if group == self.empty_group:
                return Answer(json.dumps({"places": []}))
            names = {"food": ["Quán Ăn Một", "Quán Ăn Hai", "Quán Ăn Ba", "Quán Ăn Bốn", "Quán Không Có Thật"],
                     "sight": ["Đồi Chè Một", "Thác Hai"], "stay": ["Khách Sạn Một", "Nhà Nghỉ Hai"],
                     "transport": ["Bến Xe Một", "Ga Hai"]}[group]
            return Answer(json.dumps({"places": [raw_place(n, i, outdoor=(group == "sight"))
                                                 for i, n in enumerate(names)]}))
        if schema is shape.TEMPLATES_SCHEMA:
            return Answer(json.dumps({"templates": [
                {"days": d, "dayPlaceIds": [[f"#{i}"] for i in range(d)]} for d in (2, 3, 4)]}))
        if schema is shape.TODOS_SCHEMA:
            return Answer(json.dumps({"todos": [{"group": "luggage", "title": "Áo ấm"},
                                                {"group": "other", "title": "Tiền mặt"}]}))
        raise AssertionError(schema)


class FakePinner:
    """Pins every place near the destination except names containing "Không Có Thật"."""

    def __init__(self, move_old=False):
        self.n, self.move_old = 0, move_old

    def pin(self, name, address, dest, kind="sight", strict=False):
        if "Không Có Thật" in name:
            return None
        if name == "Mộc Châu":
            return Hit(20.85, 104.63, "Mộc Châu, Sơn La")
        self.n += 1
        if name == "Bánh căn Nhà Chung" and self.move_old:
            return Hit(11.9365, 108.4385, name)
        if dest["id"] == "dalat" and not name.startswith(("Quán Ăn", "Đồi", "Thác", "Khách", "Nhà Nghỉ", "Bến", "Ga Hai")):
            old = next((p for p in BASE.places if p["name"] == name), None)
            if old:
                return Hit(old["lat"], old["lng"], name)
        return Hit(dest["lat"] + self.n * 0.001, dest["lng"], name)


class ResearchTest(unittest.TestCase):
    def test_research_existing_destination_stages_places_and_templates(self):
        s = research.research("dalat", BASE, FakeGemini(), FakePinner())
        self.assertEqual(s.destination["id"], "dalat")
        names = [p["name"] for p in s.places]
        self.assertIn("Quán Ăn Một", names)
        self.assertEqual({t["days"] for t in s.templates}, {2, 3, 4})
        self.assertTrue(all(p["sources"] == ["https://nguon.vn"] for p in s.places))
        self.assertEqual(s.prep_todos, [])  # existing destinations keep theirs

    def test_unpinned_place_dropped_and_reported(self):
        s = research.research("dalat", BASE, FakeGemini(), FakePinner())
        self.assertNotIn("Quán Không Có Thật", [p["name"] for p in s.places])
        self.assertTrue(any("Quán Không Có Thật" in line for line in s.report))

    def test_old_pin_moved_when_far_off(self):
        s = research.research("dalat", BASE, FakeGemini(), FakePinner(move_old=True))
        self.assertIn("dalat-banh-can-nha-chung", s.moved)

    def test_two_places_on_one_pin_keeps_first(self):
        class SamePin(FakePinner):
            def pin(self, name, address, dest, kind="sight", strict=False):
                if name in ("Khách Sạn Một", "Nhà Nghỉ Hai"):
                    return Hit(11.95, 108.45, name)
                return super().pin(name, address, dest, kind, strict)

        s = research.research("dalat", BASE, FakeGemini(), SamePin())
        names = [p["name"] for p in s.places]
        self.assertIn("Khách Sạn Một", names)
        self.assertNotIn("Nhà Nghỉ Hai", names)
        self.assertTrue(any("Nhà Nghỉ Hai" in line and "trùng vị trí" in line for line in s.report))

    def test_old_pin_move_is_strict_and_near(self):
        seen = []

        class Spy(FakePinner):
            def pin(self, name, address, dest, kind="sight", strict=False):
                if name == "Bánh căn Nhà Chung":
                    seen.append(strict)
                    return Hit(11.99, 108.60, name)  # ~16 km away: too far to trust
                return super().pin(name, address, dest, kind, strict)

        s = research.research("dalat", BASE, FakeGemini(), Spy())
        self.assertEqual(seen, [True])
        self.assertNotIn("dalat-banh-can-nha-chung", s.moved)

    def test_new_destination(self):
        s = research.research("Mộc Châu", BASE, FakeGemini(), FakePinner())
        d = s.destination
        self.assertEqual((d["id"], d["lat"], d["lng"]), ("mocchau", 20.85, 104.63))
        self.assertEqual(d["image"], "images/places/tea-hill.jpg")
        self.assertEqual(len(s.prep_todos), 2)

    def test_no_search_mode_never_searches(self):
        g = FakeGemini(refuse=True)
        s = research.research("dalat", BASE, g, FakePinner(), search=False)
        self.assertIsNotNone(s)
        self.assertFalse(any(call[1] for call in g.calls))
        self.assertTrue(any("không dùng Google Search" in line for line in s.report))

    def test_build_skips_destination_without_pins(self):
        s = research.research("Mộc Châu", BASE, FakeGemini(empty_group="transport"), FakePinner())
        self.assertIsNone(s)

    def test_search_refused_propagates(self):
        with self.assertRaises(SearchRefused):
            research.research("dalat", BASE, FakeGemini(refuse=True), FakePinner())


class BuildTest(unittest.TestCase):
    def test_build_all_skips_staged(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "dalat.json").write_text(Staged(destination={"id": "dalat"}).to_json(), encoding="utf-8")
            done = []
            research.build(["dalat", "hue"], catalog=BASE, out_dir=out, force=False,
                           run=lambda t: done.append(t) or Staged(destination={"id": t}))
            self.assertEqual(done, ["hue"])
            self.assertTrue((out / "hue.json").exists())
            self.assertTrue((out / "report.md").exists())

    def test_unexpected_answer_shape_skips_only_that_destination(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)

            def run(t):
                if t == "hue":
                    raise TypeError("'NoneType' object is not subscriptable")
                return Staged(destination={"id": t})

            code = research.build(["hue", "hoian"], catalog=BASE, out_dir=out, force=False, run=run)
            self.assertEqual(code, 0)
            self.assertTrue((out / "hoian.json").exists())
            self.assertIn("Lỗi", (out / "report.md").read_text(encoding="utf-8"))

    def test_build_stops_on_search_refused_without_writing(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)

            def run(t):
                raise SearchRefused("billing")

            code = research.build(["hue"], catalog=BASE, out_dir=out, force=False, run=run)
            self.assertEqual(code, 1)
            self.assertFalse((out / "hue.json").exists())


class HelpersTest(unittest.TestCase):
    def setUp(self):
        self.pool = {"#0": "food", "#1": "food", "#2": "sight", "#3": "sight", "#4": "stay", "old": "sight"}

    def test_fix_template_drops_unknown_stays_and_repeats(self):
        t = fix_template({"days": 2, "dayPlaceIds": [["#0", "#4", "zzz", "#2"], ["#2", "#3"]]}, self.pool)
        self.assertEqual(t["dayPlaceIds"][0], ["#0", "#2"])
        self.assertIn("#3", t["dayPlaceIds"][1])
        self.assertNotIn("#2", t["dayPlaceIds"][1])

    def test_fix_template_adds_food(self):
        t = fix_template({"days": 2, "dayPlaceIds": [["#2"], ["#3"]]}, self.pool)
        for day in t["dayPlaceIds"]:
            self.assertTrue(any(self.pool[r] == "food" for r in day))

    def test_fix_template_wrong_day_count_is_none(self):
        self.assertIsNone(fix_template({"days": 3, "dayPlaceIds": [["#0"]]}, self.pool))

    def test_fit_description(self):
        self.assertIsNone(fit_description("ngắn"))
        long = "Câu một rất dài về nơi này. " * 12
        fitted = fit_description(long)
        self.assertLessEqual(len(fitted), 220)
        self.assertGreaterEqual(len(fitted), 60)
        ok = "x" * 100
        self.assertEqual(fit_description(ok), ok)


if __name__ == "__main__":
    unittest.main()
