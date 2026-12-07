"""Tests for the extras: browser discovery, card images, the Year in Review, the score and the video plan.

Anything that needs a browser or ffmpeg skips when it is absent or cannot render on this machine.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "wrapped" / "scripts"))
sys.path.insert(0, str(ROOT / "examples"))

import browser  # noqa: E402
import build_wrapped  # noqa: E402
import collect_claude  # noqa: E402
import collect_git  # noqa: E402
import config  # noqa: E402
import make_fixtures  # noqa: E402
import merge_facts  # noqa: E402
import verify  # noqa: E402


class OutputCase(unittest.TestCase):
    """One fixture build, with the page and its inputs written to an output folder whose name has a space."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="wrapped-out-"))
        cls.fx = make_fixtures.build(cls.tmp / "fx")
        cls.out = cls.tmp / "my wrapped é"
        cls.out.mkdir()
        cls.cfg = config.load(cls.fx["config"], overrides={"window": {"timezone": "UTC"}}, user_config=None)
        git = collect_git.collect(cls.cfg)
        cls.facts = merge_facts.merge(cls.cfg, git, collect_claude.collect(cls.cfg, cls.fx["claude_home"]))
        cls.answers = json.loads((ROOT / "examples" / "sample_answers.json").read_text(encoding="utf-8"))
        cls.page, _ = build_wrapped.build(cls.cfg, cls.facts, cls.answers)
        shutil.copy(cls.fx["config"], cls.out / "wrapped.toml")
        (cls.out / "facts.json").write_text(json.dumps(cls.facts), encoding="utf-8")
        (cls.out / "answers.json").write_text(json.dumps(cls.answers), encoding="utf-8")
        (cls.out / "wrapped.html").write_text(cls.page, encoding="utf-8")
        cls.browser = browser.find_browser(cls.cfg)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def need_browser(self):
        if not self.browser:
            self.skipTest("no Chrome, Edge or Chromium on this machine")
        return self.browser


class TestBrowserDiscovery(unittest.TestCase):
    def find(self, files=(), on_path=None, setting="", env=None, platform="linux"):
        return browser.find_browser({"outputs": {"browser": setting}}, env=env or {}, platform=platform,
                                    exists=lambda p: str(p).replace("\\", "/") in files,
                                    which=lambda name: (on_path or {}).get(name))

    def test_order_setting_then_env_then_paths_then_path_names(self):
        mac = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        everything = dict(files={"/opt/mine", "/opt/env", mac}, on_path={"chromium": "/usr/bin/chromium"},
                          platform="darwin")
        self.assertEqual(self.find(setting="/opt/mine", env={"WRAPPED_BROWSER": "/opt/env"}, **everything), "/opt/mine")
        self.assertEqual(self.find(env={"WRAPPED_BROWSER": "/opt/env"}, **everything), "/opt/env")
        self.assertEqual(self.find(**everything), mac)
        self.assertEqual(self.find(on_path={"chromium": "/usr/bin/chromium"}), "/usr/bin/chromium")
        self.assertIsNone(self.find())

    def test_windows_paths_and_edge(self):
        env = {"PROGRAMFILES": "C:/Program Files", "PROGRAMFILES(X86)": "C:/Program Files (x86)"}
        edge = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
        found = self.find(files={edge}, env=env, platform="win32")
        self.assertEqual(found.replace("\\", "/"), edge)

    def test_a_setting_that_points_nowhere_falls_through(self):
        self.assertEqual(self.find(setting="/gone", on_path={"msedge": "/usr/bin/msedge"}), "/usr/bin/msedge")
        self.assertEqual(self.find(setting="chrome-beta", on_path={"chrome-beta": "/usr/bin/chrome-beta"}),
                         "/usr/bin/chrome-beta")


class TestCardImages(OutputCase):
    def test_cards_are_exported_at_story_size(self):
        import export_cards
        made = export_cards.export(self.out / "wrapped.html", self.out / "cards", self.need_browser(),
                                   keys=["intro", "clock"])
        if not made:
            self.skipTest("the browser on this machine could not take a screenshot")
        self.assertEqual([p.name for p in made], ["01-intro.png", "06-clock.png"])
        for p in made:
            self.assertEqual(browser.png_size(p), (1080, 1920))

    def test_card_keys_come_from_the_page(self):
        import export_cards
        keys = export_cards.card_keys(self.page)
        self.assertEqual(len(keys), 20)
        self.assertEqual(keys[:2], ["intro", "total"])

    def test_film_mode_is_in_the_page(self):
        for needle in ("__film", "__filmReady", ".film .card"):
            self.assertIn(needle, self.page)


REVIEW_MD = """## Year in Summary

I rebuilt the nightly load, which went from **40 min** to *6 min*, and shipped `retry.py`.
See the [runbook](https://example.com/runbook?a=1&b=2). <script>alert("x")</script>

1. First thing
2. Second thing
   - nested point

- loose point

> ⚠ About 85 riders a day use it.

| Project | Status |
|:--|--:|
| transit-pipeline | live |

---

### Next
More in 2027.
"""


