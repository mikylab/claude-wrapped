"""Choosing a persona and an ideal teammate from working style (persona.py). Synthetic facts only."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "wrapped" / "scripts"))

import persona  # noqa: E402

PARTS = [("early", 5, 9, 4), ("day", 9, 17, 8), ("evening", 17, 21, 4), ("night", 21, 5, 8)]


def facts(*, days=20, bursty=False, repos=(100,), files=1.0, area="Python", tests=0.5, docs=0.5,
          by_hour=None, part_commits=None):
    """A git facts dict with just what persona.choose reads.

    days: active days; bursty puts most commits on a few days; repos: your commits per repo;
    part_commits: commits per day-part (early, day, evening, night); by_hour: {hour: commits}.
    """
    commits = sum(repos)
    if bursty:
        per_day = [commits - (days - 1)] + [1] * (days - 1)
    else:
        per_day = [commits // days + (1 if i < commits % days else 0) for i in range(days)]
    by_day = {f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}": k for i, k in enumerate(per_day)}
    by_hour = by_hour or {10: commits}
    pc = part_commits or [0, commits, 0, 0]
    parts = [{"key": k, "label": k, "start": s, "end": e, "hours": h, "commits": c, "share": round(c / commits, 4)}
             for (k, s, e, h), c in zip(PARTS, pc)]
    top = max(range(4), key=lambda i: (parts[i]["commits"] / parts[i]["hours"], parts[i]["commits"], -i))
    return {
        "repos": [{"label": f"repo-{i}-SECRETLABEL", "mine": {"commits": k}} for i, k in enumerate(repos)],
        "totals": {
            "commits": commits, "active_days": days, "by_day": by_day,
            "by_hour": {str(h): k for h, k in by_hour.items()},
            "clock": {"parts": parts, "top": top},
            "areas": [{"area": area, "commits": commits, "share": 1.0}] if area else [],
            "test_commit_share": tests, "docs_commit_share": docs, "median_files_per_commit": files,
        },
    }


class TestAnimals(unittest.TestCase):
    def test_each_of_the_eight_animals(self):
        cases = {
            (False, True, True): "ant", (False, True, False): "beaver",
            (False, False, True): "bee", (False, False, False): "elephant",
            (True, True, True): "woodpecker", (True, True, False): "bear",
            (True, False, True): "squirrel", (True, False, False): "octopus",
        }
        for (bursty, focused, small), animal in cases.items():
            with self.subTest(animal=animal):
                f = facts(bursty=bursty, repos=(100,) if focused else (40, 30, 30), files=1.0 if small else 4.0)
                self.assertEqual(persona.choose(f)["animal"], animal)

    def test_range_and_size_thresholds_are_inclusive(self):
        # range exactly 0.60
        self.assertEqual(persona.choose(facts(repos=(60, 40)))["style"]["range"], "focused")
        self.assertEqual(persona.choose(facts(repos=(59, 41)))["style"]["range"], "roaming")
        # 2.0 files is small, 2.5 is big
        self.assertEqual(persona.choose(facts(files=2.0))["style"]["size"], "small")
        self.assertEqual(persona.choose(facts(files=2.5))["style"]["size"], "big")

    def test_rhythm_boundary_is_inclusive_at_half(self):
        # 10 active days: the busiest fifth is 2 days; 4 + 4 of 16 commits is exactly 0.50
        f = facts(days=10, repos=(16,))
        f["totals"]["by_day"] = {**{f"2026-01-0{i + 1}": 4 for i in range(2)},
                                 **{f"2026-01-{i + 3:02d}": 1 for i in range(8)}}
        p = persona.choose(f)
        self.assertEqual((p["rhythm_share"], p["style"]["rhythm"]), (0.5, "bursty"))
        f["totals"]["by_day"]["2026-01-01"] = 3          # 7 of 15: just under half
        f["totals"]["commits"] = f["repos"][0]["mine"]["commits"] = 15
        self.assertEqual(persona.choose(f)["style"]["rhythm"], "steady")

    def test_busiest_day_count_and_near_flags(self):
        p = persona.choose(self.on_the_line())
        self.assertEqual((p["busiest_days"], p["active_days"]), (5, 25))
        self.assertEqual(p["near"], {"rhythm": True, "range": True, "size": True})
        f = self.on_the_line(files=4.0)
        f["repos"] = [{"label": "a", "mine": {"commits": 90}}, {"label": "b", "mine": {"commits": 10}}]
        self.assertEqual(persona.choose(f)["near"], {"rhythm": True, "range": False, "size": False})

    def on_the_line(self, **over):
        """Facts within a whisker of all three cut-offs: rhythm 0.52, range 0.58, 2.0 files per commit."""
        f = facts(days=25, repos=(58, 42), files=over.pop("files", 2.0), **over)
        counts = [12, 10, 10, 10, 10] + [3] * 8 + [2] * 12  # busiest fifth (5 of 25 days) hold 52 of 100
        f["totals"]["by_day"] = {f"2026-01-{i + 1:02d}": k for i, k in enumerate(counts)}
        return f

    def test_cat_when_impossible_to_sort(self):
        p = persona.choose(self.on_the_line())
        self.assertLessEqual(abs(p["rhythm_share"] - persona.BURSTY), persona.CAT_MARGIN)
        self.assertEqual((p["animal"], p["word"]), ("cat", "Unbothered"))

    def test_no_cat_when_one_measure_is_clear(self):
        self.assertNotEqual(persona.choose(self.on_the_line(files=4.0))["animal"], "cat")
        f = self.on_the_line()
        f["repos"] = [{"label": "a", "mine": {"commits": 90}}, {"label": "b", "mine": {"commits": 10}}]
        self.assertNotEqual(persona.choose(f)["animal"], "cat")

    def test_cat_files_margin_is_half_a_file(self):
        self.assertEqual(persona.choose(self.on_the_line(files=2.5))["animal"], "cat")
        self.assertNotEqual(persona.choose(self.on_the_line(files=2.6))["animal"], "cat")

    def test_hatchling_beats_cat(self):
        f = self.on_the_line()
        f["totals"]["active_days"] = 9
        self.assertEqual(persona.choose(f)["animal"], "hatchling")

    def test_cat_teammate_is_the_opposite_of_the_animal_underneath(self):
        p = persona.choose(self.on_the_line())        # underneath: bursty (0.52), roaming (0.58), small (2.0)
        self.assertEqual(p["style"], {"rhythm": "bursty", "range": "roaming", "size": "small"})
        under = persona.ANIMALS[(p["style"]["rhythm"] == "bursty", p["style"]["range"] == "focused",
                                 p["style"]["size"] == "small")][0]
        opposite = {v[0]: k for k, v in persona.ANIMALS.items()}[under]
        self.assertEqual(p["teammate"]["animal"], persona.ANIMALS[tuple(not x for x in opposite)][0])

    def test_hatchling_below_ten_active_days(self):
        p = persona.choose(facts(days=9, repos=(30,)))
        self.assertEqual(p["animal"], "hatchling")
        self.assertEqual(p["teammate"]["animal"], "elephant")
        self.assertEqual(persona.choose(facts(days=10, repos=(30,)))["animal"] != "hatchling", True)

    def test_teammate_is_opposite_on_all_three(self):
        ant = persona.choose(facts(repos=(100,), files=1.0))
        self.assertEqual((ant["animal"], ant["teammate"]["animal"]), ("ant", "octopus"))
        bee = persona.choose(facts(repos=(40, 30, 30), files=1.0))
        self.assertEqual((bee["animal"], bee["teammate"]["animal"]), ("bee", "bear"))

    def test_one_repo_is_focused(self):
        p = persona.choose(facts(repos=(7,), days=7))
        self.assertEqual(p["range_share"], 1.0)

    def test_busiest_fifth_ties_are_deterministic(self):
        f = facts(days=15, repos=(30,))
        f["totals"]["by_day"] = {f"2026-01-{i + 1:02d}": 2 for i in range(15)}
        self.assertEqual(persona.choose(f)["rhythm_share"], 0.2)     # 3 of 15 days, 6 of 30 commits
        self.assertEqual(persona.choose(f), persona.choose(f))

    def test_no_areas_returns_none(self):
        self.assertIsNone(persona.choose(facts(area=None)))
        f = facts()
        del f["totals"]["clock"]
        self.assertIsNone(persona.choose(f))

    def test_no_commits_returns_none(self):
        self.assertIsNone(persona.choose({"repos": [], "totals": {"commits": 0}}))


class TestTeammate(unittest.TestCase):
    def test_teammate_area_rules(self):
        t = persona.choose(facts(tests=0.14))["teammate"]
        self.assertEqual((t["area"], t["reason"], t["value"]), ("Tests", "tests", 0.14))
        t = persona.choose(facts(tests=0.30, docs=0.05))["teammate"]
        self.assertEqual((t["area"], t["reason"], t["value"]), ("Docs", "docs", 0.05))
        t = persona.choose(facts(tests=0.30, docs=0.20, area="Python"))["teammate"]
        self.assertEqual((t["area"], t["reason"], t["value"]), ("Tests", "complement", None))
        t = persona.choose(facts(tests=0.05, docs=0.05, area="Tests"))["teammate"]
        self.assertEqual(t["area"], "Docs")
        t = persona.choose(facts(tests=0.9, docs=0.05, area="Docs"))["teammate"]
        self.assertEqual((t["area"], t["reason"]), ("Python", "complement"))

    @staticmethod
    def with_areas(f, **shares):
        n = f["totals"]["commits"]
        f["totals"]["areas"] = [{"area": a.replace("_", " & "), "commits": round(s * n), "share": s}
                                for a, s in sorted(shares.items(), key=lambda kv: -kv[1])]
        return f

    def test_top_area_is_code_first(self):
        # docs edits ride along with code changes; your gear and title come from the code you write
        f = self.with_areas(facts(), Docs=0.45, Python=0.35, Tests=0.2)
        p = persona.choose(f)
        self.assertEqual((p["area"], p["area_share"], p["noun"]), ("Python", 0.35, "Pipeline Builder"))

    def test_docs_or_tests_win_only_over_half(self):
        p = persona.choose(self.with_areas(facts(), Docs=0.6, Python=0.4))
        self.assertEqual((p["area"], p["area_share"]), ("Docs", 0.6))
        p = persona.choose(self.with_areas(facts(), Docs=0.5, Python=0.3, Tests=0.2))
        self.assertEqual(p["area"], "Python")
        p = persona.choose(self.with_areas(facts(), Docs=0.3, Tests=0.2))   # no code area at all
        self.assertEqual(p["area"], "Docs")

    def test_complement_skips_an_area_you_already_work_in(self):
        # a Docs person who also writes plenty of Python should not be matched with a Python teammate
        f = self.with_areas(facts(tests=0.30, docs=0.9), Docs=0.6, Python=0.3, SQL_Data=0.1)
        t = persona.choose(f)["teammate"]
        self.assertEqual((t["area"], t["reason"]), ("CI & Config", "complement"))
        # the plain complement still stands when you barely touch it
        f = self.with_areas(facts(tests=0.30, docs=0.9), Docs=0.9, Python=0.1)
        self.assertEqual(persona.choose(f)["teammate"]["area"], "Python")

    def test_missing_docs_share_skips_the_docs_rule(self):
        f = facts(tests=0.30, area="Web & UI")
        del f["totals"]["docs_commit_share"]
        t = persona.choose(f)["teammate"]
        self.assertEqual((t["area"], t["reason"]), ("CI & Config", "complement"))

    def test_gear_and_nouns_follow_the_area(self):
        p = persona.choose(facts(area="SQL & Data", tests=0.1))
        self.assertEqual((p["gear"], p["noun"]), ("magnifier", "Query Composer"))
        self.assertEqual((p["teammate"]["gear"], p["teammate"]["noun"]), ("net", "Safety Netter"))

    def test_teammate_part_fewest_commits_per_hour_with_ties(self):
        # you: all day; early and evening both empty (tie at 0/h): evening is further from day? both are 1 away;
        # night is 2 away but has commits. Tie between early and evening goes to list order: early.
        p = persona.choose(facts(part_commits=[0, 90, 0, 10]))
        self.assertEqual((p["part"], p["teammate"]["part"]), ("day", "early"))
        # you: night; early empty, evening empty -> both 1 away from night; day (2 away) also empty: day wins
        p = persona.choose(facts(part_commits=[0, 0, 0, 100], by_hour={22: 100}))
        self.assertEqual((p["part"], p["teammate"]["part"]), ("night", "day"))

    def test_peak_hour_is_inside_the_persona_part(self):
        # overall busiest hour is 14:00 (day), but per hour the night part wins; peak must be a night hour
        by_hour = {14: 30, 22: 20, 23: 18, 1: 10}
        p = persona.choose(facts(by_hour=by_hour, part_commits=[0, 30, 0, 48], repos=(78,)))
        self.assertEqual(p["part"], "night")
        self.assertEqual(p["peak_hour"], 22)

    def test_cut_offs_are_in_the_facts_so_the_card_can_quote_them(self):
        self.assertEqual(persona.choose(facts())["cutoffs"], {"bursty": 0.5, "focused": 0.6, "small_files": 2})

    def test_claude_share_is_co_written_commits_over_commits(self):
        f = facts(repos=(40,))
        f["totals"]["claude_assisted_commits"] = 6
        self.assertEqual(persona.choose(f)["claude_share"], 0.15)
        del f["totals"]["claude_assisted_commits"]
        self.assertEqual(persona.choose(f)["claude_share"], 0.0)

    def test_alias_has_no_repo_labels(self):
        self.assertNotIn("SECRETLABEL", json.dumps(persona.choose(facts(repos=(50, 30)))))


if __name__ == "__main__":
    unittest.main()
