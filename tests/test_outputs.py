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


class TestHeadlessBrowser(unittest.TestCase):
    def flags_as(self, euid):
        from unittest import mock
        if euid is None:
            with mock.patch.object(browser, "os", mock.Mock(spec=[])):
                return browser.headless_flags("/tmp/profile")
        with mock.patch.object(browser.os, "geteuid", create=True, return_value=euid):
            return browser.headless_flags("/tmp/profile")

    def test_never_asks_the_keyring_and_unsandboxes_only_for_root(self):
        for euid in (None, 1000, 0):
            flags = self.flags_as(euid)
            self.assertIn("--use-mock-keychain", flags)
            self.assertIn("--password-store=basic", flags)
            self.assertIn("--user-data-dir=/tmp/profile", flags)
            self.assertEqual("--no-sandbox" in flags, euid == 0, euid)

    def test_the_command_carries_the_flags(self):
        from unittest import mock
        with mock.patch.object(browser.subprocess, "run") as run:
            browser._headless("chrome", ["file:///x.html"], 5)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "chrome")
        self.assertIn("--use-mock-keychain", cmd)
        self.assertEqual(cmd[-1], "file:///x.html")


class TestLockedOutputs(OutputCase):
    """An output open in another program (Windows) is a one-line message and a non-zero exit, not a traceback."""

    def run_quiet(self, fn, *args):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = fn(*args)
        return code, buf.getvalue()

    def copy_out(self, name):
        out = self.tmp / name
        out.mkdir()
        for f in ("wrapped.toml", "facts.json", "answers.json", "wrapped.html"):
            shutil.copy(self.out / f, out / f)
        return out

    def test_print_pdf_and_screenshot_raise_output_locked(self):
        from unittest import mock
        with mock.patch.object(Path, "unlink", side_effect=PermissionError(13, "in use")):
            with self.assertRaises(browser.OutputLocked) as ctx:
                browser.print_pdf("chrome", self.tmp / "x.html", self.tmp / "review.pdf")
            self.assertIn("close review.pdf", str(ctx.exception))
            with self.assertRaises(browser.OutputLocked):
                browser.screenshot("chrome", "file:///x", self.tmp / "01-intro.png", 10, 10)

    def test_review_pdf_open_elsewhere(self):
        import build_review
        from unittest import mock
        out = self.copy_out("review-locked")
        (out / "review.md").write_text(REVIEW_MD, encoding="utf-8")
        with mock.patch.object(build_review.browsermod, "find_browser", return_value="chrome"), \
                mock.patch.object(build_review.browsermod, "print_pdf",
                                  side_effect=browser.OutputLocked(out / "review.pdf")):
            code, text = self.run_quiet(build_review.main, ["--out-dir", str(out)])
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", text)
        self.assertIn("pdf:      close review.pdf and rerun", text)

    def test_card_image_open_elsewhere(self):
        import export_cards
        from unittest import mock
        out = self.copy_out("cards-locked")
        with mock.patch.object(export_cards.browsermod, "find_browser", return_value="chrome"), \
                mock.patch.object(export_cards.browsermod, "screenshot",
                                  side_effect=browser.OutputLocked(out / "cards" / "01-intro.png")):
            code, text = self.run_quiet(export_cards.main, ["--out-dir", str(out)])
        self.assertEqual(code, 1)
        self.assertEqual(text.strip(), "cards:    close 01-intro.png and rerun (it is open in another program, "
                                       "so it can't be replaced)")

    def test_video_open_elsewhere(self):
        import build_video
        from unittest import mock
        part, mp4 = self.tmp / "wrapped.mp4.part", self.tmp / "wrapped.mp4"
        part.write_bytes(b"frames")
        with mock.patch.object(build_video.os, "replace", side_effect=PermissionError(13, "in use")):
            with self.assertRaises(build_video.RenderError) as ctx:
                build_video.publish(part, mp4)
        self.assertTrue(str(ctx.exception).startswith("close wrapped.mp4 and rerun"))
        self.assertFalse(part.exists())

    def test_short_png_is_a_failed_image_not_a_crash(self):
        import export_cards
        from unittest import mock
        stub = self.tmp / "stub.png"
        stub.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
        with self.assertRaises(ValueError):
            browser.png_size(stub)

        def fake_shot(_browser, _url, png, *_a, **_k):
            Path(png).write_bytes(b"\x89PNG\r\n\x1a\n\x00")
            return True

        with mock.patch.object(export_cards.browsermod, "screenshot", side_effect=fake_shot):
            made = export_cards.export(self.out / "wrapped.html", self.tmp / "short-cards", "chrome",
                                       keys=["intro", "total"])
        self.assertEqual(made, [])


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

    def test_square_images_are_1080_square(self):
        import export_cards
        made = export_cards.export(self.out / "wrapped.html", self.out / "sq", self.need_browser(),
                                   keys=["persona", "teammate"])
        if not made:
            self.skipTest("the browser on this machine could not take a screenshot")
        names = sorted(p.name for p in made)
        self.assertEqual(names, ["19-persona.png", "20-teammate.png", "persona-square.png", "teammate-square.png"])
        for p in made:
            want = (1080, 1080) if p.name.endswith("-square.png") else (1080, 1920)
            self.assertEqual(browser.png_size(p), want, p.name)

    def test_square_only_for_persona_and_teammate(self):
        import export_cards
        self.assertEqual(export_cards.SQUARE_CARDS, ("persona", "teammate"))
        jobs = export_cards.jobs(self.out / "wrapped.html", self.out / "cards", ["intro", "persona", "summary"])
        squares = [png.name for png, _, size in jobs if size == (1080, 1080)]
        self.assertEqual(squares, ["persona-square.png"])
        self.assertTrue(all("square=1" in url for png, url, size in jobs if size == (1080, 1080)))
        self.assertFalse(any("square=1" in url for png, url, size in jobs if size != (1080, 1080)))

    def test_full_export_clears_old_square_images(self):
        import export_cards
        out = self.out / "stale"
        out.mkdir(exist_ok=True)
        for name in ("persona-square.png", "03-old.png"):
            (out / name).write_bytes(b"old")
        export_cards.export(self.out / "wrapped.html", out, str(self.out / "no-such-browser.exe"))
        self.assertFalse((out / "persona-square.png").exists())
        self.assertFalse((out / "03-old.png").exists())

    def test_page_supports_square_film_mode(self):
        script = self.page.split("<script>")[-1]
        self.assertIn('params.has("square")', script)
        self.assertIn(".film.square", self.page)

    def test_square_keeps_all_card_text_inside_the_holo(self):
        # the teammate's why line once sat in a narrow column beside the holo and nearly ran off the square;
        # now every word that matters is inside the holo, which scales as one piece
        import re
        self.assertNotIn(".why", self.page)
        teammate = re.search(r'data-card="teammate".*?</section>', self.page, re.S).group(0)
        self.assertRegex(teammate, r'(?s)class="holo-in">.*class="holo-why">You: [^<]*<br>Them: ')

    def test_card_keys_come_from_the_page(self):
        import export_cards
        keys = export_cards.card_keys(self.page)
        self.assertEqual(len(keys), 22)
        self.assertEqual(keys[:2], ["intro", "total"])
        self.assertEqual(keys[-2:], ["nerd", "summary"])

    def test_video_plays_the_nerd_card_after_the_persona(self):
        cards = config.load(None, user_config=None)["video"]["cards"]
        self.assertEqual(cards[cards.index("persona") + 1], "nerd")

    def test_run_prints_the_cover_fact(self):
        import contextlib
        import io
        import run
        out = self.tmp / "run nerd"
        out.mkdir()
        shutil.copy(self.fx["config"], out / "wrapped.toml")
        shutil.copy(self.out / "answers.json", out / "answers.json")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = run.main(["--out-dir", str(out), "--claude-home", str(self.fx["claude_home"]),
                             "--no-card-images", "--no-open"])
        self.assertEqual(code, 0, buf.getvalue())
        facts = json.loads((out / "facts.json").read_text(encoding="utf-8"))
        lines = [ln for ln in buf.getvalue().splitlines() if ln.startswith("nerd:")]
        self.assertEqual(lines, [f'nerd:     {facts["nerd"][0]["id"]} ({len(facts["nerd"])} facts fired)'])

    def test_deck_script_keys_motion_and_empty_deck(self):
        script = self.page.split("<script>")[-1]
        # Space on a focused button presses it, and a focused field keeps its keys: the deck stands aside first
        self.assertIn('e.target.closest("button, a, input, textarea, select")', script)
        keydown = script[script.index('addEventListener("keydown"'):]
        self.assertLess(keydown.index("closest("), keydown.index("preventDefault"))
        self.assertIn('e.key === " "', keydown[:keydown.index("preventDefault")])
        # no smooth scrolling for people who ask for less motion
        self.assertIn('matchMedia("(prefers-reduced-motion: reduce)")', script)
        self.assertNotRegex(script, r'behavior:\s*instant \? "instant" : "smooth"')
        self.assertIn("calm.matches", script)
        # a page with no cards stops before it reads cards[0]
        self.assertIn("if (!cards.length)", script)
        self.assertLess(script.index("if (!cards.length)"), script.index("const setActive"))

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

    def test_ordered_lists_keep_their_numbers(self):
        h = self.br.md_to_html("3. third\n4. fourth\n")
        self.assertIn('<ol start="3"><li>third</li><li>fourth</li></ol>', h)
        h = self.br.md_to_html("1. one\n\n2. two\n\n3. three\n\nAfter.")
        self.assertIn("<ol><li>one</li><li>two</li><li>three</li></ol>", h)
        self.assertIn("<p>After.</p>", h)
        h = self.br.md_to_html("5. five\n\n   more of five\n\n6. six\n   - nested\n\n7. seven")
        self.assertEqual(h.count("<ol"), 1, h)
        self.assertIn('<ol start="5"><li>five more of five</li><li>six<ul><li>nested</li></ul></li><li>seven</li></ol>',
                      h)
        h = self.br.md_to_html("1. one\n\n- bullet\n")              # a different kind of list is a new list
        self.assertIn("<ol><li>one</li></ol>", h)
        self.assertIn("<ul><li>bullet</li></ul>", h)
        self.assertNotIn("start=", self.br.md_to_html("1. one\n2. two"))

    def test_headings_keep_a_trailing_hash_that_is_part_of_a_word(self):
        h = self.br.md_to_html("## Learned C#\n\n### F# and C# ##\n\n## Closed ##\n\n# Title #")
        for needle in ("<h2>Learned C#</h2>", "<h3>F# and C#</h3>", "<h2>Closed</h2>", "<h1>Title</h1>"):
            self.assertIn(needle, h)

    def test_fenced_code_is_code(self):
        h = self.br.md_to_html("Before.\n```sql\n## not a heading\n- not a list\n<b>x</b> & **y**\n\n1. no\n```\n"
                               "After.\n\n~~~\nplain\n~~~")
        self.assertIn('<pre><code>## not a heading\n- not a list\n&lt;b&gt;x&lt;/b&gt; &amp; **y**\n\n1. no'
                      '</code></pre>', h)
        self.assertIn("<pre><code>plain</code></pre>", h)
        for bad in ("<h2>", "<ul>", "<ol>", "<b>", "<strong>"):
            self.assertNotIn(bad, h)
        self.assertIn("<p>Before.</p>", h)
        self.assertIn("<p>After.</p>", h)
        self.assertIn("<pre><code>left open</code></pre>", self.br.md_to_html("```\nleft open"))

    def test_protocol_relative_links_are_text(self):
        for url in ("//evil.example/x", "/\\evil.example/x", "\\\\evil.example\\x"):
            h = self.br.md_to_html(f"[x]({url})")
            self.assertNotIn("<a ", h, url)
        for url in ("/docs/a", "./a", "../a", "notes/a.md", "#top", "https://example.com/a"):
            self.assertIn(f'<a href="{url}">', self.br.md_to_html(f"[x]({url})"), url)

    def test_snake_case_and_stars_survive(self):
        h = self.br.md_to_html("the load_ridership_data job, 2 * 3 * 4, and a_b_c")
        self.assertNotIn("<em>", h)
        self.assertIn("load_ridership_data", h)

    def test_numbers_page_is_verified(self):
        page = self.br.build(self.cfg, self.facts, self.answers, REVIEW_MD)
        result = verify.verify(page, self.facts, self.answers)
        self.assertEqual(result["problems"], [])
        self.assertGreater(result["claims"], 8)
        for needle in ("By the numbers", "Alex Taylor", "Data Engineer", "transit-pipeline", "size: Letter",
                       "co-written with Claude", "Claude Code sessions"):
            self.assertIn(needle, page)
        for needle in ("http://", "<link", "@import", "src=", "<script>alert"):
            self.assertNotIn(needle, page)
        tampered = page.replace(">27</b>", ">1,200</b>", 1)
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

    def test_brand_font_cannot_break_out_of_the_style(self):
        import copy
        cfg = copy.deepcopy(self.cfg)
        cfg["brand"]["font"] = 'Evil"}</style><script>alert(1)</script>{'
        page = self.br.build(cfg, self.facts, self.answers, "## Year in Summary\n")
        style = page.split("<style>")[1].split("</style>")[0]
        self.assertNotIn("<", style)
        self.assertNotIn("<script>alert", page)
        self.assertIn('font: 9pt "Evilstylescriptalert1script", system-ui', style)
        self.assertTrue(verify.verify(page, self.facts, self.answers)["ok"])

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


