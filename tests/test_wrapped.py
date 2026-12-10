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
import nerd  # noqa: E402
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
        self.assertEqual(result["cards"], 22)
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
        self.assertEqual(skipped, {"claude", "collaborator", "instruments", "models", "tokens", "setup", "unreleased"})
        self.assertNotIn("Sam", page)
        self.assertNotIn("transit-pipeline", page)
        self.assertIn("Project A", page)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def card(self, page, key):
        import re
        m = re.search(rf'<section class="[^"]*" data-card="{key}".*?</section>', page, re.S)
        return m.group(0) if m else None

    def test_default_order(self):
        _, report, *_ = self.make()
        self.assertEqual([r["card"] for r in report], [
            "intro", "total", "projects", "genres", "busiest_month", "clock", "streak", "glow_up", "quality",
            "claude", "instruments", "models", "tokens", "setup", "collaborator", "biggest_hit", "unreleased",
            "tracklist", "persona", "teammate", "nerd", "summary"])

    def test_cover_layout(self):
        page, _, facts, answers = self.make()
        cover = self.card(page, "intro")
        for needle in ("{", "/wrapped", "}", "2026", "Busiest week", "Top projects", "Top tools", "Alex Taylor",
                       "Data Engineer", "peak hour"):
            self.assertIn(needle, cover)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_cover_shows_rarest_fact(self):
        page, _, facts, _ = self.make()
        self.assertIn(f'data-fact="{facts["nerd"][0]["id"]}"', self.card(page, "intro"))

    def test_nerd_card_lists_top_five(self):
        page, _, facts, _ = self.make()
        self.assertEqual(self.card(page, "nerd").count('class="fact"'), min(5, len(facts["nerd"])))

    def test_cover_strict(self):
        page, _, facts, answers = self.make(privacy={"preset": "strict"})
        cover = self.card(page, "intro")
        self.assertIn("active days", cover)
        self.assertIn("Top areas", cover)
        self.assertNotIn("Claude", cover)
        self.assertNotIn("transit-pipeline", cover)
        self.assertFalse({f["id"] for f in facts["nerd"]} & nerd.CLAUDE_FACTS)

    def test_old_facts_without_nerd_or_weeks(self):
        page, report, facts, answers = self.make()
        old = copy.deepcopy(facts); old.pop("nerd"); old["git"]["totals"].pop("by_week")  # noqa: E702
        page, report = build_wrapped.build(config.load(self.fx["config"], user_config=None), old, answers)
        self.assertIn({"card": "nerd", "built": False}, [{k: r[k] for k in ("card", "built")} for r in report])
        self.assertNotIn("Busiest week", self.card(page, "intro"))
        self.assertTrue(verify.verify(page, old, answers)["ok"])

    def test_year_tag_non_calendar_window(self):
        page, _, facts, answers = self.make(window={"start": "2025-07-01", "end": "2026-06-30", "timezone": "UTC"})
        self.assertIn("2025–26", self.card(page, "intro"))
        # not "this year" for a window that isn't one
        self.assertNotIn("this year", self.card(page, "total"))
        self.assertIn("from Jul 1 to Jun 30.", self.card(page, "total"))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])
        page, _, facts, answers = self.make()
        self.assertIn("in 2026.", self.card(page, "total"))      # the year by name, never "this year"
        self.assertNotIn("this year", page)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_claude_cards_say_when_their_history_starts(self):
        # the fixture's Claude history starts Mar 3, two months into the year: git covers more, so the cards say so
        page, _, facts, answers = self.make()
        for key in ("claude", "instruments", "models", "tokens"):
            self.assertIn("Since Mar 3", self.card(page, key), key)
        self.assertIn("Your models", self.card(page, "models"))
        self.assertNotIn("Since Mar 3", self.card(page, "total"))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])
        # within a month of the window's start it is just when they started, so no note
        page, _, facts, answers = self.make(window={"start": "2026-03-01", "end": "2026-12-31", "timezone": "UTC"})
        self.assertNotIn("Since Mar 3", page)
        self.assertIn("Your year by model", self.card(page, "models"))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_graph_is_the_same_size_whatever_the_window_length(self):
        # the viewBox (so the rendered height and the label's size) must not follow the number of weeks
        import re
        boxes = {}
        for name, start, end in (("year", "2026-01-01", "2026-12-31"), ("13 weeks", "2026-03-01", "2026-05-31"),
                                 ("3 years", "2024-01-01", "2026-12-31")):
            page, _, facts, answers = self.make(window={"start": start, "end": end, "timezone": "UTC"})
            cover = self.card(page, "intro")
            self.assertIn("Busiest week", cover, name)
            boxes[name] = re.search(r'<div class="wgraph"><svg viewBox="([^"]+)"', cover).group(1)
            self.assertTrue(verify.verify(page, facts, answers)["ok"], name)
        self.assertEqual(len(set(boxes.values())), 1, boxes)

    def test_busiest_week_label_is_claimed_and_checked(self):
        import calendar
        import datetime as dt
        import re
        page, _, facts, answers = self.make()
        weeks = facts["git"]["totals"]["by_week"]
        monday = None
        for k in sorted(weeks):                      # the busiest week; a tie goes to the earlier week
            if monday is None or weeks[k] > weeks[monday]:
                monday = k
        d, n = dt.date.fromisoformat(monday), weeks[monday]
        label = f"{calendar.month_abbr[d.month]} {d.day}: {n}"
        self.assertIn(f"Busiest week, {label}", self.plain(self.card(page, "intro")))
        claims = json.loads(re.search(r'id="wrapped-claims">(.*?)</script>', page, re.S).group(1))
        paths = {(c["card"], c["path"]) for c in claims}
        self.assertIn(("intro", f"git.totals.by_week.{monday}"), paths)
        self.assertIn(("intro", "nerd.0.values.word"), paths)          # the fixture's rarest fact is a hex word
        tampered = page.replace(f"{label}<", f"{calendar.month_abbr[d.month]} {d.day}: {n + 40}<", 1)
        self.assertNotEqual(tampered, page)
        self.assertFalse(verify.verify(tampered, facts, answers)["ok"])

    def test_cover_and_persona_card_share_the_persona_line(self):
        page, *_ = self.make()
        line = "Steady pace, one main repo, small commits."
        self.assertIn(line, self.card(page, "persona"))
        self.assertIn(line, self.card(page, "intro"))
        self.assertIn("Methodical Pipeline Builder", self.plain(self.card(page, "intro")))

    def test_cover_persona_line_keeps_to_two_lines(self):
        # the longest style line with 3-digit active days still says them; with 4 digits the line would need a
        # third line on the cover, so the day sentence goes, and so does its claim
        import re
        _, _, facts, answers = self.make()
        for days, shown in ((248, True), (1095, False)):
            with self.subTest(days=days):
                f = copy.deepcopy(facts)
                f["git"]["totals"]["active_days"] = days
                page, _, _ = self.build_quiet(self.cfg(), f, answers)
                line = re.search(r'<p class="pwin-line"[^>]*>(.*?)</p>', self.card(page, "intro")).group(1)
                self.assertTrue(line.startswith("Steady pace, one main repo, small commits."))
                self.assertEqual("active days" in line, shown)
                claims = json.loads(re.search(r'id="wrapped-claims">(.*?)</script>', page, re.S).group(1))
                cover_paths = [c["path"] for c in claims if c["card"] == "intro"]
                self.assertEqual("git.totals.active_days" in cover_paths, shown)
                self.assertTrue(verify.verify(page, f, answers)["ok"])

    def test_long_fact_lines_get_smaller_type(self):
        import re
        _, _, facts, answers = self.make()
        f = copy.deepcopy(facts)
        short = {"id": "lunch", "tier": "common", "rarity": 10, "values": {"n": 12}}
        long = {"id": "bash_runs", "tier": "common", "rarity": 10,
                "values": {"uses": 48120, "tool": "plugin_playwright_browser-automation-server (MCP)"}}
        sizes = {}
        for name, entry in (("short", short), ("long", long)):
            f["nerd"] = [entry]
            page, _, _ = self.build_quiet(self.cfg(), f, answers)
            cover = self.card(page, "intro")
            sizes[name] = float(re.search(r'class="fact-line" style="font-size:([\d.]+)cqw"', cover).group(1))
            self.assertTrue(verify.verify(page, f, answers)["ok"])
        self.assertEqual(sizes["short"], 3.7)
        self.assertLess(sizes["long"], sizes["short"])
        # a text value may wrap; numbers stay whole
        self.assertIn('<span class="v vt">plugin_playwright_browser-automation-server (MCP)</span>', cover)
        self.assertIn('<b class="fact-value" style="--len:6">48,120</b>', cover)

    def test_cover_without_persona_leaves_the_window_out(self):
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        del facts["persona"]
        page, _, _ = self.build_quiet(self.cfg(), facts, answers)
        self.assertNotIn('class="pwin"', self.card(page, "intro"))
        self.assertIn("Busiest week", self.card(page, "intro"))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_nerd_card_under_strict_and_with_only_the_fallback(self):
        page, _, facts, answers = self.make(privacy={"preset": "strict"})
        self.assertNotIn("Claude", self.card(page, "nerd"))
        facts = copy.deepcopy(facts)
        facts["nerd"] = [f for f in facts["nerd"] if f["id"] == "binary"]
        page, _, _ = self.build_quiet(self.cfg(privacy={"preset": "strict"}), facts, answers)
        self.assertEqual(self.card(page, "nerd").count('class="fact"'), 1)
        self.assertIn('data-fact="binary"', self.card(page, "intro"))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_no_commits_skips_the_nerd_card_and_keeps_the_cover(self):
        page, report, facts, answers = self.make(identity={"names": ["Nobody Here"], "emails": []})
        reasons = {r["card"]: r["reason"] for r in report if not r["built"]}
        self.assertIn("nerd", reasons)
        self.assertNotIn("intro", reasons)
        self.assertNotIn("Busiest week", self.card(page, "intro"))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_every_fact_wording_renders_and_verifies(self):
        import re
        _, _, facts, answers = self.make()
        for key, (tier, (vkey, vfmt), tmpl) in nerd.FACTS.items():
            with self.subTest(fact=key):
                values = {name: sample_value(name, fmt)
                          for name, fmt in [(vkey, vfmt)] + re.findall(r"\{(\w+):(\w+)\}", tmpl)}
                entry = {"id": key.split(".")[0], "tier": tier, "rarity": 10, "values": values}
                if "." in key:
                    entry["template"] = key
                f = copy.deepcopy(facts)
                f["nerd"] = [entry]
                page, _, _ = self.build_quiet(self.cfg(), f, answers)
                self.assertIn(f'data-fact="{entry["id"]}"', self.card(page, "nerd"))
                self.assertEqual(verify.verify(page, f, answers)["problems"], [])

    def test_new_cards_show_their_facts(self):
        page, _, facts, _ = self.make()
        self.assertIn("1 h", self.card(page, "streak"))
        self.assertIn("MCP", self.card(page, "instruments"))
        self.assertIn("haiku-5-5", self.card(page, "models"))
        self.assertNotIn("20261001", page)
        self.assertNotIn("claude-opus", page)
        tokens = self.card(page, "tokens")
        for text in ("2.1", "novels", "120,000", "330", "251K"):
            self.assertIn(text, tokens)
        self.assertIn("2.1.300", self.card(page, "setup"))

    def test_clock_and_persona_use_the_same_fact(self):
        page, _, facts, _ = self.make()
        clock = facts["git"]["totals"]["clock"]
        part = clock["parts"][clock["top"]]
        self.assertEqual(part["key"], "evening")        # the fixture's commits, read on a UTC clock
        self.assertIn("Evening<br>shift", self.card(page, "clock"))
        self.assertIn("Evening shift", self.card(page, "persona"))
        self.assertIn("5 pm to 9 pm", self.card(page, "clock"))

    @staticmethod
    def plain(card):
        """The card's visible words, tags removed, so a sentence can be checked whole."""
        import re
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", card))

    def test_persona_card_explains_each_measure_in_plain_words(self):
        page, _, facts, answers = self.make()
        card = self.card(page, "persona")
        self.assertIn("Methodical", card)
        self.assertIn("Pipeline Builder", card)
        self.assertIn('class="holo"', card)
        self.assertIn("<title>An ant in a hard hat</title>", card)
        self.assertIn("Steady pace, one main repo, small commits.", card)
        text = self.plain(card)
        # each trait, the number that earned it, and the cut-off, as one sentence anyone can follow
        p = facts["persona"]
        for sentence in (f"Steady. Your {p['busiest_days']} busiest days (of {p['active_days']}) held 33% of your "
                         "commits. Half or more is bursty.",
                         "Focused. 93% of your commits were in one repo. 60% or more is focused.",
                         "Small. You typically change 1 file per commit. 2 or fewer files is small."):
            self.assertIn(sentence, text)
        self.assertNotIn("just", text)
        # only what explains the animal: no tests or Claude stats on this card
        self.assertNotIn("Claude", text)
        self.assertNotIn("tests", text.lower())
        self.assertIn("2026", card)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_persona_wording_follows_the_other_side_of_each_cut_off(self):
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        facts["persona"].update(style={"rhythm": "bursty", "range": "roaming", "size": "big"},
                                rhythm_share=0.62, range_share=0.4, files_per_commit=3.5)
        page, _, _ = self.build_quiet(self.cfg(), facts, answers)
        text = self.plain(self.card(page, "persona"))
        p = facts["persona"]
        for sentence in (f"Bursty. Your {p['busiest_days']} busiest days (of {p['active_days']}) held 62% of your "
                         "commits. Half or more is bursty.",
                         "Roaming. 40% of your commits were in one repo. 60% or more is focused.",
                         "Big. You typically change 3.5 files per commit. 2 or fewer files is small."):
            self.assertIn(sentence, text)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_persona_says_just_when_a_measure_is_near_its_cut_off(self):
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        facts["persona"].update(rhythm_share=0.49, near={"rhythm": True, "range": False, "size": False})
        page, _, _ = self.build_quiet(self.cfg(), facts, answers)
        text = self.plain(self.card(page, "persona"))
        self.assertIn("Steady, just. Your", text)
        self.assertIn("Focused. 93%", text)
        self.assertNotIn("Small, just.", text)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_a_share_just_under_its_cut_off_never_rounds_up_to_it(self):
        # 99 of 199 is 49.7%: rounding would print "Steady ... 50% ... Half or more is bursty"
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        facts["persona"].update(style={"rhythm": "steady", "range": "roaming", "size": "small"},
                                rhythm_share=0.4975, range_share=0.596)
        page, _, _ = self.build_quiet(self.cfg(), facts, answers)
        text = self.plain(self.card(page, "persona"))
        self.assertIn("held 49% of your commits", text)
        self.assertIn("59% of your commits were in one repo", text)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_persona_plurals_for_one_day_and_fractional_files(self):
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        facts["persona"].update(busiest_days=1, active_days=3, files_per_commit=1.5)
        page, _, _ = self.build_quiet(self.cfg(), facts, answers)
        text = self.plain(self.card(page, "persona"))
        self.assertIn("Your busiest day (of 3) held", text)
        self.assertIn("You typically change 1.5 files per commit.", text)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_persona_facts_without_day_counts_still_build(self):
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        for k in ("busiest_days", "active_days", "near"):
            facts["persona"].pop(k, None)
        page, _, _ = self.build_quiet(self.cfg(), facts, answers)
        self.assertIn("Your busiest days held 33% of your commits.", self.plain(self.card(page, "persona")))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_persona_card_builds_under_strict(self):
        page, _, facts, answers = self.make(privacy={"preset": "strict"})
        self.assertIn("or more is focused", self.plain(self.card(page, "persona")))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_teammate_is_named_by_what_they_bring(self):
        import re
        page, _, facts, answers = self.make()
        card = self.card(page, "teammate")
        text = self.plain(card)
        self.assertIn("The Tester", text)
        self.assertNotIn("Many-armed", text)
        self.assertIn("You: small, steady changes in one repo.", text)
        self.assertIn("Them: big, bursty changes across many repos, and they love tests (yours: 7%).", text)
        claims = json.loads(re.search(r'id="wrapped-claims">(.*?)</script>', page, re.S).group(1))
        self.assertIn(("teammate", "persona.teammate.value", "7%"),
                      {(c["card"], c["path"], c["shown"]) for c in claims})
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_teammate_complement_reason_quotes_your_top_area(self):
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        facts["persona"]["teammate"].update(area="CI & Config", noun="Systems Tuner", gear="wrench",
                                            reason="complement", value=None)
        page, _, _ = self.build_quiet(self.cfg(), facts, answers)
        text = self.plain(self.card(page, "teammate"))
        self.assertIn("The Systems Tuner", text)
        share = round(facts["persona"]["area_share"] * 100)
        self.assertIn(f"and they bring CI &amp; Config (you: {share}% Python).", text)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_hatchling_says_it_is_new(self):
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        facts["persona"].update(animal="hatchling", word="Fresh")
        facts["git"]["totals"]["active_days"] = 7
        page, _, _ = self.build_quiet(self.cfg(), facts, answers)
        self.assertIn("Just hatched: 7 active days.", self.card(page, "persona"))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_cat_says_it_cannot_be_sorted(self):
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        facts["persona"].update(animal="cat", word="Unbothered")
        page, _, _ = self.build_quiet(self.cfg(), facts, answers)
        self.assertIn("On the line on all three: impossible to sort.", self.card(page, "persona"))

    def test_tampered_persona_share_fails_verification(self):
        page, _, facts, answers = self.make()
        self.assertIn("<b>93%</b>", self.card(page, "persona"))
        tampered = page.replace("<b>93%</b>", "<b>83%</b>", 1)
        self.assertFalse(verify.verify(tampered, facts, answers)["ok"])
        tampered = page.replace("<b>60%</b> or more is focused", "<b>70%</b> or more is focused", 1)
        self.assertNotEqual(tampered, page)
        self.assertFalse(verify.verify(tampered, facts, answers)["ok"])
        facts = copy.deepcopy(facts)
        facts["persona"]["range_share"] = 0.5
        self.assertFalse(verify.verify(page, facts, answers)["ok"])

    def test_schema_2_facts_skip_both_cards_with_a_reason(self):
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        del facts["persona"]
        page, report, _ = self.build_quiet(self.cfg(), facts, answers)
        reasons = {r["card"]: r["reason"] for r in report if not r["built"]}
        self.assertEqual(set(reasons), {"persona", "teammate"})
        self.assertIn("rerun", reasons["persona"])
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_principle_moved_to_summary(self):
        page, *_ = self.make()
        self.assertNotIn('class="quote"', self.card(page, "persona"))
        self.assertIn('class="quote"', self.card(page, "summary"))

    def test_no_repo_label_on_either_card_under_alias(self):
        page, *_ = self.make(privacy={"repo_names": "alias"})
        real, *_ = self.make()
        for key in ("persona", "teammate"):
            for label in ("transit-pipeline", "dashboards", "Project A", "Project B"):
                self.assertNotIn(label, self.card(page, key))
                self.assertNotIn(label, self.card(real, key))

    def test_peak_label_is_anchored_inside_the_strip_at_its_ends(self):
        # a label centred on the first or last bar is clipped by the card: "12 am peak" rendered as "2 am peak"
        import re
        _, _, facts, answers = self.make()
        for hour, edge in ((0, "first"), (1, "first"), (12, None), (22, "last"), (23, "last")):
            with self.subTest(hour=hour):
                f = copy.deepcopy(facts)
                f["persona"]["peak_hour"] = hour
                page, _, _ = self.build_quiet(self.cfg(), f, answers)
                cls = re.search(r'<div class="(peak[^"]*)"><em>', self.card(page, "persona")).group(1)
                self.assertEqual(cls, f"peak {edge}" if edge else "peak")

    def test_hours_strip_labels_the_persona_peak_hour(self):
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        facts["persona"]["peak_hour"] = 21
        facts["git"]["totals"]["by_hour"]["21"] = 1
        page, _, _ = self.build_quiet(self.cfg(), facts, answers)
        card = self.card(page, "persona")
        self.assertIn("9 pm peak", card)
        self.assertIn("Busiest hour in your evening: 9 pm", card)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_new_cards_are_skipped_without_their_data(self):
        _, report, *_ = self.make(privacy={"loose_ends": False, "claude_usage": False})
        reasons = {r["card"]: r["reason"] for r in report if not r["built"]}
        self.assertEqual(set(reasons), {"claude", "instruments", "models", "tokens", "setup", "unreleased"})
        self.assertTrue(all(reasons.values()))
        # no commits at all: nothing is invented, and nothing divides by zero
        page, report, facts, answers = self.make(identity={"names": ["Nobody Here"], "emails": []})
        skipped = {r["card"] for r in report if not r["built"]}
        self.assertTrue({"clock", "streak", "total", "persona", "teammate"} <= skipped)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_counts_only_cards_never_name_things(self):
        page, *_ = self.make(privacy={"preset": "open"})
        self.assertNotIn("feature/unfinished", page)
        self.assertNotIn("unfinished", self.card(page, "unreleased"))
        for name in ("reviewer", "planner", "ship", "wrapped", "superpowers"):
            self.assertNotIn(name, self.card(page, "setup").lower())

    def test_alias_hides_mcp_server_names(self):
        page, _, facts, answers = self.make(privacy={"repo_names": "alias"})
        self.assertIn("MCP server 1", self.card(page, "instruments"))
        # the style holds only settings and CSS (where "linear-gradient" draws the frame), never facts
        outside_style = page.split("<style>")[0] + page.split("</style>")[1]
        self.assertNotIn("github", outside_style)
        self.assertNotIn("linear", outside_style)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_new_settings_are_validated(self):
        for bad in ({"video": {"cards": ["nope"]}}, {"review": {"paper": "B5"}}, {"video": {"seconds": 0}}):
            with self.assertRaises(config.ConfigError):
                self.make(**bad)
        cfg = config.load(None, user_config=None)
        self.assertEqual(cfg["review"]["paper"], "Letter")
        self.assertTrue(cfg["outputs"]["card_images"])
        self.assertEqual(cfg["video"]["cards"], ["intro", "total", "projects", "genres", "busiest_month", "clock",
                                                 "claude", "instruments", "persona", "nerd", "teammate",
                                                 "summary"])

    def test_duplicate_video_cards_are_rejected(self):
        with self.assertRaises(config.ConfigError) as ctx:
            self.make(video={"cards": ["intro", "total", "intro"]})
        self.assertIn("video.cards", str(ctx.exception))
        self.assertNotIn("\n", str(ctx.exception))

    def test_summary_counts_take_the_singular(self):
        cfg = config.load(self.fx["config"], overrides={"window": {"timezone": "UTC"}}, user_config=None)
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        facts["git"]["totals"]["claude_assisted_commits"] = 1
        facts["git"]["totals"]["commits_touching_tests"] = 1
        page, _ = build_wrapped.build(cfg, facts, answers)
        summary = self.card(page, "summary")
        self.assertIn("<span>commit touching tests</span>", summary)
        self.assertIn("<span>commit co-written with Claude</span>", summary)
        self.assertNotIn("commits touching tests", summary)
        self.assertNotIn("commits co-written with Claude", summary)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_unreleased_skip_reason_names_the_real_cause(self):
        cfg = config.load(self.fx["config"], overrides={"window": {"timezone": "UTC"}}, user_config=None)
        _, report, *_ = self.make(privacy={"loose_ends": False})
        reasons = {r["card"]: r["reason"] for r in report if not r["built"]}
        self.assertIn("privacy.loose_ends", reasons["unreleased"])
        _, _, facts, answers = self.make()
        facts = copy.deepcopy(facts)
        facts["git"]["loose_ends"]["repos"] = 0
        _, report = build_wrapped.build(cfg, facts, answers)
        reasons = {r["card"]: r["reason"] for r in report if not r["built"]}
        self.assertNotIn("switched off", reasons["unreleased"])

    def test_user_can_cut_cards(self):
        page, report, *_ = self.make(outputs={"cards": ["intro", "total", "summary"]})
        self.assertEqual([r["card"] for r in report], ["intro", "total", "summary"])
        self.assertEqual(page.count('<section class="card'), 3)

    def test_verify_catches_hand_edited_number(self):
        page, _, facts, answers = self.make()
        tampered = page.replace("27</p>", "1,200</p>", 1)
        self.assertNotEqual(tampered, page)
        result = verify.verify(tampered, facts, answers)
        self.assertFalse(result["ok"])

    def test_verify_counts_each_number_and_matches_whole_numbers(self):
        def page(card_html: str, claims: list[dict]) -> str:
            return (f'<html><body><section data-card="c">{card_html}</section>'
                    f'<script type="application/json" id="wrapped-claims">{json.dumps(claims)}</script>'
                    f'</body></html>')
        facts = {"git": {"totals": {"commits": 312}, "repo_count": 1}}
        claims = [{"card": "c", "source": "facts", "path": "git.totals.commits", "fmt": "int", "shown": "312"},
                  {"card": "c", "source": "facts", "path": "git.repo_count", "fmt": "int", "shown": "1"}]
        self.assertTrue(verify.verify(page("312 commits across 1 repo", claims), facts, {})["ok"])
        # one 312 is backed, not two; and the claimed "1" is not inside "312"
        bad = verify.verify(page("312 commits across 312 repos", claims), facts, {})
        self.assertFalse(bad["ok"])
        self.assertTrue(any('"1"' in p and "not on the card" in p for p in bad["problems"]), bad["problems"])
        self.assertTrue(any('"312"' in p and "not backed" in p for p in bad["problems"]), bad["problems"])
        # a number between cards has no claim that could back it
        outside = page("312 commits across 1 repo", claims).replace("<script", "<div>9000 commits</div><script")
        self.assertFalse(verify.verify(outside, facts, {})["ok"])

    def test_quality_card_never_says_0_percent_beside_a_test_commit(self):
        _, _, facts, answers = self.make()
        for n, share, label, lit in ((1, 1 / 300, "under 1%", 1), (299, 299 / 300, "over 99%", 99)):
            f = copy.deepcopy(facts)
            f["git"]["totals"].update(commits_touching_tests=n, test_commit_share=share)
            page, _ = build_wrapped.build(self.cfg(outputs={"cards": ["quality"]}), f, answers)
            card = page.split('data-card="quality"')[1].split("</section>")[0]
            self.assertIn(f'<span class="pop">{label}</span>', card)
            self.assertEqual(card.count('<i class="on">'), lit)
            self.assertEqual(verify.verify(page, f, answers)["problems"], [])

    def test_verify_whole_number_matching(self):
        self.assertTrue(verify.on_card("1", "across 1 repo"))
        self.assertFalse(verify.on_card("1", "across 312 repos"))
        self.assertFalse(verify.on_card("2.1", "12.15 novels"))
        self.assertTrue(verify.on_card("2.1", "2.1 novels."))
        self.assertTrue(verify.on_card("45 min", "a 45 min sitting"))
        self.assertTrue(verify.on_card("1,200", "1,200 commits"))
        self.assertFalse(verify.on_card("200", "1,200 commits"))

    def cfg(self, **over):
        over.setdefault("window", {"timezone": "UTC"})
        return config.load(self.fx["config"], overrides=over, user_config=None)

    def test_verify_decodes_entities_once(self):
        _, _, facts, _ = self.make()
        facts = copy.deepcopy(facts)
        facts["git"]["repos"][0]["label"] = "Data&registry"
        answers = copy.deepcopy(self.answers)
        answers["biggest_hit"]["title"] = "a &lt; b & c"
        answers["glow_up"]["label"] = "R&D time &amp; more"
        page, _ = build_wrapped.build(self.cfg(), facts, answers)
        self.assertIn("Data&amp;registry", page)
        self.assertEqual(verify.verify(page, facts, answers)["problems"], [])

    @staticmethod
    def with_claims(page, edit):
        import re
        m = re.search(r'id="wrapped-claims">(.*?)</script>', page, re.S)
        claims = json.loads(m.group(1))
        edit(claims)
        return page[:m.start(1)] + json.dumps(claims).replace("<", "\\u003c") + page[m.end(1):]

    def test_verify_allows_only_the_builders_defaults(self):
        # the builder's own defaults still pass: an unlabelled glow-up, a hit with no detail, a month with no commits
        _, _, facts, _ = self.make()
        facts = copy.deepcopy(facts)
        months = facts["git"]["totals"]["by_month"]
        quiet = next(m for m, n in months.items() if n)
        del months[quiet]
        answers = copy.deepcopy(self.answers)
        answers["glow_up"].pop("label", None)
        answers["biggest_hit"].pop("detail", None)
        page, _ = build_wrapped.build(self.cfg(), facts, answers)
        self.assertTrue(any(c.get("default") == 0 for c in json.loads(
            page.split('id="wrapped-claims">')[1].split("</script>")[0])))
        self.assertEqual(verify.verify(page, facts, answers)["problems"], [])

        # a made-up number "backed" by a claim whose value only comes from the page's own default
        added = page.replace('<p class="say">You made</p>', '<p class="say">You made 999</p>', 1)
        self.assertFalse(verify.verify(added, facts, answers)["ok"])
        for path, default in (("git.totals.made_up", 999), ("git.totals.by_month.1999-01", 999),
                              ("git.totals.made_up", 0)):
            forged = self.with_claims(added, lambda cs: cs.append(
                {"card": "total", "source": "facts", "path": path, "fmt": "int", "shown": f"{default:,}",
                 "default": default}))
            if default == 0:
                forged = forged.replace("You made 999", "You made 0")
            self.assertFalse(verify.verify(forged, facts, answers)["ok"], path)
        # a default on a path that exists is ignored: the real value wins
        forged = self.with_claims(page, lambda cs: [c.update(default=0) for c in cs if c["path"] == "git.totals.commits"])
        self.assertFalse(verify.verify(forged, facts, answers)["ok"])

    def test_ordinals_are_only_position_numbers(self):
        page, _, facts, answers = self.make()
        self.assertTrue(verify.verify(page, facts, answers)["ok"])
        made = '<p class="say">You made</p>'
        rank = '<span class="rank-no" data-ordinal>1</span>'
        for tampered in (
                page.replace(made, '<p class="say">You made <span data-ordinal>1,200</span></p>', 1),
                page.replace(made, '<p class="say">You made <b data-ordinal>1,200</b></p>', 1),
                page.replace(made, '<p class="say">You made <span data-ordinal>2024</span></p>', 1),
                page.replace(made, '<p class="say">You made <span data-ordinal>7 of 900</span></p>', 1),
                page.replace(made, '<p class="say">You made <span data-ordinal><span>3</span>40</span></p>', 1),
                page.replace(made, '<p class="say">You made <span data-ordinal>3</p>', 1).replace(
                    "Only commits you authored", "Only 4,000 commits you authored", 1),
                page.replace(rank, rank + '<span data-ordinal>250</span>', 1)):
            self.assertNotEqual(tampered, page)
            self.assertFalse(verify.verify(tampered, facts, answers)["ok"])

    def build_quiet(self, cfg, facts, answers):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            page, report = build_wrapped.build(cfg, facts, answers)
        return page, report, buf.getvalue()

    def test_long_free_text_shrinks_and_warns(self):
        import re
        _, _, facts, _ = self.make()
        answers = copy.deepcopy(self.answers)
        page, report, out = self.build_quiet(self.cfg(), facts, answers)
        self.assertEqual(out, "")
        self.assertFalse(any(r.get("warnings") for r in report))

        def size(card, pattern):
            return float(re.search(pattern, self.card(page, card)).group(1))

        hit_short = size("biggest_hit", r'class="say push" style="font-size:([\d.]+)cqw"')
        quote_short = size("summary", r'class="quote" style="font-size:([\d.]+)cqw"')
        answers["biggest_hit"]["detail"] = "Cut the nightly load from forty minutes to six, then kept going. " * 3
        answers["principle"] = "Measure it twice, ship it once, and write down why you did it that way. " * 2
        page, report, out = self.build_quiet(self.cfg(), facts, answers)
        self.assertLess(size("biggest_hit", r'class="say push" style="font-size:([\d.]+)cqw"'), hit_short)
        self.assertLess(size("summary", r'class="quote" style="font-size:([\d.]+)cqw"'), quote_short)
        self.assertEqual(out, "")                    # shrunk to fit: no warning yet
        self.assertTrue(verify.verify(page, facts, answers)["ok"])
        answers["biggest_hit"]["detail"] = "word " * 120
        answers["principle"] = "rule " * 120
        page, report, out = self.build_quiet(self.cfg(), facts, answers)
        warned = {r["card"]: r["warnings"] for r in report if r.get("warnings")}
        self.assertEqual(set(warned), {"biggest_hit", "summary"})
        self.assertIn("biggest_hit.detail", warned["biggest_hit"][0])
        self.assertIn("principle", warned["summary"][0])
        self.assertEqual(len(out.strip().splitlines()), 2)
        self.assertTrue(all(line.startswith("warning:") for line in out.strip().splitlines()))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_whitespace_only_text_is_missing(self):
        _, _, facts, _ = self.make()
        facts = copy.deepcopy(facts)
        facts["person"]["name"] = "   "
        facts["git"]["top_collaborators"][0]["name"] = " \t "
        answers = copy.deepcopy(self.answers)
        answers["biggest_hit"]["title"] = "   "
        answers["principle"] = "  \n "
        answers["glow_up"]["after"] = "  "
        page, report, _ = self.build_quiet(self.cfg(), facts, answers)
        skipped = {r["card"] for r in report if not r["built"]}
        self.assertTrue({"biggest_hit", "glow_up", "collaborator"} <= skipped, skipped)
        self.assertNotIn('class="quote"', self.card(page, "summary"))
        self.assertNotIn("Alex", self.card(page, "intro"))
        self.assertIn("Data Engineer", self.card(page, "intro"))
        self.assertIn("Your year, wrapped", self.card(page, "summary"))
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_brand_fonts_cannot_break_out_of_the_style(self):
        _, _, facts, answers = self.make()
        cfg = self.cfg()
        cfg["brand"]["font"] = 'Evil"}</style><script>alert(1)</script>{'
        cfg["brand"]["display_font"] = "Big Shoulders, 'Oswald'; } body { display:none"
        page, _ = build_wrapped.build(cfg, facts, answers)
        style = page.split("<style>")[1].split("</style>")[0]
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<", style)
        self.assertEqual(style.count("{"), style.count("}"))
        self.assertNotIn("display:none", style)
        self.assertIn('--font-body: "Evilstylescriptalert1script", ', style)
        self.assertIn('--font-display: "Big Shoulders", "Oswald body displaynone", ', style)
        cfg["brand"]["font"], cfg["brand"]["display_font"] = "Inter", ""
        page, _ = build_wrapped.build(cfg, facts, answers)
        self.assertIn('--font-body: "Inter", system-ui', page)
        cfg["brand"]["font"] = "<>{}"
        page, _ = build_wrapped.build(cfg, facts, answers)
        self.assertIn("--font-body: system-ui", page)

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
        for s in make_fixtures.SECRETS + ["alex@example.com", "sam@example.com"]:
            self.assertNotIn(s, page)

    def test_html_is_escaped(self):
        answers = dict(self.answers, principle='<script>alert("x")</script>')
        page, _, facts, _ = self.make(answers=answers)
        self.assertNotIn("<script>alert", page)
        self.assertTrue(verify.verify(page, facts, answers)["ok"])

    def test_themes_and_colour_overrides(self):
        editor, *_ = self.make()
        self.assertIn("--highlight: #FBBF24", editor)
        graphite, *_ = self.make(brand={"theme": "forest"})
        self.assertIn("--highlight: #139A66", graphite)
        custom, *_ = self.make(brand={"theme": "forest", "accent": "#FF00AA"})
        self.assertIn("--tok: #FF00AA", custom)
        self.assertIn("--edge: #FF00AA", custom)
        with self.assertRaises(config.ConfigError):
            self.make(brand={"theme": "nope"})

    def test_text_always_contrasts_with_its_field(self):
        for theme in config.PALETTES:
            pal = build_wrapped.palette(config.PALETTES[theme])
            self.assertEqual(pal["warnings"], [], theme)    # text 4.5:1, highlight and muted 3:1 on the panel

    def test_cards_share_the_palette(self):
        import re
        page, *_ = self.make()
        self.assertIn("--panel: #111A33", page)
        self.assertNotIn("--bg:#E2622E", page)
        self.assertEqual(len(re.findall(r'data-card="[a-z_]+" [^>]*style="--bg:var\(--panel\)', page)), 22)
        self.assertIn("--font-code: " + build_wrapped.CODE_STACK, page)
        self.assertNotIn('class="grid"', page)
        blueprint, *_ = self.make(brand={"theme": "blueprint"})
        self.assertIn('<body class="grid">', blueprint)

    def test_no_music_words(self):
        import re
        page, *_ = self.make()
        visible = re.sub(r"<(style|script)[^>]*>.*?</\1>", "", page, flags=re.S)
        visible = re.sub(r"<[^>]+>", " ", visible).lower()
        for word in ("genre", "tracklist", "Biggest hit", "Unreleased", "instrument", "Glow-up", "most played",
                     "in the vault", "loudest"):
            self.assertNotIn(word.lower(), visible)
        self.assertIn('data-card="genres"', page)       # keys stay, so settings keep working

    def test_new_titles(self):
        self.assertEqual({k: build_wrapped.TITLES[k] for k in ("genres", "tracklist", "biggest_hit", "unreleased",
                          "glow_up")}, {"genres": "Top languages", "tracklist": "Commit log",
                                        "biggest_hit": "Biggest ship", "unreleased": "Open branches",
                                        "glow_up": "Before and after"})

    def test_palette_switch_changes_colours_only(self):
        import re
        a, *_ = self.make()
        strip = lambda p: re.sub(r"<body[^>]*>", "<body>", re.sub(r"<style>.*?</style>", "", p, flags=re.S))
        for theme in ("blueprint", "foil", "graphite"):
            b, *_ = self.make(brand={"theme": theme})
            self.assertEqual(strip(a), strip(b), theme)

    def test_a_hard_to_read_override_is_kept_and_warned(self):
        _, _, facts, answers = self.make()
        cfg = self.cfg(brand={"theme": "editor", "paper": "#1A2238"})
        page, _, out = self.build_quiet(cfg, facts, answers)
        self.assertIn("--text: #1A2238", page)
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("warning:  colour text #1A2238"), lines[0])