class TestReview(OutputCase):
    def setUp(self):
        import build_review
        self.br = build_review

    def test_markdown_subset(self):
        h = self.br.md_to_html(REVIEW_MD)
        for needle in ("<h2>Year in Summary</h2>", "<strong>40 min</strong>", "<em>6 min</em>", "<code>retry.py</code>",
                       '<a href="https://example.com/runbook?a=1&amp;b=2">runbook</a>', "<ol>", "<li>First thing</li>",
                       "<ul>", "nested point", "<blockquote>", "<table>", "<th", "<td", "transit-pipeline", "<hr>",
                       "<h3>Next</h3>", "<p>More in 2027.</p>"):
            self.assertIn(needle, h)
        self.assertIn("text-align:right", h)
        self.assertLess(h.index("<li>Second thing"), h.index("nested point"))

    def test_raw_html_is_shown_as_text(self):
        h = self.br.md_to_html('<script>alert("x")</script>\n\n[bad](javascript:alert(1)) <img src=x onerror=y>')
        self.assertNotIn("<script", h)
        self.assertNotIn("<img", h)
        self.assertNotIn('href="javascript', h)
        self.assertIn("&lt;script&gt;", h)

    def test_snake_case_and_stars_survive(self):
        h = self.br.md_to_html("the load_ridership_data job, 2 * 3 * 4, and a_b_c")
        self.assertNotIn("<em>", h)
        self.assertIn("load_ridership_data", h)

    def test_numbers_page_is_verified(self):
        page = self.br.build(self.cfg, self.facts, self.answers, REVIEW_MD)
        result = verify.verify(page, self.facts, self.answers)
        self.assertEqual(result["problems"], [])
        self.assertGreater(result["claims"], 8)
        for needle in ("By the numbers", "Jordan Lee", "Data Engineer", "transit-pipeline", "size: Letter",
                       "co-written with Claude", "Claude Code sessions"):
            self.assertIn(needle, page)
        for needle in ("http://", "<link", "@import", "src=", "<script>alert"):
            self.assertNotIn(needle, page)
        tampered = page.replace(">12</b>", ">1,200</b>", 1)
        self.assertNotEqual(tampered, page)
        self.assertFalse(verify.verify(tampered, self.facts, self.answers)["ok"])

    def test_numbers_page_follows_privacy_and_paper(self):
        cfg = config.load(self.fx["config"], user_config=None, overrides={
            "window": {"timezone": "UTC"}, "privacy": {"preset": "strict"}, "review": {"paper": "A4"}})
        facts = merge_facts.merge(cfg, collect_git.collect(cfg), None)
        page = self.br.build(cfg, facts, {}, "## Year in Summary\n")
        self.assertIn("size: A4", page)
        self.assertIn("Project A", page)
        self.assertNotIn("transit-pipeline", page)
        self.assertNotIn("Claude Code sessions", page)
        self.assertTrue(verify.verify(page, facts, {})["ok"])

    def test_unconfirmed_numbers(self):
        got = self.br.unconfirmed_numbers(REVIEW_MD, self.facts, self.answers)
        # 40 and 6 are in the person's answers; 2027 and 85 are in nothing; list markers are not numbers
        self.assertEqual(got, ["85", "2027"])
        self.assertEqual(self.br.unconfirmed_numbers("I made 12 commits, 17% on tests.", self.facts, {}), [])

    def test_init_writes_headings_once(self):
        out = self.tmp / "review-init"
        out.mkdir()
        for name in ("wrapped.toml", "facts.json"):
            shutil.copy(self.out / name, out / name)
        self.assertEqual(self.br.main(["--out-dir", str(out), "--init"]), 0)
        text = (out / "review.md").read_text(encoding="utf-8")
        for heading in ("## Year in Summary", "## Delivered This Year", "## transit-pipeline", "### Impact",
                        "### Status", "## R&D Highlights", "## Professional Growth", "## Unconfirmed"):
            self.assertIn(heading, text)
        (out / "review.md").write_text("mine", encoding="utf-8")
        self.assertEqual(self.br.main(["--out-dir", str(out), "--init"]), 0)
        self.assertEqual((out / "review.md").read_text(encoding="utf-8"), "mine")

    def test_switched_off_builds_nothing(self):
        out = self.tmp / "review-off"
        out.mkdir()
        shutil.copy(self.out / "facts.json", out / "facts.json")
        (out / "wrapped.toml").write_text((self.out / "wrapped.toml").read_text(encoding="utf-8")
                                          + "\n[outputs]\nreview = false\nvideo = false\n", encoding="utf-8")
        (out / "review.md").write_text(REVIEW_MD, encoding="utf-8")
        self.assertEqual(self.br.main(["--out-dir", str(out)]), 0)
        self.assertFalse((out / "review.html").exists())

    def test_builds_html_and_pdf(self):
        (self.out / "review.md").write_text(REVIEW_MD, encoding="utf-8")
        self.assertEqual(self.br.main(["--out-dir", str(self.out)]), 0)
        self.assertTrue((self.out / "review.html").is_file())
        self.need_browser()
        pdf = self.out / "review.pdf"
        if not pdf.is_file():
            self.skipTest("the browser on this machine could not print a PDF")
        self.assertEqual(pdf.read_bytes()[:5], b"%PDF-")


if __name__ == "__main__":
    unittest.main()
