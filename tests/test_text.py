import unicodedata
import unittest

from wander_content.text import slug, similar_names, strip_accents, key_words, nfc


class TextTest(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(slug("Bánh căn Nhà Chung"), "banh-can-nha-chung")

    def test_slug_d(self):
        self.assertEqual(slug("Đồi chè Cầu Đất"), "doi-che-cau-dat")

    def test_slug_punctuation(self):
        self.assertEqual(slug("  Phở Thìn (Lò Đúc)! "), "pho-thin-lo-duc")

    def test_strip_accents(self):
        self.assertEqual(strip_accents("Đà Lạt"), "Da Lat")

    def test_similar(self):
        self.assertTrue(similar_names("Bánh căn Nhà Chung", "Quán bánh căn Nhà Chung"))
        self.assertFalse(similar_names("Chợ Đà Lạt", "Chợ đêm Hội An"))

    def test_similar_needs_real_words(self):
        self.assertFalse(similar_names("Quán phở", "Quán bún"))

    def test_key_words_drop_generic(self):
        self.assertEqual(key_words("Quán bánh căn Nhà Chung"), {"can", "chung"})

    def test_nfc_recursive(self):
        decomposed = unicodedata.normalize("NFD", "Hà Nội")
        self.assertNotEqual(decomposed, "Hà Nội")
        self.assertEqual(nfc({"a": [decomposed]}), {"a": ["Hà Nội"]})


if __name__ == "__main__":
    unittest.main()
