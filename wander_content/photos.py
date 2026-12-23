"""Photos downloaded with the content: allowed licenses and credits."""
import re

# Licenses that allow reuse with credit (design §3). NC and ND never.
ALLOWED = ("CC0", "Public domain", "CC BY", "CC BY-SA")

CREDIT_FIELDS = ("path", "width", "height", "title", "author", "license", "licenseUrl", "source")

_CC = re.compile(r"^cc[\s_-]*by(?P<sa>[\s_-]*sa)?(?:[\s_-]*(?P<ver>\d(?:\.\d)?))?(?P<rest>.*)$")


def license_name(raw: str) -> str | None:
    """A license as shown in credits ("CC BY-SA 4.0", "CC0", "Public
    domain"), or None when it doesn't allow reuse with credit."""
    s = " ".join((raw or "").strip().split())
    low = s.lower()
    if not low:
        return None
    if re.search(r"(^|[\s_-])(nc|nd)([\s_-]|$)", low):
        return None
    if low in ("pd", "public domain") or low.startswith("public domain"):
        return "Public domain"
    if low.startswith("cc0") or low.startswith("cc-zero"):
        return "CC0"
    m = _CC.match(low)
    if not m:
        return None
    name = "CC BY-SA" if m.group("sa") else "CC BY"
    if m.group("ver"):
        name += f" {m.group('ver')}"
    rest = m.group("rest").strip(" -_").upper()
    if rest:
        if rest != "IGO":
            return None
        name += " IGO"
    return name
