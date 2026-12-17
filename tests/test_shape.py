import unittest

from wander_content import shape

DALAT = {"id": "dalat", "name": "Đà Lạt", "lat": 11.94, "lng": 108.45}


def raw(**kw):
    r = {"name": "Bánh căn Nhà Chung", "type": "food", "address": "1 Nhà Chung",
         "pricePerPerson": 40000, "priceLevel": 1, "hours": "06:00 - 11:00", "rating": 4.5,
         "description": "Quán bánh căn lâu năm.", "tags": ["ẩm thực"], "outdoor": False,
         "photo": "banh-can"}
    r.update(kw)
    return r


class ShapeTest(unittest.TestCase):
    def test_basic(self):
        p = shape.place(raw(), DALAT)
        self.assertEqual(p["image"], "images/places/banh-can.jpg")
        self.assertEqual(p["tiktokQuery"], "Bánh căn Nhà Chung Đà Lạt")
        self.assertNotIn("photo", p)
        self.assertEqual(p["address"], "1 Nhà Chung")

    def test_shape_coerces_vietnamese_numbers(self):
        p = shape.place(raw(pricePerPerson="40.000đ", rating="4,5", priceLevel="1"), DALAT)
        self.assertEqual((p["pricePerPerson"], p["rating"], p["priceLevel"]), (40000, 4.5, 1))

    def test_price_words(self):
        self.assertEqual(shape.vnd("1,2 triệu"), 1200000)
        self.assertEqual(shape.vnd("45k"), 45000)
        self.assertEqual(shape.vnd("30.000 - 60.000 VND"), 30000)
        self.assertEqual(shape.vnd("Miễn phí"), 0)
        self.assertIsNone(shape.vnd("không rõ"))

    def test_price_rounded_to_5000(self):
        self.assertEqual(shape.place(raw(pricePerPerson=43000), DALAT)["pricePerPerson"], 45000)

    def test_missing_level_from_price(self):
        p = shape.place(raw(priceLevel=None, pricePerPerson=200000), DALAT)
        self.assertEqual(p["priceLevel"], 3)

    def test_level_clamped(self):
        self.assertEqual(shape.place(raw(priceLevel=9), DALAT)["priceLevel"], 4)

    def test_rating_clamped(self):
        self.assertEqual(shape.place(raw(rating=7), DALAT)["rating"], 5.0)

    def test_shape_food_never_outdoor(self):
        self.assertFalse(shape.place(raw(outdoor=True), DALAT)["outdoor"])

    def test_shape_drops_nameless(self):
        self.assertIsNone(shape.place(raw(name="  "), DALAT))
        self.assertIsNone(shape.place(raw(type="shop"), DALAT))

    def test_shape_unknown_photo_falls_back(self):
        self.assertEqual(shape.place(raw(photo="selfie"), DALAT)["image"], "images/places/pho.jpg")
        p = shape.place(raw(type="sight", photo=None, outdoor=True), DALAT)
        self.assertEqual(p["image"], "images/places/pagoda.jpg")

    def test_bad_tags_dropped_and_capped(self):
        p = shape.place(raw(tags=["ẩm thực", "sang chảnh", "chill", "biển", "núi"]), DALAT)
        self.assertEqual(p["tags"], ["ẩm thực", "chill", "biển"])

    def test_text_trimmed_and_nfc(self):
        p = shape.place(raw(name=" Bánh  căn  Nhà Chung "), DALAT)
        self.assertEqual(p["name"], "Bánh căn Nhà Chung")

    def test_hours_missing_is_empty(self):
        self.assertEqual(shape.place(raw(hours=None), DALAT)["hours"], "")


if __name__ == "__main__":
    unittest.main()
