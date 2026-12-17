import json
import tempfile
import unittest
from pathlib import Path

from wander_content import config
from wander_content.catalog_io import load, save, haversine_km


class CatalogIoTest(unittest.TestCase):
    def test_round_trip(self):
        c = load(config.MOCK_DIR)
        self.assertGreaterEqual(len(c.destinations), 12)
        with tempfile.TemporaryDirectory() as d:
            save(c, Path(d))
            again = load(Path(d))
            self.assertEqual(again, c)
            text = (Path(d) / "places.json").read_text(encoding="utf-8")
            self.assertIn("Bánh căn", text)
            self.assertTrue(text.startswith('[\n {'))

    def test_haversine(self):
        km = haversine_km(21.0287, 105.8524, 21.0243, 105.8577)
        self.assertAlmostEqual(km, 0.73, delta=0.2)

    def test_keys_prefer_tool_env(self):
        with tempfile.TemporaryDirectory() as d:
            app, tool = Path(d) / "app", Path(d) / "tool"
            app.mkdir(); tool.mkdir()
            (app / "env.json").write_text(json.dumps({"GEMINI_API_KEY": "app", "MAPTILER_KEY": "mt"}))
            self.assertEqual(config.load_keys(app, tool).gemini, "app")
            (tool / "env.json").write_text(json.dumps({"GEMINI_TOOL_KEY": "tool"}))
            keys = config.load_keys(app, tool)
            self.assertEqual((keys.gemini, keys.maptiler), ("tool", "mt"))

    def test_keys_missing_are_empty(self):
        with tempfile.TemporaryDirectory() as d:
            keys = config.load_keys(Path(d), Path(d))
            self.assertEqual((keys.gemini, keys.maptiler), ("", ""))


if __name__ == "__main__":
    unittest.main()
