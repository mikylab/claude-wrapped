"""Wrapped page + verifier tests on the fictional fixtures."""
from __future__ import annotations

import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "wrapped" / "scripts"))
sys.path.insert(0, str(ROOT / "examples"))

import build_wrapped  # noqa: E402
import collect_claude  # noqa: E402
import collect_git  # noqa: E402
import config  # noqa: E402
import make_fixtures  # noqa: E402
import merge_facts  # noqa: E402
import verify  # noqa: E402


class WrappedCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="wrapped-page-"))
        cls.fx = make_fixtures.build(cls.tmp)
        cls.answers = json.loads((ROOT / "examples" / "sample_answers.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def make(self, answers=None, **over):
        over.setdefault("window", {"timezone": "UTC"})
        cfg = config.load(self.fx["config"], overrides=over, user_config=None)
        git = collect_git.collect(cfg)
        claude = collect_claude.collect(cfg, self.fx["claude_home"]) if cfg["privacy"]["claude_usage"] else None
        facts = merge_facts.merge(cfg, git, claude)
        answers = self.answers if answers is None else answers
        page, report = build_wrapped.build(cfg, facts, answers)
        return page, report, facts, answers

    def test_all_cards_build_and_verify(self):
        page, report, facts, answers = self.make()
        self.assertEqual([r["card"] for r in report if not r["built"]], [])
        result = verify.verify(page, facts, answers)
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["cards"], 13)
        self.assertGreater(result["claims"], 40)

    def test_cards_without_data_are_skipped_not_invented(self):
        page, report, facts, _ = self.make(answers={})
        skipped = {r["card"] for r in report if not r["built"]}
        self.assertEqual(skipped, {"glow_up", "biggest_hit"})
        self.assertNotIn('data-card="glow_up"', page)
        self.assertTrue(verify.verify(page, facts, {})["ok"])

    def test_strict_preset_drops_people_and_claude(self):
        page, report, facts, answers = self.make(privacy={"preset": "strict"})
        skipped = {r["card"] for r in report if not r["built"]}
        self.assertEqual(skipped, {"claude", "collaborator"})
        self.assertNotIn("Sam", page)
        self.assertNotIn("transit-pipeline", page)
        self.assertIn("Project A", page)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_user_can_cut_cards(self):
        page, report, *_ = self.make(outputs={"cards": ["intro", "total", "summary"]})
        self.assertEqual([r["card"] for r in report], ["intro", "total", "summary"])
        self.assertEqual(page.count('<section class="card'), 3)

    def test_verify_catches_hand_edited_number(self):
        page, _, facts, answers = self.make()
        tampered = page.replace("12</p>", "1,200</p>", 1)
        self.assertNotEqual(tampered, page)
        result = verify.verify(tampered, facts, answers)
        self.assertFalse(result["ok"])

    def test_verify_catches_stale_page(self):
        page, _, facts, answers = self.make()
        changed = copy.deepcopy(facts)
        changed["git"]["totals"]["commits"] += 5
        result = verify.verify(page, changed, answers)
        self.assertFalse(result["ok"])
        self.assertTrue(any("git.totals.commits" in p for p in result["problems"]))

    def test_page_is_self_contained_and_leak_free(self):
        page, *_ = self.make(privacy={"preset": "open"})
        for needle in ("http://", "https://", "<link", "@import", "src="):
            self.assertNotIn(needle, page)
        for s in make_fixtures.SECRETS + ["jordan@example.com", "sam@example.com"]:
            self.assertNotIn(s, page)

    def test_html_is_escaped(self):
        answers = dict(self.answers, principle='<script>alert("x")</script>')
        page, _, facts, _ = self.make(answers=answers)
        self.assertNotIn("<script>alert", page)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_themes_and_colour_overrides(self):
        ember, *_ = self.make()
        self.assertIn("--primary: #E2622E", ember)
        forest, *_ = self.make(brand={"theme": "forest"})
        self.assertIn("--primary: #0B4D3B", forest)
        custom, *_ = self.make(brand={"theme": "forest", "accent": "#FF00AA"})
        self.assertIn("--accent: #FF00AA", custom)
        with self.assertRaises(config.ConfigError):
            self.make(brand={"theme": "nope"})

    def test_text_always_contrasts_with_its_field(self):
        for theme in config.THEMES:
            pal = build_wrapped.palette(config.THEMES[theme])
            for name, f in pal["fields"].items():
                self.assertGreaterEqual(build_wrapped.contrast(f["bg"], f["fg"]), 4.5, f"{theme}/{name} text")
                self.assertGreaterEqual(build_wrapped.contrast(f["bg"], f["pop"]), 2.8, f"{theme}/{name} pop")


if __name__ == "__main__":
    unittest.main()
