import json
import unittest

from wander_content import config, shape
from wander_content.catalog_io import load
from wander_content.gemini import Answer
from wander_content.trends import build_trends, month_trends

BASE = load(config.MOCK_DIR)


class FakeGemini:
    searches = 0

    def __init__(self):
        self.prompts = []

    def ask(self, system, prompt, *, search=False, schema=None, temperature=0.3, timeout=90):
        self.prompts.append(prompt)
        if schema is None:
            return Answer("ghi chú")
        assert schema is shape.MONTH_TRENDS_SCHEMA
        return Answer(json.dumps({
            "tiktokKeywords": ["săn mây Đà Lạt", "hoa mai anh đào"],
            "seasonalDestinationIds": ["dalat", "atlantis", "phuquoc"],
            "dishPlaceIds": ["dalat-banh-can-nha-chung", "dalat-ho-xuan-huong", "nope"],
            "sampleTemplateIds": ["dalat-3d", "fake-9d"],
            "reasons": [{"id": "dalat", "reason": "Mùa hoa dã quỳ"}, {"id": "atlantis", "reason": "x"}],
        }))


class TrendsTest(unittest.TestCase):
    def test_month_trends_drops_unknown_ids(self):
        t = month_trends(12, BASE, FakeGemini())
        self.assertNotIn("atlantis", t["seasonalDestinationIds"])
        self.assertIn("dalat", t["seasonalDestinationIds"])
        self.assertNotIn("dalat-ho-xuan-huong", t["dishPlaceIds"])  # a sight, not food
        self.assertNotIn("fake-9d", t["sampleTemplateIds"])
        self.assertEqual(t["reasons"], {"dalat": "Mùa hoa dã quỳ"})

    def test_month_trends_fills_minimums(self):
        t = month_trends(12, BASE, FakeGemini())
        self.assertGreaterEqual(len(t["seasonalDestinationIds"]), 3)
        self.assertGreaterEqual(len(t["dishPlaceIds"]), 4)
        self.assertGreaterEqual(len(t["sampleTemplateIds"]), 3)
        foods = {p["id"] for p in BASE.places if p["type"] == "food"}
        self.assertTrue(set(t["dishPlaceIds"]) <= foods)

    def test_prompt_names_the_month(self):
        g = FakeGemini()
        month_trends(7, BASE, g)
        self.assertIn("tháng 7", g.prompts[0])

    def test_trends_file_has_12_months(self):
        t = build_trends(BASE, FakeGemini(), now_month=12)
        self.assertEqual(sorted(t["months"], key=int), [str(m) for m in range(1, 13)])
        self.assertEqual(t["seasonalDestinationIds"], t["months"]["12"]["seasonalDestinationIds"])
        self.assertIn("generatedAt", t)


if __name__ == "__main__":
    unittest.main()
