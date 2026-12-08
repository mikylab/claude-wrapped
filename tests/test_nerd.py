"""The nerd-fact pool (nerd.py): every fact fires at its threshold and not just below it. Synthetic facts only."""
import datetime as dt
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "wrapped" / "scripts"))

import claims  # noqa: E402
import nerd  # noqa: E402


def git_with(*, moments=None, window=("2026-01-01", "2026-12-31"), **totals):
    """A git facts dict with just what nerd.choose reads: 100 commits on 50 days, plus whatever is given."""
    t = {"commits": 100, "active_days": 50, "moments": dict(moments or {})}
    t.update(totals)
    return {"window": {"start": window[0], "end": window[1]}, "totals": t}


def claude_with(**kw):
    return {"sessions": 10, **kw}


def choose(git, claude=None):
    return nerd.choose(git, claude)


def ids(git, claude=None):
    return [f["id"] for f in choose(git, claude)]


def fact(fid, git, claude=None):
    return next((f for f in choose(git, claude) if f["id"] == fid), None)


def text(entry) -> str:
    """The fact's value and line as a card would show them, through claims.FORMATTERS."""
    _, (vkey, vfmt), template = nerd.template(entry)
    fill = lambda m: claims.FORMATTERS[m.group(2)](entry["values"][m.group(1)])  # noqa: E731
    return claims.FORMATTERS[vfmt](entry["values"][vkey]) + " / " + re.sub(r"\{(\w+):(\w+)\}", fill, template)


