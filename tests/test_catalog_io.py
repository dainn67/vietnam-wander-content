import tempfile
import unittest
from pathlib import Path

from wander_content import config
from wander_content.catalog_io import load, save, haversine_km


class CatalogIoTest(unittest.TestCase):
    def test_round_trip(self):
        c = load(config.DATA_DIR)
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


if __name__ == "__main__":
    unittest.main()
