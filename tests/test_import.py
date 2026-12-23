import shutil
import tempfile
import unittest
from pathlib import Path

from wander_content import config
from wander_content.catalog_io import load
from wander_content.importer import import_all
from wander_content.merge import Staged

FOOD = {"type": "food", "name": "Quán Mới Toanh", "lat": 11.95, "lng": 108.44, "priceLevel": 1,
        "pricePerPerson": 40000, "hours": "06:00 - 11:00", "rating": 4.5,
        "image": "images/places/pho.jpg", "tiktokQuery": "Quán Mới Toanh Đà Lạt",
        "description": "Mô tả đủ dài cho quán ăn này để qua được kiểm tra độ dài sáu mươi ký tự nhé.",
        "tags": ["ẩm thực"], "outdoor": False}


class ImportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.mock, self.out = root / "mock", root / "out"
        shutil.copytree(config.DATA_DIR, self.mock)
        self.out.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_writes_merged_catalog(self):
        s = Staged(destination={"id": "dalat"}, places=[FOOD])
        (self.out / "dalat.json").write_text(s.to_json(), encoding="utf-8")
        r = import_all(self.mock, self.out, "2026-12-17")
        self.assertTrue(r.ok, r.errors)
        names = [p["name"] for p in load(self.mock).places]
        self.assertIn("Quán Mới Toanh", names)

    def test_import_refuses_on_error_and_leaves_assets(self):
        bad = dict(FOOD, lat=21.0)  # in Hà Nội, far from Đà Lạt
        (self.out / "dalat.json").write_text(Staged(destination={"id": "dalat"}, places=[bad]).to_json(),
                                             encoding="utf-8")
        before = (self.mock / "places.json").read_text(encoding="utf-8")
        r = import_all(self.mock, self.out, "2026-12-17")
        self.assertFalse(r.ok)
        self.assertEqual((self.mock / "places.json").read_text(encoding="utf-8"), before)

    def test_check_only_never_writes(self):
        s = Staged(destination={"id": "dalat"}, places=[FOOD])
        (self.out / "dalat.json").write_text(s.to_json(), encoding="utf-8")
        before = (self.mock / "places.json").read_text(encoding="utf-8")
        r = import_all(self.mock, self.out, "2026-12-17", write=False)
        self.assertTrue(r.ok, r.errors)
        self.assertEqual((self.mock / "places.json").read_text(encoding="utf-8"), before)

    def test_staged_trends_applied(self):
        import json
        t = load(self.mock).trends
        trends = {**t, "months": {str(m): dict(t) for m in range(1, 13)}}
        (self.out / "trends.json").write_text(json.dumps(trends, ensure_ascii=False), encoding="utf-8")
        r = import_all(self.mock, self.out, "2026-12-17")
        self.assertTrue(r.ok, r.errors)
        self.assertEqual(len(load(self.mock).trends["months"]), 12)


if __name__ == "__main__":
    unittest.main()