class TestPool(unittest.TestCase):
    def test_binary_is_the_fallback(self):
        facts = nerd.choose({"totals": {"commits": 1, "moments": {}}}, None)
        self.assertEqual([f["id"] for f in facts], ["binary"])

    def test_no_commits_no_facts(self):
        self.assertEqual(nerd.choose({"totals": {"commits": 0}}, None), [])

    def test_one_ordinary_commit_fires_only_binary(self):
        import collect_git
        when = dt.datetime(2026, 6, 10, 10, 55, tzinfo=dt.timezone.utc)   # a Wednesday, no special day
        mine = [{"t": when, "n_files": 1, "repo": 0, "hash": "1" * 40}]
        m = collect_git.moments(mine, dt.date(2026, 1, 1), dt.date(2026, 12, 31))
        g = git_with(commits=1, active_days=1, moments=m, busiest_day={"date": "2026-06-10", "commits": 1},
                     by_month={"2026-06": 1}, longest_streak_days=1, peak_hour=10, claude_assisted_commits=1,
                     commits_touching_docs=0)
        self.assertEqual(ids(g, claude_with(models=[{"model": "a", "share": 0.5}, {"model": "b", "share": 0.5}])),
                         ["binary"])

    def test_share_facts_need_enough_commits(self):
        n = nerd.MIN_COMMITS_FOR_SHARES
        self.assertEqual(n, 20)
        m = {"single_file_share": 1.0, "minute_mode": {"minute": 55, "commits": n, "share": 1.0}}
        for fid in ("surgical", "minute_mode", "cowritten"):
            with self.subTest(fact=fid):
                self.assertIsNotNone(fact(fid, git_with(commits=n, moments=m, claude_assisted_commits=n),
                                          claude_with()))
                self.assertIsNone(fact(fid, git_with(commits=n - 1, moments=m, claude_assisted_commits=n - 1),
                                       claude_with()))

    def test_older_facts_without_moments(self):
        self.assertEqual(ids({"totals": {"commits": 5}}), ["binary"])

    def test_rarest_first(self):
        facts = nerd.choose(git_with(moments={"hex_word": "c0ffee", "leet": "13:37", "lunch": 12}), None)
        self.assertEqual([f["id"] for f in facts][:3], ["hex_word", "leet", "lunch"])

    def test_binary_is_always_last(self):
        got = ids(git_with(moments={"lunch": 10, "max_files_one_commit": 60}, longest_streak_days=9))
        self.assertEqual(got[-1], "binary")
        self.assertEqual(got.count("binary"), 1)

    def test_entries_have_id_tier_rarity_values(self):
        for f in choose(git_with(moments={"leet": "11:11", "lunch": 10})):
            self.assertEqual(set(f) - {"template"}, {"id", "tier", "rarity", "values"})
            self.assertEqual(f["rarity"], nerd.RARITY[f["tier"]])

    def test_rarity_per_tier(self):
        self.assertEqual(nerd.RARITY, {"legendary": 100, "rare": 70, "uncommon": 40, "common": 10})

    def test_claude_facts_need_claude(self):
        ids_ = {f["id"] for f in nerd.choose(git_with(), {"disabled": True})}
        self.assertFalse(ids_ & nerd.CLAUDE_FACTS)

    def test_claude_facts_set(self):
        self.assertEqual(nerd.CLAUDE_FACTS, {"tokens_novels", "bash_runs", "longest_session", "versions",
                                             "cowritten", "opus_share", "rubber_duck", "split_peak", "models"})

    def test_templates_have_no_literal_digits(self):
        for fid, (_, _, template) in nerd.FACTS.items():
            self.assertIsNone(re.search(r"\d", re.sub(r"\{[^}]+\}", "", template)), fid)

    def test_every_placeholder_has_a_value_and_a_formatter(self):
        g = git_with(moments={
            "hex_word": "dead", "leet": "12:34", "latest_night": {"time": "02:47", "date": "2026-10-13"},
            "special_days": {"pi_day": "2026-03-14", "christmas": "2026-12-25", "programmers_day": "2026-09-13",
                             "may_4th": "2026-05-04", "friday_13th": "2026-03-13", "halloween": "2026-10-31"},
            "friday_after_4": 31, "fastest_pair_seconds": 9, "longest_break": {"days": 23, "back_on": "2026-08-04"},
            "busiest_day_ratio": 4.0, "months_used": 12, "lunch": 47, "after_midnight": "00:01",
            "max_files_one_commit": 147, "single_file_share": 0.61, "minute_mode": {"minute": 55, "commits": 9,
                                                                                    "share": 0.09},
            "hours_used": 22, "weekdays_used": 7, "max_repos_one_day": 4,
            "last_of_year": {"time": "23:59", "date": "2026-12-31"}},
            busiest_day={"date": "2026-03-19", "commits": 38}, by_month={"2026-02": 30, "2026-03": 70},
            commits_touching_docs=0, longest_streak_days=12, peak_hour=9, claude_assisted_commits=38)
        c = claude_with(sessions=212, longest_sitting={"active_minutes": 682, "gap_minutes": 30},
                        claude_code_versions={"count": 14},
                        models=[{"model": "claude-opus-4", "share": 0.73}, {"model": "a", "share": 0.1},
                                {"model": "b", "share": 0.1}, {"model": "c", "share": 0.05},
                                {"model": "d", "share": 0.02}],
                        peak_hour=16, top_tools=[{"tool": "Bash", "uses": 4812}],
                        tokens={"output_tokens": 38_400_000},
                        tokens_human={"unit": "novels", "count": 320.0, "tokens_per_novel": 120000})
        facts = choose(g, c)
        self.assertGreater(len(facts), 30)
        for f in facts:
            with self.subTest(fact=f["id"]):
                shown = text(f)
                self.assertNotIn("{", shown)

    def test_values_are_json(self):
        json.dumps(choose(git_with(moments={"hex_word": "bad", "lunch": 11})))

    def test_no_repo_names_in_facts(self):
        g = git_with(moments={"max_repos_one_day": 5})
        g["repos"] = [{"label": "SECRETLABEL"}]
        g["top_collaborators"] = [{"name": "SECRETNAME"}]
        self.assertNotIn("SECRET", json.dumps(choose(g)))