# a plausible value for every placeholder in nerd.FACTS; where one name takes two formats, keyed by format
SAMPLE_VALUES = {
    "word": "c0ffee", "time": {"text": "13:37", "clock": "02:47"}, "quip": "Leet o'clock.", "date": "2026-03-14",
    "pi": 3.14159, "name": "New Year's Day", "n": 31, "cutoff": 16, "seconds": 9, "days": 23,
    "back_on": "2026-08-04", "month": "2026-02", "months": 12, "total": 12, "novels": 2.1, "tokens": 38_400_000,
    "uses": 4812, "tool": "Bash", "day": 256, "files": 147, "share": 0.61, "docs": 0, "commits": 642,
    "minutes": 682, "film": "Titanic", "film_minutes": 194, "count": 14, "minute": 55, "hours": 22,
    "sessions": 212, "git_hour": 9, "claude_hour": 16, "ratio": 10.2, "repos": 4,
}


def sample_value(name, fmt):
    v = SAMPLE_VALUES[name]
    return v[fmt] if isinstance(v, dict) else v


class SkillPermissionsCase(unittest.TestCase):
    """allowed-tools must pre-approve only this plugin's own scripts, and every one SKILL.md runs."""

    SKILL = ROOT / "skills" / "wrapped" / "SKILL.md"
    # the collectors are pre-approved only in --dry-run mode (for /wrapped check); run.py does real collection
    RULE = r'Bash\((python3?) "\$\{CLAUDE_SKILL_DIR\}/scripts/([a-z_]+\.py)"(?: --dry-run)? \*\)'

    def _parts(self):
        import re
        text = self.SKILL.read_text(encoding="utf-8")
        _, head, body = text.split("---\n", 2)
        rules = re.findall(r"^\s+- (.+)$", head.split("allowed-tools:", 1)[1], re.M)
        return re, rules, body

    def test_every_rule_is_one_of_our_scripts_and_nothing_else(self):
        re, rules, _ = self._parts()
        self.assertTrue(rules)
        for rule in rules:
            m = re.fullmatch(self.RULE, rule)
            self.assertIsNotNone(m, f"unexpected allowed-tools rule: {rule}")
            self.assertTrue((ROOT / "skills" / "wrapped" / "scripts" / m.group(2)).is_file(), rule)
            # a collector reads git history or session files: only its read-nothing --dry-run is pre-approved
            self.assertEqual(m.group(2).startswith("collect_"), " --dry-run " in rule, rule)

    def test_every_script_command_in_the_body_is_covered(self):
        re, rules, body = self._parts()
        allowed = {re.fullmatch(self.RULE, r).groups() for r in rules}
        for m in re.finditer(r'"\$\{CLAUDE_SKILL_DIR\}/scripts/(collect_[a-z_]+\.py)"(.?.{0,10})', body):
            self.assertTrue(m.group(2).startswith(" --dry-run"), f"{m.group(1)} without --dry-run in SKILL.md")
        run = set(re.findall(r'(python3?) "\$\{CLAUDE_SKILL_DIR\}/scripts/([a-z_]+\.py)"', body))
        self.assertTrue(run)
        for interp, script in run:
            self.assertIn(("python3", script), allowed, script)
            self.assertIn(("python", script), allowed, script)


if __name__ == "__main__":
    unittest.main()
