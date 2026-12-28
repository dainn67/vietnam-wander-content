import json
import tempfile
import unittest
from pathlib import Path

from tests.photo_free import base
from wander_content.commons import Candidate, search
from wander_content.photos import fill, pick

BASE = base()


def cand(w, h, lic="CC BY 4.0", src="https://commons.wikimedia.org/wiki/File:A.jpg", title="A"):
    return Candidate(title=title, thumb_url="https://upload.wikimedia.org/a.jpg", width=w, height=h,
                     thumb_width=800, thumb_height=round(800 * h / w), author="Ana", license=lic,
                     license_url="https://creativecommons.org/licenses/by/4.0", source=src)


ANSWER = {"query": {"pages": {
    "2": {"title": "File:Hồ Xuân Hương.jpg", "index": 2, "imageinfo": [{
        "width": 4000, "height": 3000, "mime": "image/jpeg",
        "thumburl": "https://upload.wikimedia.org/t/800px-Ho.jpg", "thumbwidth": 800, "thumbheight": 600,
        "descriptionurl": "https://commons.wikimedia.org/wiki/File:H%E1%BB%93.jpg",
        "extmetadata": {"Artist": {"value": "<a href='//x'>Jakub &amp; Hałun</a>"},
                        "LicenseShortName": {"value": "CC BY-SA 4.0"},
                        "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"}}}]},
    "1": {"title": "File:Map.svg", "index": 1, "imageinfo": [{
        "width": 900, "height": 600, "mime": "image/svg+xml", "thumburl": "x", "thumbwidth": 800,
        "thumbheight": 533, "descriptionurl": "y", "extmetadata": {}}]},
}}}


class CommonsTest(unittest.TestCase):
    def test_search_parses_commons_answer(self):
        asked = []
        got = search("Hồ Xuân Hương Đà Lạt", 800, http=lambda url: (asked.append(url), ANSWER)[1])
        self.assertEqual(len(got), 1)  # the SVG is skipped
        c = got[0]
        self.assertEqual(c.author, "Jakub & Hałun")
        self.assertEqual(c.license, "CC BY-SA 4.0")
        self.assertEqual((c.width, c.height, c.thumb_width, c.thumb_height), (4000, 3000, 800, 600))
        self.assertEqual(c.title, "Hồ Xuân Hương")
        self.assertIn("iiurlwidth=800", asked[0])

    def test_search_error_is_not_no_photo(self):
        busy = {"error": {"code": "cirrussearch-too-busy-error"}}
        with self.assertRaisesRegex(RuntimeError, "too-busy"):
            search("Tràng An", 800, http=lambda url: busy)

    def test_author_without_link(self):
        page = json.loads(json.dumps(ANSWER))
        page["query"]["pages"]["2"]["imageinfo"][0]["extmetadata"]["Artist"]["value"] = "https://flickr.com/x/ Ana"
        self.assertEqual(search("x", 800, http=lambda url: page)[0].author, "Ana")

    def test_pick_prefers_landscape_wide_allowed(self):
        cs = [cand(1200, 1600), cand(700, 500), cand(1600, 1000, lic="CC BY-NC 2.0"),
              cand(1400, 900, src="https://commons.wikimedia.org/wiki/File:Good.jpg")]
        self.assertTrue(pick(cs).source.endswith("Good.jpg"))
        self.assertIsNone(pick(cs[:3]))


class SetClearTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.c = BASE.copy()

    def tearDown(self):
        self.tmp.cleanup()

    def test_file_info_reads_one_file(self):
        from wander_content.commons import file_info
        asked = []
        c = file_info("File:Hồ Xuân Hương.jpg", 960, http=lambda url: (asked.append(url), ANSWER)[1])
        self.assertEqual(c.license, "CC BY-SA 4.0")
        self.assertIn("titles=File", asked[0])

    def test_set_photo_on_a_record(self):
        from wander_content.photos import set_photo
        line = set_photo(self.c, self.data, "dalat", cand(1600, 1000), download=lambda u: b"\xff\xd8x")
        pid = self.c.destination("dalat")["photo"]
        self.assertIn(pid, self.c.photos)
        self.assertIn("dalat", line)

    def test_set_photo_refuses_nc(self):
        from wander_content.photos import set_photo
        with self.assertRaises(ValueError):
            set_photo(self.c, self.data, "dalat", cand(1600, 1000, lic="CC BY-NC 4.0"), download=lambda u: b"\xff\xd8x")

    def test_set_photo_unknown_record(self):
        from wander_content.photos import set_photo
        with self.assertRaises(KeyError):
            set_photo(self.c, self.data, "nowhere", cand(1600, 1000), download=lambda u: b"\xff\xd8x")

    def test_clear_removes_reference_and_unused_photo(self):
        from wander_content.photos import clear_photo, set_photo
        set_photo(self.c, self.data, "dalat", cand(1600, 1000), download=lambda u: b"\xff\xd8x")
        pid = self.c.destination("dalat")["photo"]
        clear_photo(self.c, self.data, "dalat")
        self.assertNotIn("photo", self.c.destination("dalat"))
        self.assertNotIn(pid, self.c.photos)
        self.assertFalse((self.data / "photos" / f"{pid}.jpg").exists())


class FillTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.c = BASE.copy()
        self.c.destinations = [d for d in self.c.destinations if d["id"] == "dalat"]
        self.c.places = [p for p in self.c.places if p["destinationId"] == "dalat"][:3]

    def tearDown(self):
        self.tmp.cleanup()

    def run_fill(self, find, limit=60):
        return fill(self.c, self.data, find=find, download=lambda url: b"\xff\xd8fake", limit=limit,
                    sleep=lambda s: None)

    def test_fill_sets_photo_and_credit(self):
        self.run_fill(lambda q, w: [cand(1600, 1000)])
        d = self.c.destinations[0]
        self.assertRegex(d["photo"], r"^dalat-[0-9a-f]{8}$")
        entry = self.c.photos[d["photo"]]
        self.assertEqual(entry["path"], f"photos/{d['photo']}.jpg")
        self.assertEqual(entry["license"], "CC BY 4.0")
        self.assertEqual((entry["width"], entry["height"]), (800, 500))
        self.assertTrue((self.data / entry["path"]).is_file())
        for k in ("title", "author", "licenseUrl", "source"):
            self.assertTrue(entry[k])

    def test_destination_cover_is_wider(self):
        widths = []
        self.run_fill(lambda q, w: (widths.append(w), [])[1])
        self.assertEqual(widths[0], 960)
        self.assertTrue(all(w == 800 for w in widths[1:]))

    def test_fill_never_reuses_id(self):
        first = cand(1600, 1000)
        self.run_fill(lambda q, w: [first], limit=1)
        pid = self.c.destinations[0]["photo"]
        # Same id taken by a different picture: the new one gets its own id.
        self.c.photos[pid]["source"] = "https://commons.wikimedia.org/wiki/File:Other.jpg"
        del self.c.destinations[0]["photo"]
        self.run_fill(lambda q, w: [first], limit=1)
        self.assertNotEqual(self.c.destinations[0]["photo"], pid)

    def test_no_candidate_keeps_bundled_image(self):
        report = self.run_fill(lambda q, w: [])
        self.assertNotIn("photo", self.c.destinations[0])
        self.assertTrue(any("không có ảnh" in line for line in report))

    def test_skips_records_with_photo_and_respects_limit(self):
        self.c.destinations[0]["photo"] = "kept"
        asked = []
        self.run_fill(lambda q, w: (asked.append(q), [])[1], limit=1)
        self.assertEqual(len(asked), 1)
        self.assertNotIn("Đà Lạt Việt Nam", asked)

    def test_non_jpeg_download_is_skipped(self):
        fill(self.c, self.data, find=lambda q, w: [cand(1600, 1000)], download=lambda url: b"<html>",
             limit=1, sleep=lambda s: None)
        self.assertNotIn("photo", self.c.destinations[0])
        self.assertEqual(self.c.photos, {})


if __name__ == "__main__":
    unittest.main()
