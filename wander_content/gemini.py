"""Minimal Gemini REST client with Google Search grounding."""
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from . import config

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiError(Exception):
    pass


class SearchRefused(GeminiError):
    """Google Search is not allowed for this key (usually: billing is off)."""


class RateLimited(GeminiError):
    pass


REFUSED_MSG = "Gemini từ chối Google Search: cần bật billing cho key này."


@dataclass
class Answer:
    text: str
    sources: list = field(default_factory=list)
    searches: int = 0


def urllib_post(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def _refused(status: int, body: str) -> bool:
    low = body.lower()
    return status in (400, 403) and any(w in low for w in ("billing", "grounding", "google_search", "google search"))


class Gemini:
    def __init__(self, key: str, post=urllib_post,
                 model: str = config.GEMINI_MODEL, backup: str | None = config.GEMINI_BACKUP_MODEL,
                 sleep=time.sleep, retries: int = 1, wait_s: float = 30.0):
        self.key, self.post, self.model, self.backup = key, post, model, backup
        self.sleep, self.retries, self.wait_s = sleep, retries, wait_s
        self.searches = 0  # total search queries used, for the report

    def ask(self, system: str, prompt: str, *, search: bool = False,
            schema: dict | None = None, temperature: float = 0.3, timeout: int = 90) -> Answer:
        models = [self.model] + ([self.backup] if self.backup and self.backup != self.model else [])
        last: GeminiError | None = None
        limited = True
        for model in models:
            for attempt in range(self.retries + 1):
                try:
                    a = self._ask(model, system, prompt, search, schema, temperature, timeout)
                    self.searches += a.searches
                    return a
                except SearchRefused:
                    raise
                except RateLimited as e:
                    last = e
                    if attempt < self.retries:
                        self.sleep(self.wait_s)
                except GeminiError as e:
                    last, limited = e, False
                    break
        # Free-tier keys answer every search with 429: if a plain call works, search is what's blocked.
        if search and limited:
            try:
                self._ask(models[0], "Trả lời: ok", "ok", False, None, 0.0, 30)
            except GeminiError:
                pass
            else:
                raise SearchRefused(REFUSED_MSG)
        raise last or GeminiError("no model answered")

    def _ask(self, model, system, prompt, search, schema, temperature, timeout) -> Answer:
        cfg: dict = {"temperature": temperature}
        if schema is not None:
            cfg["responseMimeType"] = "application/json"
            cfg["responseSchema"] = schema
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": cfg,
        }
        if search:
            body["tools"] = [{"google_search": {}}]
        headers = {"Content-Type": "application/json", "x-goog-api-key": self.key}
        try:
            status, text = self.post(API.format(model=model), headers,
                                     json.dumps(body).encode("utf-8"), timeout)
        except OSError as e:
            raise GeminiError(f"{model} unreachable: {e}") from e
        if search and _refused(status, text):
            raise SearchRefused(f"{REFUSED_MSG} ({text[:300]})")
        if status in (429, 503):
            raise RateLimited(f"{model} HTTP {status}: {text[:300]}")
        if status != 200:
            raise GeminiError(f"{model} HTTP {status}: {text[:500]}")
        data = json.loads(text)
        cand = (data.get("candidates") or [{}])[0]
        parts = (cand.get("content") or {}).get("parts") or []
        out = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        if not out:
            raise GeminiError(f"{model} empty reply: {text[:300]}")
        meta = cand.get("groundingMetadata") or {}
        sources = [c["web"]["uri"] for c in meta.get("groundingChunks") or [] if c.get("web", {}).get("uri")]
        return Answer(out, sources, len(meta.get("webSearchQueries") or []))
