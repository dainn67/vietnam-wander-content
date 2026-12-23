import tempfile
import unittest
from pathlib import Path

from wander_content import config
from wander_content.catalog_io import load, save
from wander_content.checker import check
from wander_content.photos import license_name

BASE = load(config.DATA_DIR)


def credit(**over):
    c = {"path": "photos/dalat-x-1.jpg", "width": 800, "height": 600, "title": "Đà Lạt",
         "author": "Jakub Hałun", "license": "CC BY 4.0",
         "licenseUrl": "https://creativecommons.org/licenses/by/4.0", "source": "https://commons.wikimedia.org/wiki/File:X.jpg"}
    c.update(over)
    return c


class PhotosCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        (self.data / "photos").mkdir()
        (self.data / "photos" / "dalat-x-1.jpg").write_bytes(b"\xff\xd8jpeg")
        self.old, self.new = BASE.copy(), BASE.copy()

    def tearDown(self):
        self.tmp.cleanup()

    def errors(self, **kw):
        return check(self.new, self.old, set(), data_dir=self.data, **kw).errors

    def assertError(self, needle, **kw):
        errs = self.errors(**kw)
        self.assertTrue(any(needle in e for e in errs), f"{needle!r} not in {errs}")

    def test_photo_with_credit_passes(self):
        self.new.photos = {"dalat-x-1": credit()}
        self.new.places[0]["photo"] = "dalat-x-1"
        self.assertEqual(self.errors(), [])

    def test_photo_id_must_exist(self):
        self.new.places[0]["photo"] = "nope"
        self.assertError("nope")

    def test_photo_file_must_exist(self):
        self.new.photos = {"gone": credit(path="photos/gone.jpg")}
        self.assertError("gone")

    def test_photo_needs_credit_fields(self):
        c = credit()
        del c["author"]
        self.new.photos = {"dalat-x-1": c}
        self.assertError("author")

    def test_photo_license_allowed(self):
        self.new.photos = {"dalat-x-1": credit(license="CC BY-NC 2.0")}
        self.assertError("license")

    def test_published_id_missing(self):
        self.assertError("dalat-xyz", published_ids={"dalat-xyz"})

    def test_catalog_round_trips_photos(self):
        c = BASE.copy()
        c.photos = {"dalat-x-1": credit()}
        save(c, self.data)
        self.assertEqual(load(self.data).photos, c.photos)

    def test_missing_photos_file_is_empty(self):
        save(BASE.copy(), self.data)
        (self.data / "photos.json").unlink()
        self.assertEqual(load(self.data).photos, {})

    def test_license_names(self):
        self.assertEqual(license_name("CC-BY-SA-4.0"), "CC BY-SA 4.0")
        self.assertEqual(license_name("CC BY 2.0"), "CC BY 2.0")
        self.assertEqual(license_name("cc0"), "CC0")
        self.assertEqual(license_name("CC0 1.0"), "CC0")
        self.assertEqual(license_name("Public domain"), "Public domain")
        self.assertEqual(license_name("CC BY-SA 3.0 IGO"), "CC BY-SA 3.0 IGO")
        self.assertIsNone(license_name("CC BY-NC 2.0"))
        self.assertIsNone(license_name("CC BY-ND 4.0"))
        self.assertIsNone(license_name("CC BY-NC-SA 4.0"))
        self.assertIsNone(license_name("All rights reserved"))
        self.assertIsNone(license_name(""))


if __name__ == "__main__":
    unittest.main()