class TestScore(unittest.TestCase):
    def setUp(self):
        import score
        self.score = score

    def test_same_seed_same_bytes_other_seed_differs(self):
        a = self.score.render(3, 100, 2026)
        self.assertEqual(a, self.score.render(3, 100, 2026))
        self.assertNotEqual(a, self.score.render(3, 100, 7))

    def test_length_is_exact(self):
        import io
        import wave
        for seconds, rate in ((2.5, 32000), (3, 32000), (1.7, 22050)):
            with wave.open(io.BytesIO(self.score.render(seconds, 104.5, 1, rate=rate))) as w:
                self.assertEqual((w.getframerate(), w.getsampwidth()), (rate, 2))
                self.assertEqual(w.getnframes(), round(seconds * rate))

    def test_it_is_music_not_silence_and_does_not_clip(self):
        import array
        import io
        import wave
        with wave.open(io.BytesIO(self.score.render(2, 100, 3))) as w:
            pcm = array.array("h", w.readframes(w.getnframes()))
        self.assertGreater(max(pcm), 8000)
        self.assertLess(max(abs(x) for x in pcm), 32767)

    def test_silence(self):
        import io
        import wave
        with wave.open(io.BytesIO(self.score.silence(2))) as w:
            self.assertEqual(w.getnframes(), 64000)
            self.assertEqual(set(w.readframes(w.getnframes())), {0})