class TestGitFacts(unittest.TestCase):
    def test_hex_word_tier_by_length(self):
        for word, tier in (("c0ffee", "legendary"), ("decaf", "legendary"), ("c0de", "rare"), ("bad", "uncommon")):
            with self.subTest(word=word):
                f = fact("hex_word", git_with(moments={"hex_word": word}))
                self.assertEqual((f["tier"], f["values"]["word"]), (tier, word))
        self.assertIsNone(fact("hex_word", git_with()))

    def test_leet(self):
        f = fact("leet", git_with(moments={"leet": "13:37"}))
        self.assertEqual(f["tier"], "rare")
        self.assertIn("1:37 pm", text(f))
        self.assertIsNone(fact("leet", git_with()))

    def test_latest_night(self):
        f = fact("latest_night", git_with(moments={"latest_night": {"time": "04:59", "date": "2026-10-13"}}))
        self.assertEqual(f["tier"], "uncommon")
        self.assertTrue(text(f).startswith("4:59 am"))
        self.assertIsNone(fact("latest_night", git_with(moments={"latest_night": {"time": "05:00",
                                                                                   "date": "2026-10-13"}})))

    def test_latest_night_leaves_the_minutes_after_midnight_to_after_midnight(self):
        # one 00:03 commit is both the latest-night and the after-midnight commit: show the time once
        m = {"latest_night": {"time": "00:03", "date": "2026-10-13"}, "after_midnight": "00:03"}
        got = ids(git_with(moments=m))
        self.assertIn("after_midnight", got)
        self.assertNotIn("latest_night", got)
        for time in ("00:00", "00:04"):
            with self.subTest(time=time):
                self.assertIsNone(fact("latest_night", git_with(moments={
                    "latest_night": {"time": time, "date": "2026-10-13"}, "after_midnight": time})))
        self.assertIsNotNone(fact("latest_night", git_with(moments={
            "latest_night": {"time": "00:05", "date": "2026-10-13"}, "after_midnight": "00:01"})))

    def test_pi_day(self):
        g = git_with(moments={"special_days": {"pi_day": "2026-03-14"}})
        f = fact("pi_day", g)
        self.assertEqual(f["tier"], "uncommon")
        self.assertTrue(text(f).startswith("Mar 14"))
        g["totals"]["moments"]["pi_time"] = True
        f = fact("pi_day", g)
        self.assertEqual((f["tier"], f["rarity"]), ("legendary", 100))
        self.assertIn("1:59 pm", text(f))
        self.assertIn("3.14159", text(f))
        self.assertIsNone(fact("pi_day", git_with(moments={"special_days": {"may_4th": "2026-05-04"}})))

    def test_holiday(self):
        for key, name in (("new_year", "New Year's Day"), ("christmas", "Christmas"),
                          ("new_years_eve", "New Year's Eve")):
            with self.subTest(key=key):
                f = fact("holiday", git_with(moments={"special_days": {key: "2026-12-25"}}))
                self.assertEqual(f["tier"], "uncommon")
                self.assertIn(name, text(f))
        self.assertIsNone(fact("holiday", git_with(moments={"special_days": {"halloween": "2026-10-31"}})))

    def test_holiday_earliest_date_wins(self):
        f = fact("holiday", git_with(moments={"special_days": {"christmas": "2026-12-25", "new_year": "2026-01-01"}}))
        self.assertEqual(f["values"]["date"], "2026-01-01")

    def test_holiday_leaves_new_years_eve_to_last_of_year(self):
        m = {"special_days": {"new_years_eve": "2026-12-31"}, "last_of_year": {"time": "23:30", "date": "2026-12-31"}}
        self.assertIsNone(fact("holiday", git_with(moments=m)))
        self.assertIsNotNone(fact("last_of_year", git_with(moments=m)))

    def test_friday_after_4(self):
        f = fact("friday_after_4", git_with(moments={"friday_after_4": 5}))
        self.assertEqual((f["tier"], f["values"]["n"], f["values"]["cutoff"]), ("uncommon", 5, 16))
        self.assertIn("after 4 pm", text(f))
        self.assertIsNone(fact("friday_after_4", git_with(moments={"friday_after_4": 4})))

    def test_fastest_pair(self):
        f = fact("fastest_pair", git_with(moments={"fastest_pair_seconds": 30}))
        self.assertEqual((f["tier"], f["values"]["seconds"]), ("common", 30))
        self.assertIsNone(fact("fastest_pair", git_with(moments={"fastest_pair_seconds": 31})))

    def test_fastest_pair_singular_and_plural(self):
        one = fact("fastest_pair", git_with(moments={"fastest_pair_seconds": 1}))
        self.assertEqual(one["template"], "fastest_pair.one")
        self.assertEqual(text(one), "1 / second between your two fastest back-to-back commits.")
        nine = fact("fastest_pair", git_with(moments={"fastest_pair_seconds": 9}))
        self.assertNotIn("template", nine)
        self.assertEqual(text(nine), "9 / seconds between your two fastest back-to-back commits.")

    def test_fastest_pair_never_zero(self):
        # older facts may still hold a 0-second gap (a cherry-pick keeps the author date): no fact
        self.assertIsNone(fact("fastest_pair", git_with(moments={"fastest_pair_seconds": 0})))

    def test_longest_break(self):
        f = fact("longest_break", git_with(moments={"longest_break": {"days": 14, "back_on": "2026-08-04"}}))
        self.assertEqual(f["tier"], "common")
        self.assertIn("Aug 4", text(f))
        self.assertIsNone(fact("longest_break", git_with(moments={"longest_break": {"days": 13,
                                                                                    "back_on": "2026-08-04"}})))

    def test_busiest_day(self):
        g = git_with(moments={"busiest_day_ratio": 3.0}, busiest_day={"date": "2026-03-19", "commits": 38})
        f = fact("busiest_day", g)
        self.assertEqual((f["tier"], f["values"]["n"]), ("common", 38))
        self.assertNotIn("month", f["values"])
        self.assertIn("Your busiest day", text(f))
        g["totals"]["moments"]["busiest_day_ratio"] = 2.9
        self.assertIsNone(fact("busiest_day", g))

    def test_busiest_day_beats_a_month_only_when_true(self):
        g = git_with(moments={"busiest_day_ratio": 3.0}, busiest_day={"date": "2026-03-19", "commits": 38},
                     by_month={"2026-01": 50, "2026-02": 30, "2026-03": 90, "2026-04": 12})
        f = fact("busiest_day", g)
        self.assertEqual((f["values"]["month"], f["values"]["month_commits"]), ("2026-02", 30))
        self.assertIn("More than all of February", text(f))
        g["totals"]["by_month"] = {"2026-01": 50, "2026-02": 38, "2026-03": 90}
        f = fact("busiest_day", g)
        self.assertNotIn("month", f["values"])
        self.assertNotIn("More than", text(f))

    def test_ten_x_day_suppresses_busiest_day(self):
        g = git_with(moments={"busiest_day_ratio": 10.0}, busiest_day={"date": "2026-03-19", "commits": 38})
        got = ids(g)
        self.assertIn("ten_x_day", got)
        self.assertNotIn("busiest_day", got)
        f = fact("ten_x_day", g)
        self.assertEqual((f["tier"], f["values"]["ratio"]), ("rare", 10.0))
        g["totals"]["moments"]["busiest_day_ratio"] = 9.9
        self.assertEqual((("ten_x_day" in ids(g)), ("busiest_day" in ids(g))), (False, True))

    def test_every_month(self):
        f = fact("every_month", git_with(moments={"months_used": 12}))
        self.assertEqual((f["tier"], f["values"]["months"], f["values"]["total"]), ("uncommon", 12, 12))
        self.assertIsNone(fact("every_month", git_with(moments={"months_used": 11})))

    def test_every_month_needs_a_calendar_year(self):
        ids_ = {f["id"] for f in nerd.choose(git_with(window=("2025-07-01", "2026-06-30"),
                                                      moments={"months_used": 12}), None)}
        self.assertNotIn("every_month", ids_)
        self.assertNotIn("every_month", ids(git_with(window=("2026-01-01", "2026-12-08"), moments={"months_used": 12})))

    def test_programmers_day(self):
        f = fact("programmers_day", git_with(moments={"special_days": {"programmers_day": "2026-09-13"}}))
        self.assertEqual((f["tier"], f["values"]["day"]), ("rare", 256))
        self.assertIn("day 256", text(f))
        self.assertIsNone(fact("programmers_day", git_with()))

    def test_may_4th_friday_13th_halloween(self):
        for fid, key, date, needle in (("may_4th", "may_4th", "2026-05-04", "Star Wars Day"),
                                       ("friday_13th", "friday_13th", "2026-03-13", "Friday the 13th"),
                                       ("halloween", "halloween", "2026-10-31", "Halloween")):
            with self.subTest(fact=fid):
                f = fact(fid, git_with(moments={"special_days": {key: date}}))
                self.assertEqual((f["tier"], f["values"]["date"]), ("uncommon", date))
                self.assertIn(needle, text(f))
                self.assertIsNone(fact(fid, git_with(moments={"special_days": {"pi_day": "2026-03-14"}})))

    def test_binary(self):
        f = fact("binary", git_with(commits=642))
        self.assertEqual((f["tier"], f["values"]["commits"]), ("common", 642))
        self.assertTrue(text(f).startswith("1010000010 / "))
        self.assertIn("642", text(f))

    def test_lunch(self):
        f = fact("lunch", git_with(moments={"lunch": 10}))
        self.assertEqual((f["tier"], f["values"]["n"]), ("common", 10))
        self.assertIsNone(fact("lunch", git_with(moments={"lunch": 9})))

    def test_after_midnight(self):
        f = fact("after_midnight", git_with(moments={"after_midnight": "00:04"}))
        self.assertEqual(f["tier"], "rare")
        self.assertIn("12:04 am", text(f))
        self.assertIsNone(fact("after_midnight", git_with(moments={"after_midnight": "00:05"})))

    def test_biggest_commit(self):
        f = fact("biggest_commit", git_with(moments={"max_files_one_commit": 50}))
        self.assertEqual((f["tier"], f["values"]["files"]), ("common", 50))
        self.assertIsNone(fact("biggest_commit", git_with(moments={"max_files_one_commit": 49})))

    def test_surgical(self):
        f = fact("surgical", git_with(moments={"single_file_share": 0.5}))
        self.assertEqual(f["tier"], "common")
        self.assertTrue(text(f).startswith("50%"))
        self.assertIsNone(fact("surgical", git_with(moments={"single_file_share": 0.4999})))

    def test_no_docs(self):
        f = fact("no_docs", git_with(commits=50, commits_touching_docs=0))
        self.assertEqual((f["tier"], f["values"]["docs"], f["values"]["commits"]), ("uncommon", 0, 50))
        self.assertIsNone(fact("no_docs", git_with(commits=49, commits_touching_docs=0)))
        self.assertIsNone(fact("no_docs", git_with(commits=50, commits_touching_docs=1)))
        self.assertIsNone(fact("no_docs", git_with(commits=50)))   # unknown is not zero

    def test_minute_mode(self):
        share = 1.5 / 60
        f = fact("minute_mode", git_with(moments={"minute_mode": {"minute": 55, "commits": 5, "share": share}}))
        self.assertEqual((f["tier"], f["values"]["minute"]), ("rare", 55))
        for mm in ({"minute": 49, "commits": 50, "share": 0.5}, {"minute": 55, "commits": 2, "share": 0.0249}):
            with self.subTest(mm=mm):
                self.assertIsNone(fact("minute_mode", git_with(moments={"minute_mode": mm})))

    def test_clock_complete(self):
        f = fact("clock_complete", git_with(moments={"hours_used": 20}))
        self.assertEqual((f["tier"], f["values"]["hours"], f["values"]["total"]), ("rare", 20, 24))
        self.assertIsNone(fact("clock_complete", git_with(moments={"hours_used": 19})))

    def test_every_weekday(self):
        f = fact("every_weekday", git_with(moments={"weekdays_used": 7}))
        self.assertEqual((f["tier"], f["values"]["days"], f["values"]["total"]), ("uncommon", 7, 7))
        self.assertIsNone(fact("every_weekday", git_with(moments={"weekdays_used": 6})))

    def test_green_squares(self):
        f = fact("green_squares", git_with(longest_streak_days=7))
        self.assertEqual((f["tier"], f["values"]["days"]), ("common", 7))
        self.assertIsNone(fact("green_squares", git_with(longest_streak_days=6)))

    def test_repo_hopper(self):
        f = fact("repo_hopper", git_with(moments={"max_repos_one_day": 4}))
        self.assertEqual((f["tier"], f["values"]["repos"]), ("uncommon", 4))
        self.assertIsNone(fact("repo_hopper", git_with(moments={"max_repos_one_day": 3})))

    def test_last_of_year(self):
        f = fact("last_of_year", git_with(moments={"last_of_year": {"time": "23:59", "date": "2026-12-31"}}))
        self.assertEqual(f["tier"], "rare")
        self.assertTrue(text(f).startswith("11:59 pm"))
        self.assertIsNone(fact("last_of_year", git_with()))


