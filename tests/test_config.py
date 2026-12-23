import json
import tempfile
import unittest
from pathlib import Path

from wander_content import config


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.empty = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_keys_from_environment(self):
        k = config.load_keys({"GEMINI_API_KEY": "g", "MAPTILER_KEY": "m"}, tool_root=self.empty)
        self.assertEqual((k.gemini, k.maptiler), ("g", "m"))

    def test_env_json_beside_tool_fills_missing(self):
        (self.empty / "env.json").write_text(json.dumps({"GEMINI_API_KEY": "x"}))
        self.assertEqual(config.load_keys({}, tool_root=self.empty).gemini, "x")

    def test_old_tool_key_name_still_read(self):
        (self.empty / "env.json").write_text(json.dumps({"GEMINI_TOOL_KEY": "old"}))
        self.assertEqual(config.load_keys({}, tool_root=self.empty).gemini, "old")

    def test_environment_wins_over_env_json(self):
        (self.empty / "env.json").write_text(json.dumps({"GEMINI_API_KEY": "x"}))
        self.assertEqual(config.load_keys({"GEMINI_API_KEY": "g"}, tool_root=self.empty).gemini, "g")

    def test_keys_missing_are_empty(self):
        k = config.load_keys({}, tool_root=self.empty)
        self.assertEqual((k.gemini, k.maptiler), ("", ""))

    def test_bundled_images_reads_list(self):
        self.assertIn("images/places/pho.jpg", config.bundled_images())

    def test_data_dir_is_in_the_tool(self):
        self.assertEqual(config.DATA_DIR, config.TOOL_ROOT / "data")
        self.assertTrue((config.DATA_DIR / "destinations.json").exists())


if __name__ == "__main__":
    unittest.main()
