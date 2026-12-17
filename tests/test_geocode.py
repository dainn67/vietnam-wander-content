import json
import unittest
from urllib.parse import unquote

from wander_content.geocode import Hit, MapTiler, Nominatim, Pinner, accept

DALAT = {"id": "dalat", "name": "Đà Lạt", "lat": 11.9404, "lng": 108.4583}


class FakeService:
    def __init__(self, hits):
        self.hits, self.queries = hits, []

    def search(self, query, near):
        self.queries.append(query)
        return list(self.hits)


class AcceptTest(unittest.TestCase):
    def test_accept_near_and_named(self):
        self.assertTrue(accept(Hit(11.9422, 108.4352, "Bánh Căn Nhà Chung, Đà Lạt"), "Bánh căn Nhà Chung", DALAT))

    def test_reject_other_town(self):
        hit = Hit(21.0368, 105.8497, "Chợ Đà Lạt, Hà Nội")
        self.assertFalse(accept(hit, "Chợ Đà Lạt", DALAT))

    def test_reject_no_shared_word(self):
        self.assertFalse(accept(Hit(11.94, 108.44, "Hồ Tuyền Lâm, Đà Lạt"), "Bánh căn Nhà Chung", DALAT))

    def test_destination_words_alone_do_not_match(self):
        # "Chợ Đà Lạt" only shares the town name with any Đà Lạt address.
        self.assertFalse(accept(Hit(11.94, 108.44, "Phường 1, Đà Lạt"), "Chợ Đà Lạt", DALAT))
        self.assertTrue(accept(Hit(11.943, 108.437, "Chợ Đà Lạt, Nguyễn Thị Minh Khai"), "Chợ Đà Lạt", DALAT))

    def test_transport_may_be_far(self):
        hit = Hit(10.8188, 106.6519, "Sân bay Tân Sơn Nhất")
        self.assertFalse(accept(hit, "Sân bay Tân Sơn Nhất", DALAT))
        self.assertTrue(accept(hit, "Sân bay Tân Sơn Nhất", DALAT, kind="transport"))

    def test_reject_outside_vietnam(self):
        self.assertFalse(accept(Hit(13.75, 100.5, "Bánh căn Nhà Chung"), "Bánh căn Nhà Chung", DALAT, kind="transport"))


class StricterMatchTest(unittest.TestCase):
    def test_generic_travel_words_do_not_match(self):
        hit = Hit(11.944, 108.4236, "Ana Mandara Villas Dalat Resort, Lê Lai")
        self.assertFalse(accept(hit, "Dalat Edensee Lake Resort", DALAT))
        self.assertTrue(accept(hit, "Ana Mandara Villas Dalat", DALAT))

    def test_destination_name_joined_does_not_match(self):
        self.assertFalse(accept(Hit(11.94, 108.44, "Dalat Wonder Resort"), "Dalat Palace", DALAT))

    def test_half_of_own_words_needed(self):
        self.assertFalse(accept(Hit(11.94, 108.44, "Quán Hoàng Lan"), "Bánh mì Hoàng Diệu Tâm", DALAT))

    def test_strict_needs_every_word(self):
        self.assertFalse(accept(Hit(11.93, 108.49, "Palace Hotel, Trại Mát"), "Khách sạn Dalat Palace", DALAT, strict=True))
        self.assertTrue(accept(Hit(11.9368, 108.4384, "Dalat Palace Heritage Hotel"), "Khách sạn Dalat Palace", DALAT, strict=True))


class PinnerTest(unittest.TestCase):
    def test_falls_back_to_nominatim(self):
        mt = FakeService([Hit(21.0, 105.8, "Somewhere in Hà Nội")])
        osm = FakeService([Hit(11.9422, 108.4352, "Bánh căn Nhà Chung")])
        hit = Pinner([mt, osm]).pin("Bánh căn Nhà Chung", "1 Nhà Chung", DALAT)
        self.assertEqual((hit.lat, hit.lng), (11.9422, 108.4352))
        self.assertEqual(mt.queries, ["Bánh căn Nhà Chung, 1 Nhà Chung", "Bánh căn Nhà Chung, Đà Lạt"])

    def test_none_when_nothing_accepted(self):
        self.assertIsNone(Pinner([FakeService([])]).pin("Quán X", "", DALAT))

    def test_blank_address_skipped(self):
        svc = FakeService([])
        Pinner([svc]).pin("Quán X", "", DALAT)
        self.assertEqual(svc.queries, ["Quán X, Đà Lạt"])


class ServiceTest(unittest.TestCase):
    def test_maptiler_url_and_parse(self):
        seen = []

        def get(url, headers, timeout):
            seen.append(url)
            return 200, json.dumps({"features": [
                {"center": [108.4352, 11.9422], "place_name": "Bánh căn Nhà Chung, Đà Lạt"}]})

        hits = MapTiler("KEY", get=get).search("Bánh căn Nhà Chung, Đà Lạt", (11.94, 108.45))
        url = unquote(seen[0])
        self.assertIn("api.maptiler.com/geocoding/Bánh căn Nhà Chung, Đà Lạt.json", url)
        for part in ("key=KEY", "country=vn", "proximity=108.45,11.94", "language=vi"):
            self.assertIn(part, url)
        self.assertEqual(hits, [Hit(11.9422, 108.4352, "Bánh căn Nhà Chung, Đà Lạt")])

    def test_maptiler_poi_type(self):
        seen = []
        MapTiler("K", get=lambda u, h, t: (seen.append(u), (200, '{"features": []}'))[1], types="poi").search("x", (11, 108))
        self.assertIn("types=poi", seen[0])
        MapTiler("K", get=lambda u, h, t: (seen.append(u), (200, '{"features": []}'))[1]).search("x", (11, 108))
        self.assertNotIn("types=", seen[1])

    def test_maptiler_http_error_gives_nothing(self):
        hits = MapTiler("K", get=lambda u, h, t: (403, "no")).search("x", (11, 108))
        self.assertEqual(hits, [])

    def test_nominatim_user_agent_and_rate(self):
        calls, sleeps = [], []

        def get(url, headers, timeout):
            calls.append(headers)
            return 200, json.dumps([{"lat": "11.9", "lon": "108.4", "display_name": "Chợ Đà Lạt"}])

        n = Nominatim(get=get, sleep=sleeps.append, clock=lambda: 0.0)
        n.search("a", (11, 108))
        hits = n.search("b", (11, 108))
        self.assertEqual(calls[0]["User-Agent"], "vietnam-wander-content-tool/1.0")
        self.assertEqual(len(sleeps), 1)
        self.assertGreaterEqual(sleeps[0], 1.0)
        self.assertEqual(hits, [Hit(11.9, 108.4, "Chợ Đà Lạt")])


if __name__ == "__main__":
    unittest.main()