class TestClaudeFacts(unittest.TestCase):
    def test_tokens_novels(self):
        human = {"unit": "novels", "count": 8.3, "tokens_per_novel": 120000}
        f = fact("tokens_novels", git_with(), claude_with(tokens={"output_tokens": 1_000_000}, tokens_human=human))
        self.assertEqual((f["tier"], f["values"]["novels"], f["values"]["tokens"]), ("uncommon", 8.3, 1_000_000))
        self.assertIn("1M", text(f))
        self.assertIsNone(fact("tokens_novels", git_with(),
                               claude_with(tokens={"output_tokens": 999_999}, tokens_human=human)))
        self.assertIsNone(fact("tokens_novels", git_with(),
                               claude_with(tokens={"output_tokens": 2_000_000}, tokens_human={"unit": "pages"})))

    def test_bash_runs(self):
        f = fact("bash_runs", git_with(), claude_with(top_tools=[{"tool": "Bash", "uses": 500}]))
        self.assertEqual((f["tier"], f["values"]["uses"], f["values"]["tool"]), ("common", 500, "Bash"))
        self.assertIn("ran Bash through Claude", text(f))
        self.assertIsNone(fact("bash_runs", git_with(), claude_with(top_tools=[{"tool": "Bash", "uses": 499}])))

    def test_longest_session(self):
        # the longest sitting (active minutes, the streak card's measure), not the wall-clock session length
        def sitting(minutes, wall=None):
            return claude_with(longest_sitting={"active_minutes": minutes, "gap_minutes": 30},
                               longest_session_minutes=wall if wall is not None else minutes)
        f = fact("longest_session", git_with(), sitting(682))
        self.assertEqual((f["tier"], f["values"]["minutes"]), ("uncommon", 682))
        self.assertEqual(f["values"]["film_minutes"], 480)   # strictly under the sitting: the flight, not LotR
        f = fact("longest_session", git_with(), sitting(683))
        self.assertEqual(f["values"]["film_minutes"], 682)
        self.assertIn("LOTR", text(f))
        self.assertIn("Your longest Claude sitting.", text(f))
        self.assertNotIn("session", text(f))
        f = fact("longest_session", git_with(), sitting(120))
        self.assertNotIn("film", f["values"])
        self.assertEqual(text(f), "2 h / Your longest Claude sitting.")
        self.assertIsNone(fact("longest_session", git_with(), sitting(119)))
        self.assertEqual(nerd.LONGEST_SITTING_MIN_MINUTES, 120)

    def test_longest_session_ignores_idle_time(self):
        # a 10-hour session with 1 hour of work is a 1-hour sitting: no fact
        self.assertIsNone(fact("longest_session", git_with(), claude_with(
            longest_sitting={"active_minutes": 60, "gap_minutes": 30}, longest_session_minutes=600)))
        self.assertIsNone(fact("longest_session", git_with(), claude_with(longest_session_minutes=600)))  # older facts

    def test_film_labels_are_short(self):
        # a text value can wrap, but a short label keeps the line to a few words on the cover
        self.assertEqual([name for name, _ in nerd.LENGTHS],
                         ["Titanic", "a transatlantic flight", "the extended LOTR trilogy"])

    def test_versions(self):
        f = fact("versions", git_with(), claude_with(claude_code_versions={"first": "a", "last": "b", "count": 8}))
        self.assertEqual((f["tier"], f["values"]["count"]), ("common", 8))
        self.assertIsNone(fact("versions", git_with(), claude_with(claude_code_versions={"count": 7})))
        self.assertIsNone(fact("versions", git_with(), claude_with(claude_code_versions={})))

    def test_cowritten(self):
        f = fact("cowritten", git_with(claude_assisted_commits=20), claude_with())
        self.assertEqual((f["tier"], f["values"]["share"]), ("common", 0.2))
        self.assertTrue(text(f).startswith("20%"))
        self.assertIsNone(fact("cowritten", git_with(claude_assisted_commits=19), claude_with()))
        self.assertIsNone(fact("cowritten", git_with(claude_assisted_commits=20), None))

    def test_opus_share(self):
        models = [{"model": "claude-opus-4-1", "share": 0.3}, {"model": "claude-opus-4-5", "share": 0.2},
                  {"model": "claude-sonnet-4", "share": 0.5}]
        f = fact("opus_share", git_with(), claude_with(models=models))
        self.assertEqual((f["tier"], f["values"]["share"]), ("common", 0.5))
        self.assertIn("of Claude's replies came from Opus", text(f))
        models[1]["share"] = 0.1999
        self.assertIsNone(fact("opus_share", git_with(), claude_with(models=models)))

    def test_rubber_duck(self):
        f = fact("rubber_duck", git_with(), claude_with(sessions=50))
        self.assertEqual((f["tier"], f["values"]["sessions"]), ("common", 50))
        self.assertIsNone(fact("rubber_duck", git_with(), claude_with(sessions=49)))

    def test_split_peak(self):
        f = fact("split_peak", git_with(peak_hour=9), claude_with(peak_hour=12))
        self.assertEqual((f["tier"], f["values"]["git_hour"], f["values"]["claude_hour"]), ("uncommon", 9, 12))
        self.assertIn("9 am", text(f))
        self.assertIn("12 pm", text(f))
        self.assertIsNotNone(fact("split_peak", git_with(peak_hour=23), claude_with(peak_hour=2)))  # wraps midnight
        self.assertIsNone(fact("split_peak", git_with(peak_hour=23), claude_with(peak_hour=1)))
        self.assertIsNone(fact("split_peak", git_with(peak_hour=9), claude_with(peak_hour=11)))
        self.assertIsNone(fact("split_peak", git_with(peak_hour=9), claude_with(peak_hour=None)))

    def test_models(self):
        one = [{"model": "claude-opus-4", "share": 1.0}]
        f = fact("models", git_with(), claude_with(models=one))
        self.assertEqual((f["tier"], f["values"]["n"]), ("uncommon", 1))
        self.assertIn("Loyal", text(f))
        five = [{"model": f"m{i}", "share": 0.2} for i in range(5)]
        f = fact("models", git_with(), claude_with(models=five))
        self.assertEqual(f["values"]["n"], 5)
        self.assertIn("shop around", text(f))
        self.assertIsNone(fact("models", git_with(), claude_with(models=five[:4])))
        self.assertIsNone(fact("models", git_with(), claude_with(models=[])))


