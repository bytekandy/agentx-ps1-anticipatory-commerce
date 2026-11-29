"""The page must stay consistent with the API it calls and the HTML it fills in."""
import re
import unittest
from pathlib import Path

from tests._server_fixture import require_extras

require_extras()

from server.app import create_app  # noqa: E402
from server.service import StreamService  # noqa: E402

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
JS = (FRONTEND / "app.js").read_text(encoding="utf-8")
HTML = (FRONTEND / "index.html").read_text(encoding="utf-8")
CSS = (FRONTEND / "style.css").read_text(encoding="utf-8")


class PageConsistencyTest(unittest.TestCase):
    def test_every_element_the_script_looks_up_exists_in_the_page(self):
        ids = set(re.findall(r'id="([\w-]+)"', HTML))
        used = set(re.findall(r'\$\("([\w-]+)"\)', JS))
        self.assertEqual({u for u in used if u not in ids}, set())

    def test_every_api_path_the_script_calls_exists(self):
        paths = set(create_app(StreamService()).openapi()["paths"])
        called = set(re.findall(r'"(/api/[\w/]+)"', JS))
        self.assertIn("/api/ws", called)
        missing = {p for p in called if p != "/api/ws"
                   and not any(q == p or q.startswith(p.rstrip("/") + "/") for q in paths)}
        self.assertEqual(missing, set())

    def test_it_is_self_contained_and_dash_free(self):
        for name, text in (("index.html", HTML), ("app.js", JS), ("style.css", CSS)):
            external = [u for u in re.findall(r"https?://[^\s\"')]+", text) if "127.0.0.1" not in u]
            self.assertEqual(external, [], name)
            self.assertNotRegex(text, "[" + chr(0x2013) + chr(0x2014) + "]")


if __name__ == "__main__":
    unittest.main()


class StretchGoalControlsTest(unittest.TestCase):
    """The page has the two stretch goals: a limit on wasted searches and speech input."""

    @classmethod
    def setUpClass(cls):
        cls.html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        cls.js = (FRONTEND / "app.js").read_text(encoding="utf-8")

    def test_the_search_limit_slider_runs_from_zero_to_no_limit(self):
        self.assertIn('id="limit"', self.html)
        self.assertIn('min="0" max="6"', self.html)
        self.assertIn("max_wasted_searches", self.js)
        self.assertIn("withLimit", self.js)

    def test_the_limit_reaches_both_the_live_and_the_replay_connection(self):
        self.assertIn('wsUrl("/api/ws", withLimit(', self.js)
        self.assertIn('url("/api/replay", withLimit(', self.js)

    def test_the_microphone_is_hidden_until_the_browser_can_listen(self):
        self.assertRegex(self.html, r'<button id="mic"[^>]*\bhidden\b')
        self.assertIn("webkitSpeechRecognition", self.js)
        self.assertIn("$(\"mic\").hidden = false", self.js)

    def test_spoken_words_go_through_the_same_path_as_typed_ones(self):
        self.assertIn('dispatchEvent(new Event("input"))', self.js)
        self.assertIn("stableWords", self.js)


class StableWordsTest(unittest.TestCase):
    """`stableWords` decides which spoken words are safe to send (runs the real function in Node)."""

    def run_js(self, transcript, final):
        import json
        import re
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        js = (FRONTEND / "app.js").read_text(encoding="utf-8")
        match = re.search(r"const stableWords = [\s\S]*?\n};", js)
        self.assertIsNotNone(match)
        script = match.group(0) + f"\nconsole.log(JSON.stringify(stableWords({json.dumps(transcript)}, {str(final).lower()})));"
        out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def test_the_word_still_being_said_is_held_back(self):
        self.assertEqual(self.run_js("black running sho", False), ["black", "running"])

    def test_every_word_is_sent_once_the_result_is_final(self):
        self.assertEqual(self.run_js("black running shoes", True), ["black", "running", "shoes"])

    def test_silence_and_extra_spaces(self):
        self.assertEqual(self.run_js("   ", False), [])
        self.assertEqual(self.run_js("  size   nine ", False), ["size"])