class TestVideoPlan(unittest.TestCase):
    def setUp(self):
        import build_video
        self.bv = build_video

    def test_ten_cards_in_thirty_seconds(self):
        p = self.bv.plan([f"c{i}" for i in range(10)], 30)
        self.assertEqual((p["per"], p["bpm"], p["beats"], p["frames"]), (3, 100, 5, 900))
        self.assertEqual(p["cuts"], [90, 180, 270, 360, 450, 540, 630, 720, 810])
        self.assertEqual(self.bv.tempo_for(3), (100, 5))

    def test_tempo_stays_in_range_when_it_can(self):
        for per in (1.0, 1.25, 1.5, 2, 2.4, 3, 30 / 7, 4.5, 6, 7.3):
            bpm, beats = self.bv.tempo_for(per)
            self.assertTrue(90 <= bpm <= 120, (per, bpm))
            self.assertAlmostEqual(beats * 60 / bpm, per)

    def test_range_widens_before_the_length_changes(self):
        bpm, beats = self.bv.tempo_for(1.4)            # nothing in 90-120 fits 1.4 s
        self.assertTrue(80 <= bpm <= 130 and not 90 <= bpm <= 120, bpm)
        self.assertAlmostEqual(beats * 60 / bpm, 1.4)
        p = self.bv.plan(["a", "b", "c", "d", "e"], 7)
        self.assertEqual((p["per"], p["seconds"], p["frames"]), (1.4, 7, 210))
        self.assertIsNone(self.bv.tempo_for(0.85))      # not even 80-130 fits
        p = self.bv.plan(["a", "b", "c", "d"], 3.4)
        self.assertNotEqual(p["per"], 0.85)
        self.assertAlmostEqual(p["beats"] * 60 / p["bpm"], p["per"])
        self.assertTrue(80 <= p["bpm"] <= 130)
        self.assertTrue(p["note"])

    def test_cuts_match_film_mode(self):
        import math
        p = self.bv.plan(["a", "b", "c", "d", "e", "f", "g"], 30)
        self.assertEqual(len(p["cuts"]), 6)
        index = [min(6, math.floor(f / 30 / p["per"] + 1e-9)) for f in range(p["frames"])]
        self.assertEqual([f for f in range(1, p["frames"]) if index[f] != index[f - 1]], p["cuts"])

    def test_too_short_or_no_cards_is_a_one_line_error(self):
        with self.assertRaises(self.bv.PlanError) as e:
            self.bv.plan([f"c{i}" for i in range(10)], 4)
        self.assertNotIn("\n", str(e.exception))
        self.assertIn("video.seconds", str(e.exception))
        with self.assertRaises(self.bv.PlanError):
            self.bv.plan([], 30)


