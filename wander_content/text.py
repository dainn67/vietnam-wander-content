"""Name helpers: accents, slugs, similar names."""
import re
import unicodedata

# Words too common in place names to tell two places apart.
GENERIC = {
    "quan", "nha", "hang", "khach", "san", "cho", "pho", "cafe", "ca", "phe",
    "bun", "banh",
}


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def slug(s: str) -> str:
    s = strip_accents(s).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", strip_accents(s).lower())


def key_words(s: str) -> set[str]:
    return {w for w in _words(s) if len(w) >= 3 and w not in GENERIC}


def similar_names(a: str, b: str) -> bool:
    """Same place under two spellings ("Quán bánh căn Nhà Chung" ~ "Bánh căn Nhà Chung")."""
    ka, kb = key_words(a), key_words(b)
    if not ka or not kb:
        return _words(a) == _words(b)
    if ka <= kb or kb <= ka:
        return True
    return len(ka & kb) / len(ka | kb) >= 0.6


def nfc(obj):
    """NFC-normalises every string inside lists and dicts."""
    if isinstance(obj, str):
        return unicodedata.normalize("NFC", obj)
    if isinstance(obj, list):
        return [nfc(x) for x in obj]
    if isinstance(obj, dict):
        return {nfc(k): nfc(v) for k, v in obj.items()}
    return obj