class TestFormatters(unittest.TestCase):
    def test_clock(self):
        f = claims.FORMATTERS["clock"]
        self.assertEqual([f("02:47"), f("13:37"), f("00:01"), f("12:34"), f("23:59")],
                         ["2:47 am", "1:37 pm", "12:01 am", "12:34 pm", "11:59 pm"])

    def test_binary(self):
        self.assertEqual(claims.FORMATTERS["binary"](642), "1010000010")

    def test_year_short(self):
        self.assertEqual(claims.FORMATTERS["year_short"]("2026-06-30"), "26")


class TestMerge(unittest.TestCase):
    def test_merge_writes_nerd(self):
        import merge_facts
        cfg = {"privacy": {"repo_names": "real", "preset": "standard", "redact_patterns": []},
               "person": {"name": "A", "role": "B", "team": "C", "audience": "D"}, "hard_limits": {}}
        g = git_with(moments={"lunch": 10})
        g["totals"].update({"by_day": {"2026-01-05": 100}, "by_hour": {"12": 100},
                            "clock": {"parts": [{"key": "day", "label": "day", "start": 9, "end": 17, "hours": 8,
                                                 "commits": 100, "share": 1.0}], "top": 0},
                            "areas": [], "test_commit_share": 0, "docs_commit_share": 0,
                            "median_files_per_commit": 1})
        g["repos"] = [{"label": "r", "mine": {"commits": 100}}]
        out = merge_facts.merge(cfg, g, None)
        self.assertEqual(out["nerd"], nerd.choose(g, None))
        self.assertEqual(out["nerd"][-1]["id"], "binary")


if __name__ == "__main__":
    unittest.main()
