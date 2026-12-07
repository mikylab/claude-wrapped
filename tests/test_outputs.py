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


if __name__ == "__main__":
    unittest.main()
