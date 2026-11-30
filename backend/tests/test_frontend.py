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
        self.assertIn("/api/voice", called)
        missing = {p for p in called if p not in ("/api/ws", "/api/voice")
                   and not any(q == p or q.startswith(p.rstrip("/") + "/") for q in paths)}
        self.assertEqual(missing, set())

    def test_it_is_self_contained_and_dash_free(self):
        for name, text in (("index.html", HTML), ("app.js", JS), ("style.css", CSS)):
            external = [u for u in re.findall(r"https?://[^\s\"')]+", text) if "127.0.0.1" not in u]
            self.assertEqual(external, [], name)
            self.assertNotRegex(text, "[" + chr(0x2013) + chr(0x2014) + "]")


class StretchGoalControlsTest(unittest.TestCase):
    """The page has the two stretch goals: a limit on wasted searches and speech input."""

    @classmethod
    def setUpClass(cls):
        cls.html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        cls.js = (FRONTEND / "app.js").read_text(encoding="utf-8")

    def test_the_microphone_is_always_there_and_has_both_recognisers(self):
        self.assertRegex(self.html, r'<button id="mic"(?![^>]*hidden)')
        self.assertIn('wsUrl("/api/voice")', self.js)
        self.assertIn("webkitSpeechRecognition", self.js)          # the browser's own, used first when it exists
        self.assertIn("voice=server", self.js)                     # a way to force the server's

    def test_words_typed_while_the_socket_opens_share_it(self):
        # Over a slow network a second socket started a second agent session and mixed the words.
        self.assertIn("if (api.wsOpening) return api.wsOpening;", self.js)

    def test_a_visualiser_shows_while_the_mic_is_on(self):
        self.assertIn('<canvas id="viz"', self.html)
        self.assertIn("createAnalyser", self.js)                    # it follows the mic's frequencies
        self.assertIn('if (s === "on") viz.start(voice); else viz.stop();', self.js)   # every way the mic stops ends it
        self.assertIn("prefers-reduced-motion", self.js)



class SamplesPopupTest(unittest.TestCase):
    def test_the_popup_has_a_dev_file_dropdown_and_an_upload(self):
        for name in ("dev", "dev_extra", "dev_extra_brutal", "dev_hinglish", "dev_hinglish_brutal"):
            self.assertIn(f"<option>{name}</option>", HTML)
        self.assertIn('id="uploadfile"', HTML)
        self.assertIn("/api/upload", JS)

    def test_both_dialogs_share_one_style(self):
        for dialog, button in (("catdlg", "closecat"), ("resultsdlg", "closedlg")):
            self.assertRegex(HTML, rf'<dialog id="{dialog}" class="dlg">')
            self.assertRegex(HTML, rf'<button id="{button}" class="dlgclose"')
        self.assertNotIn("#closedlg{", CSS)
        self.assertNotIn("#catdlg{", CSS)

    def test_the_catalogue_browser_is_in_the_page(self):
        self.assertIn('id="catbtn"', HTML)
        self.assertIn('id="catq"', HTML)
        self.assertIn("/api/catalogue", JS)

    def test_a_second_click_on_the_mic_pauses_without_answering(self):
        self.assertIn("Paused.", JS)
        self.assertIn("stopVoice(false)", JS)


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


if __name__ == "__main__":
    unittest.main()
