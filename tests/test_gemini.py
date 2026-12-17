import json
import unittest

from wander_content.gemini import Gemini, GeminiError, SearchRefused


def ok(text, chunks=(), queries=()):
    return 200, json.dumps({"candidates": [{
        "content": {"parts": [{"text": text}]},
        "groundingMetadata": {"groundingChunks": [{"web": {"uri": u, "title": "t"}} for u in chunks],
                              "webSearchQueries": list(queries)}}]})


class FakePost:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, headers, json.loads(body)))
        return self.responses.pop(0)


class GeminiTest(unittest.TestCase):
    def test_search_adds_tool_and_reads_sources(self):
        post = FakePost(ok("Kết quả", chunks=["https://a.vn/x"], queries=["q1", "q2"]))
        a = Gemini("k", post=post).ask("sys", "hỏi", search=True)
        self.assertEqual(a.text, "Kết quả")
        self.assertEqual(a.sources, ["https://a.vn/x"])
        self.assertEqual(a.searches, 2)
        url, headers, body = post.calls[0]
        self.assertIn("gemini-3.1-flash-lite:generateContent", url)
        self.assertEqual(headers["x-goog-api-key"], "k")
        self.assertEqual(body["tools"], [{"google_search": {}}])
        self.assertEqual(body["systemInstruction"]["parts"][0]["text"], "sys")

    def test_no_search_has_no_tools(self):
        post = FakePost(ok("x"))
        Gemini("k", post=post).ask("s", "p")
        self.assertNotIn("tools", post.calls[0][2])

    def test_schema_sets_json_mime(self):
        post = FakePost(ok("{}"))
        Gemini("k", post=post).ask("s", "p", schema={"type": "OBJECT"})
        cfg = post.calls[0][2]["generationConfig"]
        self.assertEqual(cfg["responseMimeType"], "application/json")
        self.assertEqual(cfg["responseSchema"], {"type": "OBJECT"})

    def test_backup_model_on_500(self):
        post = FakePost((500, "boom"), ok("từ backup"))
        a = Gemini("k", post=post).ask("s", "p")
        self.assertEqual(a.text, "từ backup")
        self.assertIn("gemini-3.5-flash-lite", post.calls[1][0])

    def test_both_fail_raises(self):
        post = FakePost((500, "a"), (503, "b"), (503, "c"))
        with self.assertRaises(GeminiError):
            Gemini("k", post=post, sleep=lambda s: None).ask("s", "p")
        self.assertEqual(len(post.calls), 3)

    def test_billing_refusal_raises_search_refused(self):
        body = json.dumps({"error": {"code": 400, "message": "Search Grounding requires billing to be enabled"}})
        post = FakePost((400, body))
        with self.assertRaises(SearchRefused):
            Gemini("k", post=post).ask("s", "p", search=True)
        self.assertEqual(len(post.calls), 1)

    def test_search_429_but_plain_works_is_refusal(self):
        quota = (429, json.dumps({"error": {"code": 429, "message": "You exceeded your current quota, please check your plan and billing details."}}))
        post = FakePost(quota, quota, quota, quota, ok("plain works"))
        with self.assertRaises(SearchRefused):
            Gemini("k", post=post, sleep=lambda s: None).ask("s", "p", search=True)
        self.assertNotIn("tools", post.calls[-1][2])

    def test_429_retried_after_wait(self):
        waits = []
        post = FakePost((429, "busy"), ok("sau khi chờ"))
        a = Gemini("k", post=post, sleep=waits.append).ask("s", "p")
        self.assertEqual(a.text, "sau khi chờ")
        self.assertEqual(len(waits), 1)
        self.assertIn("gemini-3.1-flash-lite", post.calls[1][0])

    def test_empty_reply_is_error(self):
        post = FakePost((200, json.dumps({"candidates": []})), (200, json.dumps({"candidates": []})))
        with self.assertRaises(GeminiError):
            Gemini("k", post=post).ask("s", "p")

    def test_thought_parts_skipped(self):
        body = json.dumps({"candidates": [{"content": {"parts": [
            {"text": "nghĩ", "thought": True}, {"text": "trả lời"}]}}]})
        a = Gemini("k", post=FakePost((200, body))).ask("s", "p")
        self.assertEqual(a.text, "trả lời")


if __name__ == "__main__":
    unittest.main()
