import hashlib
import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

import content
from wander_content import config
from wander_content.catalog_io import load, save
from wander_content.publish import diff, next_version, publish

DAY = date(2027, 1, 25)


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.data, self.public = root / "data", root / "public"
        shutil.copytree(config.DATA_DIR, self.data, ignore=shutil.ignore_patterns("photos"))
        (self.data / "photos.json").write_text("{}")
        (self.data / "published_ids.txt").write_text("")

    def tearDown(self):
        self.tmp.cleanup()

    def v1(self, name=""):
        return self.public / "v1" / name

    def manifest(self):
        return json.loads(self.v1("manifest.json").read_text())

    def test_next_version(self):
        self.assertEqual(next_version(DAY, []), "2027-01-a")
        self.assertEqual(next_version(DAY, ["2027-01-a"]), "2027-01-b")
        self.assertEqual(next_version(DAY, ["2026-12-c", "2027-01-a", "2027-01-b"]), "2027-01-c")

    def test_next_version_follows_highest_letter(self):
        # After pruning, a and b are gone; the next one still sorts last.
        self.assertEqual(next_version(DAY, ["2027-01-c", "2027-01-d", "2027-01-e"]), "2027-01-f")

    def test_next_version_refuses_when_not_newer(self):
        with self.assertRaises(ValueError):
            next_version(date(2026, 12, 1), ["2027-01-a"])

    def test_fifth_publish_in_a_month_stays_newest(self):
        versions = [publish(self.data, self.public, DAY) for _ in range(5)]
        self.assertEqual(versions, sorted(versions))
        self.assertEqual(len(set(versions)), 5)
        m = self.manifest()
        self.assertEqual(m["version"], versions[-1])
        self.assertTrue(self.v1(m["catalog"]).exists())

    def test_manifest_matches_catalog(self):
        v = publish(self.data, self.public, DAY)
        m = self.manifest()
        f = self.v1(m["catalog"])
        self.assertEqual(v, "2027-01-a")
        self.assertEqual(m["schema"], 1)
        self.assertEqual(m["version"], v)
        self.assertEqual(m["catalog"], f"catalog-{v}.json")
        self.assertEqual(m["sha256"], hashlib.sha256(f.read_bytes()).hexdigest())
        self.assertEqual(m["bytes"], f.stat().st_size)
        self.assertEqual(m["minAppBuild"], 10)
        self.assertTrue(m["publishedAt"].endswith("Z"))

    def test_catalog_keys(self):
        publish(self.data, self.public, DAY)
        j = json.loads(self.v1(self.manifest()["catalog"]).read_text())
        self.assertEqual(set(j), {"destinations", "places", "templates", "weather", "trends",
                                  "prep_todos", "photos"})
        self.assertEqual(j["destinations"], load(self.data).destinations)

    def test_keeps_three_catalogs(self):
        for _ in range(4):
            publish(self.data, self.public, DAY)
        files = sorted(p.name for p in self.v1().glob("catalog-*.json"))
        self.assertEqual(files, ["catalog-2027-01-b.json", "catalog-2027-01-c.json", "catalog-2027-01-d.json"])
        self.assertEqual(self.manifest()["version"], "2027-01-d")

    def test_published_ids_appended(self):
        publish(self.data, self.public, DAY)
        ids = set((self.data / "published_ids.txt").read_text().split())
        c = load(self.data)
        self.assertEqual(ids, {d["id"] for d in c.destinations} | {p["id"] for p in c.places})

    def test_photos_copied_and_unused_pruned(self):
        c = load(self.data)
        (self.data / "photos").mkdir()
        for pid in ("a1", "b1"):
            (self.data / "photos" / f"{pid}.jpg").write_bytes(b"\xff\xd8" + pid.encode())
            c.photos[pid] = {"path": f"photos/{pid}.jpg", "width": 800, "height": 600, "title": pid,
                             "author": "x", "license": "CC0", "licenseUrl": "", "source": "s"}
        c.destinations[0]["photo"], c.destinations[1]["photo"] = "a1", "b1"
        save(c, self.data)
        publish(self.data, self.public, DAY)
        self.assertTrue(self.v1("photos/a1.jpg").is_file())
        # b1 dropped; after three more versions no kept catalog uses it.
        del c.destinations[1]["photo"]
        del c.photos["b1"]
        save(c, self.data)
        for _ in range(3):
            publish(self.data, self.public, DAY)
        self.assertFalse(self.v1("photos/b1.jpg").exists())
        self.assertTrue(self.v1("photos/a1.jpg").exists())

    def test_publish_refuses_when_check_fails(self):
        c = load(self.data)
        c.places[0]["lat"] = 50.0  # outside Vietnam
        save(c, self.data)
        code = content.main(["publish", "--data", str(self.data), "--public", str(self.public)])
        self.assertEqual(code, 1)
        self.assertFalse(self.public.exists())

    def test_publish_command_writes_bundle(self):
        code = content.main(["publish", "--data", str(self.data), "--public", str(self.public)])
        self.assertEqual(code, 0)
        self.assertTrue(self.v1("manifest.json").is_file())

    def test_diff_lists_new_changed_removed(self):
        self.assertTrue(any("chưa xuất bản" in line.lower() for line in diff(self.data, self.public)))
        publish(self.data, self.public, DAY)
        self.assertEqual(diff(self.data, self.public), ["Không có gì mới so với bản đã xuất bản."])
        c = load(self.data)
        gone = c.places.pop(0)
        c.places[0]["name"] = "Tên mới"
        new = dict(c.places[1], id="dalat-moi-toanh", name="Quán Mới Toanh")
        c.places.append(new)
        c.trends.setdefault("months", {})["1"] = {"tiktokKeywords": ["x"]}
        save(c, self.data)
        text = "\n".join(diff(self.data, self.public))
        self.assertIn("dalat-moi-toanh", text)
        self.assertIn(c.places[0]["id"], text)
        self.assertIn(gone["id"], text)
        self.assertIn("tháng 1", text)


if __name__ == "__main__":
    unittest.main()
