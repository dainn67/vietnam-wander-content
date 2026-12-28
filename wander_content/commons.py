"""Photo search on Wikimedia Commons (free photos with credits)."""
import html
import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "vietnam-wander-content/1.0"


@dataclass(frozen=True)
class Candidate:
    title: str
    thumb_url: str
    width: int  # the original's size
    height: int
    thumb_width: int  # the copy we download
    thumb_height: int
    author: str
    license: str
    license_url: str
    source: str  # the file's page on Commons


def urlopen_json(url: str, timeout: int = 30) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


def download(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read()


def plain(s: str) -> str:
    """Commons fields are HTML: tags dropped, entities decoded."""
    s = re.sub(r"<[^>]+>", " ", s or "")
    return " ".join(html.unescape(s).split())


def search(query: str, width: int, http=urlopen_json, limit: int = 12) -> list[Candidate]:
    """JPEG files matching query, best match first, with a copy `width` px wide."""
    return _candidates(http, width, {"generator": "search", "gsrnamespace": "6",
                                     "gsrsearch": query, "gsrlimit": str(limit)})


def file_info(title: str, width: int, http=urlopen_json) -> Candidate | None:
    """One named file ("File:Hồ Xuân Hương.jpg"), or None if it isn't a JPEG."""
    if not title.startswith("File:"):
        title = f"File:{title}"
    got = _candidates(http, width, {"titles": title})
    return got[0] if got else None


def _candidates(http, width: int, select: dict) -> list[Candidate]:
    params = {"action": "query", "format": "json", **select, "prop": "imageinfo",
              "iiprop": "url|size|extmetadata|mime", "iiurlwidth": str(width)}
    data = http(f"{API}?{urllib.parse.urlencode(params)}")
    if data.get("error"):  # e.g. search too busy: not the same as "no photo"
        raise RuntimeError(f"Commons: {data['error'].get('code', 'error')}")
    pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    out = []
    for p in pages:
        info = (p.get("imageinfo") or [{}])[0]
        if info.get("mime") != "image/jpeg" or not info.get("thumburl"):
            continue
        meta = info.get("extmetadata") or {}

        def field(name: str) -> str:
            return plain((meta.get(name) or {}).get("value", ""))

        title = re.sub(r"\.[A-Za-z]+$", "", p.get("title", "").removeprefix("File:")).replace("_", " ")
        out.append(Candidate(
            title=title, thumb_url=info["thumburl"],
            width=int(info.get("width", 0)), height=int(info.get("height", 0)),
            thumb_width=int(info.get("thumbwidth", width)), thumb_height=int(info.get("thumbheight", 0)),
            # Some authors come with a bare link in front of the name.
            author=" ".join(re.sub(r"https?://\S+", "", field("Artist")).split()) or field("Artist"), license=field("LicenseShortName"),
            license_url=field("LicenseUrl"), source=info.get("descriptionurl", ""),
        ))
    return out