class TestBuildVideo(OutputCase):
    def setUp(self):
        import build_video
        self.bv = build_video

    def run_main(self, out, *args, **patches):
        import contextlib
        import io
        from unittest import mock
        buf = io.StringIO()
        with contextlib.ExitStack() as stack:
            for name, value in patches.items():
                stack.enter_context(mock.patch.object(self.bv, name, value))
            stack.enter_context(contextlib.redirect_stdout(buf))
            stack.enter_context(contextlib.redirect_stderr(buf))
            code = self.bv.main(["--out-dir", str(out), *args])
        return code, buf.getvalue()

    def copy_out(self, name, toml_extra=""):
        out = self.tmp / name
        out.mkdir()
        for f in ("facts.json", "answers.json", "wrapped.html"):
            shutil.copy(self.out / f, out / f)
        (out / "wrapped.toml").write_text((self.out / "wrapped.toml").read_text(encoding="utf-8") + toml_extra,
                                          encoding="utf-8", newline="\n")
        return out

    def test_missing_tools_prints_install_commands(self):
        out = self.copy_out("video-no-tools")
        code, text = self.run_main(out, have_playwright=lambda: False, find_ffmpeg=lambda: None)
        self.assertNotEqual(code, 0)
        self.assertIn("pip install playwright", text)
        self.assertIn("ffmpeg", text)
        self.assertNotIn("Traceback", text)
        self.assertFalse((out / "wrapped.mp4").exists())

    def test_refuses_when_the_page_fails_verification(self):
        out = self.copy_out("video-tampered")
        page = (out / "wrapped.html").read_text(encoding="utf-8")
        facts = json.loads((out / "facts.json").read_text(encoding="utf-8"))
        facts["git"]["totals"]["commits"] += 1
        (out / "facts.json").write_text(json.dumps(facts), encoding="utf-8")
        self.assertFalse(verify.verify(page, facts, self.answers)["ok"])
        code, text = self.run_main(out)
        self.assertEqual(code, 1)
        self.assertIn("verif", text.lower())
        self.assertFalse((out / "wrapped.mp4").exists())

    def test_only_skipped_cards_or_too_short_is_one_line(self):
        for name, extra in (("video-skipped", '\n[video]\ncards = ["unreleased"]\n'),
                            ("video-short", "\n[video]\nseconds = 2\n")):
            out = self.copy_out(name, extra)
            page = (out / "wrapped.html").read_text(encoding="utf-8")
            if name == "video-skipped":     # make sure the card really is absent from the page
                page = page.replace('data-card="unreleased"', 'data-card="gone"')
                self.assertNotIn('data-card="unreleased"', page)
                (out / "wrapped.html").write_text(page, encoding="utf-8", newline="\n")
                code, text = self.run_main(out, verify_page=lambda *a: {"ok": True, "claims": 1, "problems": []})
            else:
                code, text = self.run_main(out)
            self.assertEqual(code, 1, text)
            self.assertNotIn("Traceback", text)
            self.assertEqual(len(text.strip().splitlines()), 1, text)

    def test_prints_a_link_and_opens_the_video_unless_told_not_to(self):
        from unittest import mock

        def fake_render(page_path, p, audio, mp4, ffmpeg):     # stands in for Playwright and ffmpeg
            mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42")

        for name, args, toml_extra, opens in (("video open", (), "", True),
                                              ("video no-open", ("--no-open",), "", False),
                                              ("video open off", (), "\n[outputs]\nopen = false\n", False)):
            with self.subTest(name=name):
                out = self.copy_out(name, toml_extra + '\n[video]\nseconds = 2\ncards = ["intro", "total"]\n')
                link = (out / "wrapped.mp4").resolve().as_uri()
                with mock.patch("webbrowser.open", return_value=True) as opened:
                    code, text = self.run_main(out, *args, render=fake_render, have_playwright=lambda: True,
                                               find_ffmpeg=lambda: "ffmpeg")
                self.assertEqual(code, 0, text)
                self.assertIn(f"link:     {link}", text)
                if opens:
                    opened.assert_called_once_with(link)
                else:
                    opened.assert_not_called()

    def test_switched_off_builds_nothing(self):
        out = self.copy_out("video-off", "\n[outputs]\nvideo = false\n")
        code, text = self.run_main(out)
        self.assertEqual(code, 0)
        self.assertIn("switched off", text)

    def test_renders_a_short_video(self):
        if not self.bv.have_playwright() or not self.bv.find_ffmpeg():
            self.skipTest("Playwright or ffmpeg is not installed")
        from unittest import mock
        out = self.copy_out("video render é", '\n[video]\nseconds = 2\ncards = ["intro", "total"]\n')
        with mock.patch("webbrowser.open", return_value=True) as opened:
            code, text = self.run_main(out, "--no-open")
        # skip only when the browser cannot launch or navigate here; a frame mismatch, an ffmpeg failure or any
        # other render error is a real failure
        if code != 0 and ("could not start" in text or "the browser failed" in text):
            self.skipTest("Playwright could not start or drive a browser here: " + text.strip())
        self.assertEqual(code, 0, text)
        mp4 = out / "wrapped.mp4"
        self.assertTrue(mp4.is_file())
        self.assertIn(f"link:     {mp4.resolve().as_uri()}", text)
        opened.assert_not_called()
        self.assertEqual(mp4.read_bytes()[4:8], b"ftyp")
        ffmpeg = Path(self.bv.find_ffmpeg())
        probe = ffmpeg.with_name("ffprobe" + ffmpeg.suffix)
        probe = str(probe) if probe.is_file() else shutil.which("ffprobe")
        if not probe:
            self.skipTest("video rendered, but ffprobe is not installed to check its codecs")
        import subprocess
        info = json.loads(subprocess.run(
            [probe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(mp4)],
            capture_output=True, text=True, check=True).stdout)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        a = next(s for s in info["streams"] if s["codec_type"] == "audio")
        self.assertEqual((v["codec_name"], v["width"], v["height"], v["pix_fmt"]), ("h264", 1080, 1920, "yuv420p"))
        self.assertEqual(a["codec_name"], "aac")
        self.assertAlmostEqual(float(info["format"]["duration"]), 2, delta=0.1)


if __name__ == "__main__":
    unittest.main()
