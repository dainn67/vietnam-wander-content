import json
import re
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import content
from wander_content import config
from wander_content.catalog_io import load

ROOT = config.TOOL_ROOT


def subcommands() -> set[str]:
    with mock.patch("sys.argv", ["content.py", "--help"]):
        pass
    import argparse
    seen = set()
    real = argparse.ArgumentParser.parse_args

    def grab(self, args=None, namespace=None):
        for a in self._actions:
            if isinstance(a, argparse._SubParsersAction):
                seen.update(a.choices)
        raise SystemExit(0)

    with mock.patch.object(argparse.ArgumentParser, "parse_args", grab):
        try:
            content.main([])
        except SystemExit:
            pass
    return seen


class NoNetworkPinner:
    """Stands in for OpenStreetMap: nothing found, so unpinned places drop."""
    def pin(self, *a, **k):
        return None


class RunbookTest(unittest.TestCase):
    def test_runbook_commands_exist(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        used = set(re.findall(r"python3 content\.py ([a-z]+)", text))
        self.assertTrue({"stage", "check", "import", "photos", "publish", "diff"} <= used)
        self.assertEqual(used - subcommands(), set())

    def test_report_comes_before_publish(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertLess(text.index("python3 content.py diff"), text.index("python3 content.py publish"))
        self.assertIn("git restore data/published_ids.txt public/", text)

    def test_claude_and_gemini_point_to_agents(self):
        for name in ("CLAUDE.md", "GEMINI.md"):
            self.assertIn("AGENTS.md", (ROOT / name).read_text(encoding="utf-8"))

    def test_research_format_documented(self):
        text = (ROOT / "research" / "README.md").read_text(encoding="utf-8")
        for word in ("destination", "places", "templates", "prepTodos", "pin", "month"):
            self.assertIn(word, text)

    def test_agent_flow_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            data, out, public = root / "data", root / "out", root / "public"
            shutil.copytree(config.DATA_DIR, data, ignore=shutil.ignore_patterns("photos"))
            (data / "photos.json").write_text("{}")
            (data / "published_ids.txt").write_text("")
            research = json.loads((ROOT / "research/2026-12-trekking/taxua.json").read_text(encoding="utf-8"))
            research["destination"]["name"] = "Bản Mẫu Thử"
            research["destination"]["aliases"] = ["ban mau thu"]
            for i, p in enumerate(research["places"]):  # every place pinned: no lookups
                p.setdefault("pin", {"lat": 21.3 + 0.002 * i, "lng": 104.435, "source": "test"})
            f = root / "banmauthu.json"
            f.write_text(json.dumps(research, ensure_ascii=False), encoding="utf-8")
            paths = ["--data", str(data), "--out", str(out)]
            with mock.patch("wander_content.geocode.Pinner.default", return_value=NoNetworkPinner()):
                self.assertEqual(content.main(["stage", str(f), *paths]), 0)
            self.assertEqual(content.main(["check", *paths]), 0)
            self.assertEqual(content.main(["import", *paths]), 0)
            self.assertEqual(list(out.glob("*.json")), [])  # staged files moved aside
            self.assertEqual(content.main(["publish", "--data", str(data), "--public", str(public)]), 0)
            m = json.loads((public / "v1" / "manifest.json").read_text())
            self.assertTrue(m["version"].startswith(date.today().strftime("%Y-%m")))
            catalog = json.loads((public / "v1" / m["catalog"]).read_text())
            self.assertIn("banmauthu", [x["id"] for x in catalog["destinations"]])
            self.assertIn("banmauthu", load(data).weather)
            from wander_content.publish import diff
            self.assertEqual(diff(data, public), ["Không có gì mới so với bản đã xuất bản."])


if __name__ == "__main__":
    unittest.main()
