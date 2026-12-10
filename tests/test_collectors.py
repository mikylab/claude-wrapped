"""Collector tests on fully fictional fixtures (examples/make_fixtures.py)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "wrapped" / "scripts"))
sys.path.insert(0, str(ROOT / "examples"))

import collect_claude  # noqa: E402
import collect_git  # noqa: E402
import config  # noqa: E402
import make_fixtures  # noqa: E402


def other_spellings(path: Path, tmp: Path) -> list[str]:
    """The same folder written differently: other case and slashes (Windows), and through a symlink if allowed."""
    import os
    out = [str(path).upper(), str(path).replace("/", "\\").lower() + "\\"] if os.name == "nt" else []
    link = tmp / f"link-to-{path.name}"
    try:
        if not link.exists():
            link.symlink_to(path, target_is_directory=True)
        out.append(link.as_posix())
    except OSError:
        pass                      # no symlink rights here (Windows without developer mode)
    return out


class FixtureCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="wrapped-test-"))
        cls.fx = make_fixtures.build(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def cfg(self, **over):
        return config.load(self.fx["config"], overrides=over, user_config=None)

    def git_facts(self, **over):
        return collect_git.collect(self.cfg(**over))

    def repo(self, facts, label):
        return next(r for r in facts["repos"] if r["label"] == label)


class TestLooseEndsBranch(unittest.TestCase):
    """Unmerged means not in the main branch, whichever branch you happen to have checked out."""

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(prefix="wrapped-le-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        for args in (["init", "-q", "-b", "main"], ["config", "user.email", "a@example.com"],
                     ["config", "user.name", "A"], ["commit", "-q", "--allow-empty", "-m", "one"],
                     ["switch", "-q", "-c", "feature"], ["commit", "-q", "--allow-empty", "-m", "two"]):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)

    def test_unmerged_is_measured_against_main_not_the_checked_out_branch(self):
        self.assertEqual(collect_git.loose_ends(self.repo, [])["unmerged_branches"], 1)

    def test_local_main_ahead_of_origin_is_not_unmerged(self):
        # a clone whose main has a merged-but-unpushed branch: nothing is unmerged (the commits are unpushed)
        clone = self.repo.parent / (self.repo.name + "-clone")
        self.addCleanup(shutil.rmtree, clone, True)
        run = lambda *a: subprocess.run(["git", "-C", str(clone), *a], check=True, capture_output=True)  # noqa: E731
        subprocess.run(["git", "clone", "-q", "-b", "main", str(self.repo), str(clone)], check=True,
                       capture_output=True)
        for args in (["config", "user.email", "a@example.com"], ["config", "user.name", "A"],
                     ["remote", "set-head", "origin", "main"], ["commit", "-q", "--allow-empty", "-m", "local"],
                     ["switch", "-q", "-c", "feat"], ["commit", "-q", "--allow-empty", "-m", "feat"],
                     ["switch", "-q", "main"], ["merge", "-q", "--no-ff", "-m", "merge", "feat"]):
            run(*args)
        le = collect_git.loose_ends(clone, [])
        self.assertEqual(le["unmerged_branches"], 0)
        self.assertGreater(le["unpushed_commits"], 0)


class TestGitCollector(FixtureCase):
    def test_author_filtering_excludes_teammates(self):
        tp = self.repo(self.git_facts(), "transit-pipeline")
        self.assertEqual(tp["mine"]["commits"], 24)        # 9, plus 15 one-file commits for the nerd-out facts
        self.assertEqual({o["name"]: o["commits"] for o in tp["others"]}, {"Sam Okafor": 2})
        # the teammate's fixed-report engine and its PR #7 must not be credited to the person
        self.assertNotIn(7, tp["mine"]["refs"])
        self.assertFalse(any("report engine" in s["subject"].lower() for s in tp["subjects"]))

    def test_multi_identity_merging(self):
        f = self.git_facts()
        self.assertEqual(f["totals"]["commits"], 26)
        only_first = self.git_facts(identity={"names": ["Alex Taylor"], "emails": ["alex@example.com"]})
        self.assertEqual(only_first["totals"]["commits"], 26 - 4)  # 3 model steps + dark mode used identity 2

    def test_median_files_per_commit(self):
        # Alex's 26 commits change 1,1,1,1,1,2,1,3,1 and fifteen 1s (transit-pipeline) and 1,2 (dashboards)
        # files: median 1
        self.assertEqual(self.git_facts()["totals"]["median_files_per_commit"], 1.0)
        june = self.git_facts(window={"start": "2026-06-01", "end": "2026-06-30"})
        self.assertEqual(june["totals"]["median_files_per_commit"], 2.0)   # retry (2), schema (1), docs (3)

    def test_docs_touching_counts(self):
        t = self.git_facts()["totals"]
        self.assertEqual(t["commits_touching_docs"], 2)     # docs/loader.md; CHANGELOG/README/ADR
        self.assertEqual(t["docs_commit_share"], round(2 / 26, 4))

    def test_all_files_excluded_counts_as_zero_files(self):
        repos = {"include": [self.fx["unicode"].as_posix()], "exclude": [], "exclude_paths": ["dé/*"]}
        f = self.git_facts(repos=repos)
        self.assertEqual(f["totals"]["commits"], 1)          # its one file is excluded; the commit still counts
        self.assertEqual(f["totals"]["median_files_per_commit"], 0.0)

    def test_identity_match_by_email_only(self):
        f = self.git_facts(identity={"names": [], "emails": ["ATAYLOR@users.noreply.example.com"]})
        self.assertEqual(f["totals"]["commits"], 4)

    def test_date_window(self):
        f = self.git_facts()
        self.assertEqual(f["totals"]["first_commit"], "2026-01-01")     # 00:01 local; Dec 31 20:00 is outside
        self.assertEqual(f["totals"]["last_commit"], "2026-11-20")
        narrow = self.git_facts(window={"start": "2026-03-01", "end": "2026-03-31"})
        self.assertEqual(narrow["totals"]["commits"], 6)

    def test_window_respects_timezone(self):
        # 2025-12-31 20:00 -07:00 is 2026-01-01 03:00 UTC
        utc = self.git_facts(window={"timezone": "UTC"})
        self.assertEqual(utc["totals"]["commits"], 27)
        self.assertEqual(utc["totals"]["first_commit"], "2026-01-01")

    def test_excluded_and_non_git_repos_skipped(self):
        f = self.git_facts()
        self.assertEqual({r["label"] for r in f["repos"]}, {"transit-pipeline", "dashboards"})
        self.assertEqual({s["reason"] for s in f["skipped_repos"]}, {"excluded", "not a git repo"})

    def test_exclude_matches_other_spellings_of_the_path(self):
        for variant in other_spellings(self.fx["dotfiles"], self.tmp):
            with self.subTest(variant=variant):
                f = self.git_facts(repos={"exclude": [variant]})
                self.assertNotIn("dotfiles", {r["label"] for r in f["repos"]})
                self.assertIn({"repo": "dotfiles", "reason": "excluded"}, f["skipped_repos"])

    def test_non_ascii_paths_are_read_unquoted(self):
        repos = {"include": [self.fx["unicode"].as_posix()], "exclude": []}
        f = self.git_facts(repos=repos)
        self.assertEqual([(a["area"], a["commits"]) for a in f["totals"]["areas"]], [("Python", 1)])
        f = self.git_facts(repos={**repos, "exclude_paths": ["dé/*"]})
        self.assertEqual([a["area"] for a in f["totals"]["areas"]], ["Other"])

    def test_busiest_and_counts(self):
        t = self.git_facts()["totals"]
        self.assertEqual(t["busiest_month"], {"month": "2026-03", "commits": 6})
        self.assertEqual(t["busiest_day"], {"date": "2026-03-03", "commits": 3})
        self.assertEqual(t["claude_assisted_commits"], 1)
        self.assertEqual(t["refs"], [20, 21, 22, 41, 42])
        self.assertAlmostEqual(sum(a["share"] for a in t["areas"]), 1.0, places=3)

    def test_unmerged_branch_commits_are_counted_once(self):
        tp = self.repo(self.git_facts(), "transit-pipeline")
        self.assertEqual(tp["mine"]["by_day"].get("2026-07-01"), 1)

    def test_worktrees_and_second_clones_count_once(self):
        fx = self.fx
        inc = [fx["transit"].as_posix(), fx["worktree"].as_posix(), fx["dashboards"].as_posix(),
               fx["clone"].as_posix()]
        f = self.git_facts(repos={"include": inc, "exclude": []})
        self.assertEqual(f["totals"]["commits"], 26)
        self.assertEqual(f["claude_authored_commits"], 1)
        self.assertEqual(f["top_collaborators"][0], {"name": "Sam Okafor", "commits": 4})
        self.assertEqual([s["reason"] for s in f["skipped_repos"]], ["same repository as one listed earlier"])
        self.assertEqual(self.repo(f, "dashboards-copy")["mine"]["commits"], 0)
        # the first repo listed that has a commit gets it; the total does not change
        f = self.git_facts(repos={"include": [fx["clone"].as_posix(), fx["dashboards"].as_posix()], "exclude": []})
        self.assertEqual(f["totals"]["commits"], 2)
        self.assertEqual(self.repo(f, "dashboards-copy")["mine"]["commits"], 2)
        self.assertEqual(self.repo(f, "dashboards")["mine"]["commits"], 0)

    def test_stash_and_notes_are_not_commits(self):
        tp = self.repo(self.git_facts(), "transit-pipeline")
        self.assertNotIn("2026-08-01", tp["mine"]["by_day"])     # the note's and the stash's day
        self.assertEqual(tp["mine"]["commits"], 24)

    def test_repo_with_no_commits_yet(self):
        f = self.git_facts(repos={"include": [self.fx["empty"].as_posix()], "exclude": []})
        self.assertEqual((f["totals"]["commits"], f["skipped_repos"], len(f["repos"])), (0, [], 1))

    def test_collaborators(self):
        f = self.git_facts()
        # 2 commits + 1 co-authored in transit-pipeline, + 1 under a second name ("sokafor", same email)
        self.assertEqual(f["top_collaborators"][0], {"name": "Sam Okafor", "commits": 4})
        self.assertNotIn("sokafor", json.dumps(f))

    def test_teammate_alias_by_name_or_email(self):
        for key in ("sokafor", "SAM@example.com", "Sam Okafor"):
            f = self.git_facts(teammates={"aliases": {key: "Samira Okafor"}})
            self.assertEqual(f["top_collaborators"][0], {"name": "Samira Okafor", "commits": 4}, key)

    def test_commits_authored_by_claude_are_their_own_bucket(self):
        f = self.git_facts()
        self.assertEqual(f["claude_authored_commits"], 1)
        self.assertNotIn("Claude", [c["name"] for c in f["top_collaborators"]])
        db = self.repo(f, "dashboards")
        self.assertEqual(db["mine"]["commits"], 2)
        self.assertNotIn("Claude", [o["name"] for o in db["others"]])

    def test_redaction_of_subjects(self):
        tp = self.repo(self.git_facts(), "transit-pipeline")
        text = json.dumps(tp["subjects"])
        self.assertNotIn("alex@example.com", text)
        self.assertIn("[redacted]", text)

    def test_redaction_covers_newer_token_shapes(self):
        redact = config.redactor(self.cfg())
        # built from pieces so no secret scanner mistakes the test for a leak; AKIA...EXAMPLE is AWS's own sample
        samples = ["github" + "_pat_" + "11ABCDEFG0" * 3, "xox" + "e-" + "1234567890-abcdef", "AKIAIOSFODNN7EXAMPLE",
                   "gl" + "pat-" + "abcdefghij1234567890"]
        for s in samples:
            self.assertEqual(redact(f"fix {s} leak"), "fix [redacted] leak", s)

    def test_docs_summaries_never_follow_a_symlink(self):
        repo = self.tmp / "linked-readme"
        make_fixtures._init(repo)
        make_fixtures._commit(repo, ("Me", "me@example.com"), "2026-03-01T10:00:00+00:00", "base", {"a.py": "a\n"})
        outside = self.tmp / "outside-secret.txt"
        outside.write_text("# Outside\n\nSECRET_OUTSIDE_TEXT here.\n", encoding="utf-8")
        try:
            (repo / "README.md").symlink_to(outside)
        except OSError:
            self.skipTest("no symlink rights here")
        self.assertNotIn("readme", collect_git.doc_summaries(repo, [], lambda s: s))

    def test_alias_counts_claude_project_patterns_instead_of_copying_them(self):
        import merge_facts
        over = {"repo_names": "alias", "claude_projects": {"include": ["*"], "exclude": ["*acme-client*"]}}
        manifest = merge_facts.manifest_settings(self.cfg(privacy=over))
        self.assertNotIn("acme-client", json.dumps(manifest))
        self.assertEqual(manifest["claude_projects"], {"include_patterns": 1, "exclude_patterns": 1})
        real = merge_facts.manifest_settings(self.cfg(privacy={**over, "repo_names": "real"}))
        self.assertIn("*acme-client*", json.dumps(real))

    def test_loose_ends_ignore_env_and_excluded_paths(self):
        le = self.repo(self.git_facts(), "transit-pipeline")["loose_ends"]
        self.assertEqual(le["unmerged_branches"], 1)
        self.assertEqual(le["uncommitted_files"], 1)  # notes.txt only; .env and data/ ignored

    def test_docs_summaries(self):
        docs = self.repo(self.git_facts(), "transit-pipeline")["docs"]
        self.assertIn("Loads ridership data", docs["readme"])
        self.assertIn("- Retry logic", docs["changelog"])
        self.assertEqual(docs["decisions"], ["Use SQL models over notebooks"])

    def test_no_secrets_or_dotenv_in_output(self):
        text = json.dumps(self.git_facts(privacy={"preset": "open"}))
        for s in make_fixtures.SECRETS:
            self.assertNotIn(s, text)

    def test_strict_preset(self):
        f = self.git_facts(privacy={"preset": "strict"})
        self.assertEqual({r["label"] for r in f["repos"]}, {"Project A", "Project B"})
        tp = f["repos"][0]
        self.assertNotIn("subjects", tp)
        self.assertNotIn("docs", tp)
        self.assertNotIn("loose_ends", tp)
        self.assertEqual(f["top_collaborators"], [])
        self.assertNotIn("Sam", json.dumps(f))

    def test_teammate_display_modes(self):
        f = self.git_facts(privacy={"teammates": "initials"})
        self.assertEqual(f["top_collaborators"][0]["name"], "S.O.")

    def test_clock(self):
        c = self.git_facts()["totals"]["clock"]
        self.assertEqual([p["key"] for p in c["parts"]], ["early", "day", "evening", "night"])
        self.assertEqual([(p["start"], p["end"]) for p in c["parts"]], [(5, 9), (9, 17), (17, 21), (21, 5)])
        self.assertEqual(c["parts"][c["top"]]["label"], "Nine-to-five")    # the persona card's word too
        self.assertEqual(c["parts"][1]["commits"], 25)            # all but the 00:01 commit
        self.assertEqual(c["parts"][1]["share"], round(25 / 26, 4))
        self.assertEqual(c["top_weekday"], {"day": "Wednesday", "commits": 7})
        self.assertEqual(c["weekend_share"], round(6 / 26, 4))

    def test_clock_label_is_by_density_not_volume(self):
        import datetime as dt
        at = lambda h: {"t": dt.datetime(2026, 3, 2, h)}  # noqa: E731
        c = collect_git.clock_facts([at(10)] * 6 + [at(18)] * 4)    # 6 over 8 hours, 4 over 4 hours
        self.assertEqual(c["parts"][c["top"]]["label"], "Evening shift")
        c = collect_git.clock_facts([at(23), at(2), at(4)])
        self.assertEqual(c["parts"][c["top"]]["label"], "Night owl")
        self.assertEqual(c["weekend_share"], 0.0)
        self.assertIsNone(collect_git.clock_facts([]))
        self.assertEqual(collect_git.summarize([]), {"commits": 0})

    def test_longest_streak_has_dates(self):
        t = self.git_facts()["totals"]
        self.assertEqual(t["longest_streak"], {"days": 2, "start": "2026-03-03", "end": "2026-03-04"})
        self.assertEqual(t["longest_streak_days"], 2)

    def test_loose_end_totals(self):
        self.assertEqual(self.git_facts()["loose_ends"], {
            "repos": 2, "unmerged_branches": 1, "unpushed_commits": 4, "uncommitted_files": 1})
        self.assertNotIn("loose_ends", self.git_facts(privacy={"loose_ends": False}))

    def test_by_week_covers_the_window(self):
        t = self.git_facts()["totals"]
        self.assertEqual(len(t["by_week"]), 53)                         # 2026 window: Mon Dec 29 2025 .. Mon Dec 28
        self.assertEqual(sum(t["by_week"].values()), t["commits"])
        self.assertEqual(list(t["by_week"]), sorted(t["by_week"]))
        self.assertEqual((min(t["by_week"]), max(t["by_week"])), ("2025-12-29", "2026-12-28"))

    def test_by_week_non_calendar_window(self):
        t = self.git_facts(window={"start": "2025-07-01", "end": "2026-06-30", "timezone": "UTC"})["totals"]
        self.assertEqual(min(t["by_week"]), "2025-06-30")
        self.assertEqual(sum(t["by_week"].values()), t["commits"])

    def test_moments(self):
        m = self.git_facts()["totals"]["moments"]
        self.assertEqual(m["leet"], "13:37")
        self.assertEqual(m["after_midnight"], "00:01")
        self.assertEqual(m["fastest_pair_seconds"], 9)
        self.assertEqual(m["longest_break"], {"days": 23, "back_on": "2026-02-03"})
        self.assertTrue(m["pi_time"])
        self.assertEqual(set(m["special_days"]) >= {"new_year", "pi_day", "halloween", "programmers_day"}, True)
        self.assertEqual(m["special_days"]["programmers_day"], "2026-09-13")
        self.assertEqual(m["hex_word"], "dead")
        self.assertEqual(m["friday_after_4"], 1)          # Dark mode, Friday Nov 20 at 16:30
        self.assertEqual(m["lunch"], 3)                   # model step 2 at 12:00, the Halloween pair at 12:15
        self.assertEqual(m["max_repos_one_day"], 1)
        self.assertEqual(m["max_files_one_commit"], 3)
        self.assertNotIn("last_of_year", m)

    def test_moments_rules(self):
        import datetime as dt
        tz = dt.timezone(dt.timedelta(hours=-7))

        def c(when, files=1, repo=0, h="0" * 40):
            return {"t": dt.datetime.fromisoformat(when).replace(tzinfo=tz), "n_files": files, "repo": repo,
                    "hash": h}
        start, end = dt.date(2026, 1, 1), dt.date(2026, 12, 31)
        self.assertEqual(collect_git.moments([], start, end), {})
        mine = [c("2026-02-13T02:47:10", h="fab" + "0" * 37), c("2026-02-13T03:10:00", h="beef" + "1" * 36),
                c("2026-02-14T12:34:00", repo=1, h="c0ffee" + "2" * 34), c("2026-02-14T13:00:00", files=4),
                c("2026-12-25T10:00:00"), c("2026-12-31T23:59:30")]
        m = collect_git.moments(mine, start, end)
        self.assertEqual(m["latest_night"], {"time": "03:10", "date": "2026-02-13"})
        self.assertNotIn("after_midnight", m)
        self.assertEqual(m["leet"], "12:34")
        self.assertEqual(m["hex_word"], "c0ffee")                    # longest first
        self.assertEqual(m["special_days"], {"friday_13th": "2026-02-13", "christmas": "2026-12-25",
                                             "new_years_eve": "2026-12-31"})
        self.assertEqual(m["last_of_year"], {"time": "23:59", "date": "2026-12-31"})
        self.assertEqual(m["max_repos_one_day"], 2)
        self.assertEqual(m["max_files_one_commit"], 4)
        self.assertEqual(m["single_file_share"], round(5 / 6, 4))
        self.assertEqual(m["busiest_day_ratio"], 1.3)                # busiest 2 over an average of 6 / 4
        self.assertEqual(m["longest_break"], {"days": 313, "back_on": "2026-12-25"})
        self.assertEqual((m["hours_used"], m["weekdays_used"], m["months_used"]), (6, 3, 2))
        self.assertEqual(m["minute_mode"], {"minute": 0, "commits": 2, "share": round(2 / 6, 4)})
        self.assertEqual(m["fastest_pair_seconds"], 22 * 60 + 50)
        self.assertNotIn("pi_time", m)
        # a cherry-pick keeps the author date under a new hash: a 0-second gap is not a fast pair
        twins = [c("2026-02-14T13:00:00"), c("2026-02-14T13:00:00"), c("2026-02-14T13:00:07")]
        self.assertEqual(collect_git.moments(twins, start, end)["fastest_pair_seconds"], 7)
        self.assertNotIn("fastest_pair_seconds",
                         collect_git.moments([c("2026-02-14T13:00:00"), c("2026-02-14T13:00:00")], start, end))
        one = collect_git.moments([c("2026-02-14T13:00:00", h="1" * 40)], start, end)
        for key in ("hex_word", "fastest_pair_seconds", "longest_break", "latest_night", "leet", "special_days"):
            self.assertNotIn(key, one)

    def test_no_hashes_or_timestamps_stored(self):
        import re
        text = json.dumps(self.git_facts())
        self.assertIsNone(re.search(r"\b[0-9a-f]{12,40}\b", text))
        self.assertIsNone(re.search(r"T\d\d:\d\d:\d\d", text))

    def test_repos_are_not_modified(self):
        before = subprocess.run(["git", "-C", str(self.fx["transit"]), "status", "--porcelain"],
                                capture_output=True, text=True).stdout
        head = subprocess.run(["git", "-C", str(self.fx["transit"]), "rev-parse", "HEAD"],
                              capture_output=True, text=True).stdout
        self.git_facts()
        self.assertEqual(before, subprocess.run(["git", "-C", str(self.fx["transit"]), "status", "--porcelain"],
                                                capture_output=True, text=True).stdout)
        self.assertEqual(head, subprocess.run(["git", "-C", str(self.fx["transit"]), "rev-parse", "HEAD"],
                                              capture_output=True, text=True).stdout)


class TestMergedCopiesCountOnce(FixtureCase):
    """A squash or rebase merge leaves the old branch's commits behind under other hashes: the work counts once."""
    ME = ("Me Person", "me@example.com")

    def make_repo(self, name: str) -> Path:
        repo = self.tmp / name
        make_fixtures._init(repo)
        # merge and rebase want an identity of their own; CI runners have no global one
        make_fixtures._git(repo, "config", "user.name", self.ME[0])
        make_fixtures._git(repo, "config", "user.email", self.ME[1])
        make_fixtures._commit(repo, self.ME, "2026-03-01T10:00:00+00:00", "base", {"a.py": "a\n"})
        make_fixtures._git(repo, "switch", "-q", "-c", "feat")
        make_fixtures._commit(repo, self.ME, "2026-03-02T10:00:00+00:00", "feat one", {"b.py": "b\n"})
        make_fixtures._commit(repo, self.ME, "2026-03-03T10:00:00+00:00", "feat two", {"c.py": "c\n"})
        make_fixtures._git(repo, "switch", "-q", "main")
        make_fixtures._commit(repo, self.ME, "2026-03-03T12:00:00+00:00", "main moves on", {"d.py": "d\n"})
        return repo

    def commits(self, repo: Path) -> int:
        f = collect_git.collect(self.cfg(repos={"include": [repo.as_posix()], "exclude": []},
                                         identity={"names": [self.ME[0]], "emails": [self.ME[1]]}))
        return f["totals"]["commits"]

    def test_squash_merge_with_the_old_branch_still_there(self):
        repo = self.make_repo("squashed")
        make_fixtures._git(repo, "merge", "-q", "--squash", "feat")
        make_fixtures._git(repo, "commit", "-q", "-m", "Feat (#7)", env=make_fixtures._as(
            self.ME, "2026-03-04T10:00:00+00:00"))
        self.assertEqual(self.commits(repo), 3)          # base, main moves on, the squash; not feat one/two too

    def test_unmerged_branch_still_counts(self):
        self.assertEqual(self.commits(self.make_repo("unmerged")), 4)

    def test_rebase_merge_with_the_old_branch_still_there(self):
        repo = self.make_repo("rebased")
        make_fixtures._git(repo, "switch", "-q", "-c", "copy", "feat")
        make_fixtures._git(repo, "rebase", "-q", "main", env=make_fixtures._as(self.ME, "2026-03-05T10:00:00+00:00"))
        make_fixtures._git(repo, "switch", "-q", "main")
        make_fixtures._git(repo, "merge", "-q", "--ff-only", "copy")
        make_fixtures._git(repo, "branch", "-q", "-D", "copy")
        self.assertEqual(self.commits(repo), 4)          # feat one/two once, though feat still has the originals


class TestAliasLeaks(FixtureCase):
    REAL_NAMES = ["transit-pipeline", "dashboards", "dotfiles", "not-a-repo", "broken", "Transit Pipeline",
                  "feature/unfinished", "main",                      # branches
                  "reviewer", "planner", "ship", "superpowers", "wrapped"]   # agents, commands, plugins, skills

    def test_alias_keeps_every_real_name_out_of_facts(self):
        import re
        import merge_facts
        cfg = self.cfg(window={"timezone": "UTC"}, privacy={"repo_names": "alias"},
                       repos={"include": [*self.cfg()["repos"]["include"], self.fx["broken"].as_posix()]})
        git = collect_git.collect(cfg)
        facts = merge_facts.merge(cfg, git, collect_claude.collect(cfg, self.fx["claude_home"]))
        text = json.dumps(facts)
        for name in self.REAL_NAMES:
            self.assertIsNone(re.search(rf"(?<![\w/-]){re.escape(name)}(?![\w/-])", text), name)
        # the counts are still there
        self.assertEqual(len(facts["privacy_manifest"]["repos_skipped"]), 3)
        self.assertEqual(git["loose_ends"]["unmerged_branches"], 1)
        tp = git["repos"][0]
        self.assertEqual(tp["docs"], {"changelog": 3, "decisions": 1, "readme": 1})
        self.assertEqual(facts["claude"]["setup"], {"skills": 1, "agents": 2, "commands": 1, "plugins": 1, "hooks": 2})

    def test_branch_names_are_never_kept(self):
        le = self.repo(self.git_facts(), "transit-pipeline")["loose_ends"]
        self.assertEqual(set(le), {"unmerged_branches", "unpushed_commits", "uncommitted_files"})

    def test_aliases_go_past_z(self):
        self.assertEqual([collect_git.alias_label(n) for n in (0, 25, 26, 27, 51, 52, 701, 702)],
                         ["Project A", "Project Z", "Project AA", "Project AB", "Project AZ", "Project BA",
                          "Project ZZ", "Project AAA"])


class TestFailuresAreFriendly(FixtureCase):
    def fake_git(self, fail):
        """subprocess.run for collect_git that calls `fail(args)` first: it may raise or return a result."""
        real = subprocess.run

        def run(args, *a, **kw):
            got = fail(args)
            return got if got is not None else real(args, *a, **kw)
        return mock.patch.object(collect_git.subprocess, "run", side_effect=run)

    def only(self, *repos):
        return {"repos": {"include": [r.as_posix() for r in repos], "exclude": []}}

    def test_a_repo_git_cannot_read_is_skipped_not_fatal(self):
        f = self.git_facts(**self.only(self.fx["broken"], self.fx["transit"]))
        self.assertEqual(f["totals"]["commits"], 24)
        self.assertEqual(f["skipped_repos"], [{"repo": "broken", "reason": "git could not read it"}])

    def test_dubious_ownership_is_a_skip_reason(self):
        transit = str(self.fx["transit"])

        def fail(args):
            if transit in args:
                return subprocess.CompletedProcess(args, 128, "", f"fatal: detected dubious ownership in "
                                                                  f"repository at '{transit}'\n")
        with self.fake_git(fail):
            f = self.git_facts(**self.only(self.fx["transit"], self.fx["dashboards"]))
        self.assertEqual(f["totals"]["commits"], 2)
        self.assertEqual(f["skipped_repos"], [{"repo": "transit-pipeline", "reason":
                                               "git refused it: owned by another user (see git safe.directory)"}])

    def test_a_slow_repo_is_skipped(self):
        def fail(args):
            if "log" in args and str(self.fx["transit"]) in args:
                raise subprocess.TimeoutExpired(args, 1)
        with self.fake_git(fail):
            f = self.git_facts(**self.only(self.fx["transit"], self.fx["dashboards"]))
        self.assertEqual(f["totals"]["commits"], 2)
        self.assertEqual(f["skipped_repos"], [{"repo": "transit-pipeline", "reason": "git took too long"}])

    def test_git_log_walks_all_history(self):
        # --since stops walking at the first commit older than the date, so a newer commit behind an out-of-order
        # one was silently dropped; the window is checked per commit instead
        calls = []
        with self.fake_git(lambda args: calls.append(list(args))):
            self.git_facts(**self.only(self.fx["transit"]))
        log = next(c for c in calls if "log" in c)
        self.assertFalse(any(a.startswith(("--since", "--after", "--max-age")) for a in log), log)

    def test_commit_behind_an_older_one_is_still_counted(self):
        # the fixture's November commit has an April commit after it in history
        f = self.git_facts(window={"start": "2026-11-01", "end": "2026-11-30", "timezone": "UTC"})
        self.assertGreaterEqual(f["totals"]["commits"], 1)

    def run_main(self, out: Path, *extra: str) -> tuple[int, str]:
        import contextlib
        import io
        import run
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = run.main(["--out-dir", str(out), "--no-claude", "--no-card-images", "--no-open", *extra])
        return code, buf.getvalue()

    def settings_folder(self, name: str, text: str) -> Path:
        out = self.tmp / name
        out.mkdir()
        (out / "wrapped.toml").write_text(text, encoding="utf-8")
        return out

    def good_toml(self) -> str:
        import autoconfig
        return autoconfig.render_toml({"name": "Alex Taylor", "names": ["Alex Taylor", "ataylor"], "emails": [],
                                       "repos": [self.fx["transit"].as_posix()], "start": "2026-01-01",
                                       "end": "2026-12-31"})

    def assert_one_line(self, code: int, text: str, *needles: str):
        self.assertNotEqual(code, 0, text)
        self.assertNotIn("Traceback", text)
        lines = [ln for ln in text.splitlines() if not ln.startswith("settings: using")]
        self.assertEqual(len(lines), 1, text)
        for n in needles:
            self.assertIn(n, text)

    def test_run_reports_config_problems_in_one_line(self):
        cases = {
            "bad-theme": (self.good_toml().replace('theme = "editor"', 'theme = "pink"'), "brand.theme"),
            "bad-toml": (self.good_toml() + "\n[[[\n", "wrapped.toml"),
            "no-identity": (self.good_toml().replace('names = ["Alex Taylor", "ataylor"]', "names = []"), "identity"),
            "bad-date": (self.good_toml().replace('start = "2026-01-01"', 'start = "2026-13-01"'), "window"),
            "bad-zone": (self.good_toml().replace('timezone = "commit"', 'timezone = "Mars/Olympus_Mons"'),
                         "tzdata"),
        }
        for name, (text, needle) in cases.items():
            with self.subTest(name):
                self.assert_one_line(*self.run_main(self.settings_folder(name, text)), needle)

    def test_utc_needs_no_time_zone_database(self):
        # Python from python.org on Windows has no zone database without the tzdata package; UTC must still work
        import datetime as dt
        import zoneinfo
        from unittest import mock

        def no_database(key):
            raise zoneinfo.ZoneInfoNotFoundError(key)
        with mock.patch.object(zoneinfo, "ZoneInfo", no_database):
            for name in ("UTC", "utc", "Etc/UTC", "GMT"):
                with self.subTest(name):
                    _, _, tz = collect_git.parse_window(self.cfg(window={"timezone": name}))
                    self.assertEqual(tz, dt.timezone.utc)
            with self.assertRaises(config.ConfigError):
                collect_git.parse_window(self.cfg(window={"timezone": "America/Denver"}))

    def test_unknown_timezone_is_a_config_error(self):
        with self.assertRaises(config.ConfigError) as cm:
            collect_git.parse_window(self.cfg(window={"timezone": "Mars/Olympus_Mons"}))
        self.assertIn("pip install tzdata", str(cm.exception))
        self.assertIn('timezone = "commit"', str(cm.exception))

    def test_locked_card_images_are_one_line_not_a_traceback(self):
        import browser
        import export_cards
        out = self.settings_folder("locked-cards", self.good_toml())
        with mock.patch.object(browser, "find_browser", return_value="chrome"), \
                mock.patch.object(export_cards, "export", side_effect=browser.OutputLocked(out / "cards" / "01-intro.png")):
            import contextlib
            import io
            import run
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                code = run.main(["--out-dir", str(out), "--no-claude", "--no-open"])
        text = buf.getvalue()
        self.assertEqual(code, 0, text)
        self.assertNotIn("Traceback", text)
        self.assertIn("cards:    close 01-intro.png and rerun", text)

    def test_run_prints_the_persona_measures(self):
        out = self.settings_folder("persona-line", self.good_toml())
        code, text = self.run_main(out)
        self.assertEqual(code, 0, text)
        line = next(ln for ln in text.splitlines() if ln.startswith("persona:"))
        # Alex's transit-pipeline commits fall on 21 active days: steady, in one repo, one file at a time (before
        # 0.4's fixture commits they fell on 7 days, a Hatchling)
        self.assertIn("ant (steady, focused, small", line)
        self.assertIn("100% in one repo", line)
        facts = json.loads((out / "facts.json").read_text(encoding="utf-8"))
        self.assertEqual(facts["persona"]["animal"], "ant")
        self.assertEqual(facts["persona"]["active_days"], 21)
        self.assertEqual(facts["schema_version"], 4)

    def test_missing_git_is_one_clear_line(self):
        def fail(args):
            if args and args[0] == "git":
                raise FileNotFoundError(2, "No such file or directory")
        out = self.settings_folder("no-git", self.good_toml())
        with self.fake_git(fail):
            code, text = self.run_main(out)
        self.assert_one_line(code, text, "git was not found")


class TestClaudeCollector(FixtureCase):
    def facts(self, **over):
        over.setdefault("window", {"timezone": "UTC"})
        return collect_claude.collect(self.cfg(**over), self.fx["claude_home"])

    def test_counts(self):
        f = self.facts()
        self.assertEqual(f["sessions"], 4)                 # out-of-window and scratch excluded
        self.assertEqual(f["prompts"], 5)                  # tool results are not prompts
        self.assertEqual(f["assistant_turns"], 10)
        self.assertEqual(f["tokens"]["input_tokens"], 4400)
        self.assertEqual(f["tokens"]["output_tokens"], 251_000)
        self.assertEqual(f["tokens"]["cache_read_input_tokens"], 3000)
        self.assertNotIn("longest_session_minutes", f)     # wall clock, inflated by resumes: longest_sitting instead
        self.assertEqual(f["claude_code_versions"], {"first": "2.1.100", "last": "2.1.300", "count": 3})
        self.assertEqual(f["projects"], [{"project": "transit-pipeline", "sessions": 3},
                                         {"project": "dashboards", "sessions": 1}])
        self.assertEqual([(m["model"], m["share"]) for m in f["models"]],
                         [("claude-opus-5-5", 0.5), ("claude-sonnet-5-5", 0.3), ("claude-haiku-5-5-20261001", 0.2)])

    def test_version_count(self):
        self.assertGreaterEqual(self.facts()["claude_code_versions"]["count"], 1)
        self.assertEqual(self.facts()["claude_code_versions"]["count"], 3)    # 2.1.100, 2.1.120, 2.1.300

    def test_block_lines_and_resumed_copies_count_once(self):
        # every reply in sessions s1-s3 is written as two lines with one message.id, and s1 was resumed into a
        # second file that repeats it; none of that may add a session, turn, prompt, token or tool use
        self.assertTrue((self.fx["claude_home"] / "projects" / "C--work-transit-pipeline" / "s1-resumed.jsonl").is_file())
        f = self.facts()
        self.assertEqual((f["sessions"], f["assistant_turns"], f["prompts"]), (4, 10, 5))
        self.assertEqual(f["tokens"]["cache_creation_input_tokens"], 30)
        self.assertEqual(f["models"][0], {"model": "claude-opus-5-5", "share": 0.5})

    def test_records_with_odd_timestamps_are_skipped(self):
        for ts in (1767225600, None, ["2026-01-01"], {"t": 1}, "not a time"):
            line = json.dumps({"type": "user", "timestamp": ts, "message": {"content": "x"}})
            m = collect_claude.extract(line)
            self.assertTrue(m is None or collect_claude._parse_ts(m["timestamp"], None) is None, ts)

    def test_projects_follow_the_repo_not_the_folder_you_cd_into(self):
        import autoconfig
        tp, pd = self.fx["transit"], self.fx["dotfiles"]
        home = self.tmp / "cd-home"

        def write(folder: str, sid: str, cwds: list[str]):
            d = home / "projects" / folder
            d.mkdir(parents=True)
            with (d / f"{sid}.jsonl").open("w", encoding="utf-8") as fh:
                for i, cwd in enumerate(cwds):
                    fh.write(json.dumps({"type": "user" if i % 2 == 0 else "assistant", "sessionId": sid,
                                         "timestamp": f"2026-04-01T10:{i:02d}:00.000Z", "cwd": cwd,
                                         "message": {"content": "SECRET_PROMPT_TEXT"}}) + "\n")
        write(autoconfig.encode_project_folder(tp), "c1", [str(tp), str(tp / "src"), str(tp / "src")])
        # dotfiles is in repos.exclude: a session in a subfolder of it is excluded too
        write(autoconfig.encode_project_folder(pd), "c2", [str(pd / "sub"), str(pd / "sub")])
        # a cd from client-x into client-x/src stays client-x, which claude_projects.exclude leaves out
        write("C--work-client-x", "c3", ["C:/work/client-x", "C:/work/client-x/src", "C:/work/client-x/src"])
        f = collect_claude.collect(self.cfg(window={"timezone": "UTC"}, privacy={
            "claude_projects": {"include": ["*"], "exclude": ["*client-x*"]}}), home)
        self.assertEqual(f["projects"], [{"project": "transit-pipeline", "sessions": 1}])
        self.assertEqual((f["sessions"], f["prompts"], f["assistant_turns"]), (1, 2, 1))
        self.assertEqual(f["filtered_out_records"], 5)

    def _write(self, home: Path, rel: str, lines: list[dict]):
        p = home / "projects" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as fh:
            for ln in lines:
                fh.write(json.dumps(ln) + "\n")

    def _collect(self, home: Path):
        return collect_claude.collect(self.cfg(window={"timezone": "UTC"}), home)

    def test_home_folder_and_missing_cwd_never_become_a_project_name(self):
        home = self.tmp / "home-label"
        user_home = str(Path.home())
        rec = lambda sid, ts, cwd=None: {"type": "user", "sessionId": sid, "timestamp": ts,  # noqa: E731
                                         **({"cwd": cwd} if cwd else {}), "message": {"content": "x"}}
        self._write(home, "C--Users-someone/h1.jsonl", [rec("h1", "2026-04-01T10:00:00Z", user_home)])
        self._write(home, "C--Users-someone-secret-path/n1.jsonl", [rec("n1", "2026-04-02T10:00:00Z")])
        self._write(home, "C--work-plain/p1.jsonl", [rec("p1", "2026-04-03T10:00:00Z", "C:/work/plain")])
        f = self._collect(home)
        names = {p["project"] for p in f["projects"]}
        self.assertEqual(names, {"Other folders", "plain"})
        self.assertNotIn(Path.home().name, json.dumps(f["projects"]))
        self.assertNotIn("secret-path", json.dumps(f))

    def test_active_days_count_every_day_of_a_resumed_session(self):
        home = self.tmp / "days"
        lines = [{"type": "user", "sessionId": "d1", "timestamp": f"2026-04-0{d}T10:00:00Z", "cwd": "C:/work/x",
                  "message": {"content": "x"}} for d in (1, 2, 3, 4)]
        self._write(home, "C--work-x/d1.jsonl", lines)
        f = self._collect(home)
        self.assertEqual((f["active_days"], f["longest_streak_days"]), (4, 4))

    def test_subagent_transcripts_count_but_their_briefs_are_not_prompts(self):
        home = self.tmp / "subagents"
        base = {"sessionId": "m1", "cwd": "C:/work/x"}
        self._write(home, "C--work-x/m1.jsonl", [
            {**base, "type": "user", "timestamp": "2026-04-01T10:00:00Z", "message": {"content": "typed"}},
            {**base, "type": "user", "timestamp": "2026-04-01T10:00:01Z", "isMeta": True, "message": {"content": "m"}},
            {**base, "type": "user", "timestamp": "2026-04-01T10:00:02Z", "isCompactSummary": True,
             "message": {"content": "summary"}},
        ])
        self._write(home, "C--work-x/m1/subagents/agent-1.jsonl", [
            {**base, "type": "user", "isSidechain": True, "timestamp": "2026-04-01T10:01:00Z",
             "message": {"content": "brief"}},
            {**base, "type": "assistant", "isSidechain": True, "timestamp": "2026-04-01T10:02:00Z",
             "message": {"model": "claude-haiku-5-5", "id": "msg_sub", "usage": {"output_tokens": 700},
                         "content": [{"type": "tool_use", "id": "tu1", "name": "Grep", "input": {}}]}},
        ])
        f = self._collect(home)
        self.assertEqual(f["prompts"], 1)
        self.assertEqual(f["tokens"]["output_tokens"], 700)
        self.assertEqual(f["top_tools"], [{"tool": "Grep", "uses": 1, "mcp": False}])
        self.assertEqual(f["projects"], [{"project": "x", "sessions": 1}])
        dry = collect_claude.dry_run(self.cfg(), home)
        self.assertEqual(dry["transcript_files"], 2)

    def test_a_reply_keeps_its_largest_usage(self):
        home = self.tmp / "usage"
        line = lambda uuid, out: {"type": "assistant", "sessionId": "u1", "uuid": uuid, "cwd": "C:/work/x",  # noqa
                                  "timestamp": "2026-04-01T10:00:00Z", "requestId": "r1",
                                  "message": {"id": "msg_1", "model": "claude-opus-5-5",
                                              "usage": {"input_tokens": 10, "output_tokens": out},
                                              "content": [{"type": "text", "text": "x"}]}}
        self._write(home, "C--work-x/u1.jsonl", [line("a", 3), line("b", 900), line("c", 900)])
        f = self._collect(home)
        self.assertEqual((f["tokens"]["output_tokens"], f["tokens"]["input_tokens"], f["assistant_turns"]),
                         (900, 10, 1))

    def test_plugins_file_that_is_not_utf8(self):
        home = self.tmp / "bad-plugins"
        (home / "plugins").mkdir(parents=True)
        (home / "plugins" / "installed_plugins.json").write_bytes(b'{"plugins": {"\xff\xfe": 1}}')
        self.assertEqual(collect_claude.config_inventory(home)["plugins"], [])

    def test_tools_group_mcp_by_server(self):
        self.assertEqual([(t["tool"], t["uses"], t["mcp"]) for t in self.facts()["top_tools"]], [
            ("Bash", 6, False), ("Edit", 4, False), ("Read", 3, False), ("github (MCP)", 3, True),
            ("linear (MCP)", 1, True), ("Grep", 1, False)])
        aliased = json.dumps(self.facts(privacy={"repo_names": "alias"})["top_tools"])
        self.assertIn("MCP server 1", aliased)
        self.assertIn("MCP server 2", aliased)
        self.assertNotIn("github", aliased)
        self.assertNotIn("linear", aliased)

    def test_odd_mcp_names_are_grouped_not_fatal(self):
        import collections
        got = collect_claude.group_tools(collections.Counter(
            {"mcp__solo": 2, "mcp__a__b__c": 1, "mcp__a__d": 1, "mcp__": 1, "Bash": 1}), alias=False)
        self.assertEqual({t["tool"]: t["uses"] for t in got},
                         {"solo (MCP)": 2, "a (MCP)": 2, "unnamed (MCP)": 1, "Bash": 1})

    def test_longest_sitting_ignores_long_gaps(self):
        # s5 runs 14:00 to 16:20 with an 80 minute break: 40 + 20 active minutes
        self.assertEqual(self.facts()["longest_sitting"], {"active_minutes": 60, "gap_minutes": 30})

    def test_tokens_in_human_terms(self):
        self.assertEqual(self.facts()["tokens_human"], {
            "unit": "novels", "count": 2.1, "tokens_per_novel": 120_000, "tokens_per_page": 330})
        self.assertEqual(collect_claude.tokens_human(3300)["unit"], "pages")
        self.assertEqual(collect_claude.tokens_human(3300)["count"], 10)
        self.assertEqual(collect_claude.tokens_human(119_999)["unit"], "pages")
        self.assertIsNone(collect_claude.tokens_human(100))
        self.assertIsNone(collect_claude.tokens_human(0))

    def test_setup_counts(self):
        self.assertEqual(self.facts()["setup"], {"skills": 1, "agents": 2, "commands": 1, "plugins": 1, "hooks": 2})

    def test_formatters(self):
        from claims import FORMATTERS as F
        self.assertEqual(F["model"]("claude-haiku-5-5-20261001"), "haiku-5-5")
        self.assertEqual(F["model"]("claude-opus-5-5"), "opus-5-5")
        self.assertEqual(F["model"]("some-other-model"), "some-other-model")
        self.assertEqual([F["duration"](m) for m in (45, 60, 65, 1500)], ["45 min", "1 h", "1 h 5 min", "25 h"])
        self.assertEqual([F["decimal1"](v) for v in (2.1, 3.0, 12.25)], ["2.1", "3", "12.2"])
        # a little is never 0% and nearly all is never 100%
        self.assertEqual([F["pct"](v) for v in (0, 1 / 300, 0.005, 0.0051, 0.5, 0.994, 299 / 300, 1)],
                         ["0%", "under 1%", "under 1%", "1%", "50%", "99%", "over 99%", "100%"])

    def test_metadata_only_no_content_leaks(self):
        text = json.dumps(self.facts(privacy={"preset": "open"}))
        for s in make_fixtures.SECRETS:
            self.assertNotIn(s, text, f"{s} leaked into Claude facts")

    def test_config_inventory_has_names_not_values(self):
        inv = self.facts()["config"]
        self.assertEqual(inv["skills"], ["wrapped"])
        self.assertEqual(inv["plugins"], ["superpowers"])
        self.assertEqual(inv["hook_count"], 2)
        self.assertIn("env", inv["settings_keys"])
        self.assertTrue(inv["has_global_claude_md"])

    def test_settings_and_plugins_with_a_byte_order_mark(self):
        home = self.tmp / "bom-home"
        (home / "plugins").mkdir(parents=True)
        (home / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": []}]}}), encoding="utf-8-sig")
        (home / "plugins" / "installed_plugins.json").write_text(json.dumps({"plugins": {"p@m": [{}]}}),
                                                                 encoding="utf-8-sig")
        inv = collect_claude.config_inventory(home)
        self.assertEqual((inv["hook_count"], inv["plugins"]), (1, ["p"]))

    def test_alias_projects(self):
        f = self.facts(privacy={"repo_names": "alias"})
        self.assertEqual([p["project"] for p in f["projects"]], ["Claude project 1", "Claude project 2"])

    def test_strict_disables_claude(self):
        self.assertFalse(self.cfg(privacy={"preset": "strict"})["privacy"]["claude_usage"])


class TestConfig(unittest.TestCase):
    def test_hard_limits_cannot_be_overridden(self):
        with self.assertRaises(config.ConfigError):
            config.load(None, overrides={"hard_limits": {"claude_transcript_content": True}}, user_config=None)

    def test_audience_suggests_preset_and_overrides_win(self):
        c = config.load(None, overrides={"person": {"audience": "social"}}, user_config=None)
        self.assertEqual(c["privacy"]["preset"], "strict")
        c = config.load(None, overrides={"person": {"audience": "social"}, "privacy": {"teammates": "first"}},
                        user_config=None)
        self.assertEqual(c["privacy"]["teammates"], "first")
        self.assertEqual(c["privacy"]["repo_names"], "alias")

    def test_validation(self):
        for bad in ({"privacy": {"preset": "yolo"}}, {"brand": {"primary": "green"}},
                    {"outputs": {"cards": ["nope"]}}, {"privacy": {"redact_patterns": ["("]}}):
            with self.assertRaises(config.ConfigError):
                config.load(None, overrides=bad, user_config=None)

    def test_a_string_where_a_list_belongs_is_an_error_not_74_skips(self):
        for bad in ({"identity": {"emails": "me@example.com"}}, {"repos": {"include": "~/code/x"}},
                    {"repos": {"exclude": [3]}}, {"privacy": {"redact_patterns": "secret"}},
                    {"privacy": {"claude_projects": {"include": "*"}}}):
            with self.assertRaises(config.ConfigError) as cm:
                config.load(None, overrides=bad, user_config=None)
            self.assertIn("must be a list", str(cm.exception))
        with self.assertRaises(config.ConfigError) as cm:
            config.load(None, overrides={"identity": {"emails": "me@example.com"}}, user_config=None)
        self.assertIn('emails = ["me@example.com"]', str(cm.exception))

    def test_a_settings_file_with_a_byte_order_mark_loads(self):
        p = Path(tempfile.mkdtemp(prefix="wrapped-bom-")) / "wrapped.toml"
        self.addCleanup(shutil.rmtree, p.parent, True)
        p.write_text('[brand]\ntheme = "foil"\n', encoding="utf-8-sig")
        self.assertEqual(config.load(p, user_config=None)["brand"]["theme"], "foil")

    def test_example_config_is_valid(self):
        c = config.load(ROOT / "skills" / "wrapped" / "config.example.toml", user_config=None)
        self.assertEqual(c["privacy"]["preset"], "standard")

    def test_font_names_are_plain_text(self):
        for key in ("font", "display_font"):
            for bad in ("Inter; } body { color: red", "x</style>", "a\nb", "url(x)"):
                with self.subTest(key=key, bad=bad), self.assertRaises(config.ConfigError):
                    config.load(None, overrides={"brand": {key: bad}}, user_config=None)
            for good in ("", "Inter", "IBM Plex Sans, 'Segoe UI', \"Helvetica Neue\", sans-serif", "Font_2"):
                config.load(None, overrides={"brand": {key: good}}, user_config=None)

    def test_unused_teammates_names_is_not_offered(self):
        import tomllib
        example = tomllib.loads((ROOT / "skills" / "wrapped" / "config.example.toml").read_text(encoding="utf-8"))
        self.assertNotIn("names", example.get("teammates", {}))
        self.assertNotIn("names", config.DEFAULTS["teammates"])
        # an older settings file that still has it loads as before
        config.load(None, overrides={"teammates": {"names": ["Sam Okafor"]}}, user_config=None)

    def test_default_theme_is_editor(self):
        cfg = config.load(None, user_config=None)
        self.assertEqual(config.brand_roles(cfg)["panel"], "#111A33")

    def test_old_theme_names_load(self):
        for old, new in {"ember": "editor", "terminal": "editor", "neon": "editor", "forest": "graphite"}.items():
            cfg = config.load(None, overrides={"brand": {"theme": old}}, user_config=None)
            self.assertEqual(cfg["brand"]["theme"], new)
            self.assertEqual(config.brand_roles(cfg), config.PALETTES[new])

    def test_overrides_map_to_roles(self):
        cfg = config.load(None, overrides={"brand": {"theme": "ember", "primary": "#FF0000", "accent": "#00FF00",
                                                     "ink": "#000000", "paper": "#FFFFFF"}}, user_config=None)
        r = config.brand_roles(cfg)
        self.assertEqual((r["highlight"], r["tok"], r["edge"], r["panel"], r["text"]),
                         ("#FF0000", "#00FF00", "#00FF00", "#000000", "#FFFFFF"))

    def test_low_contrast_override_warns_and_is_kept(self):
        import build_wrapped
        pal = build_wrapped.palette({**config.PALETTES["editor"], "text": "#121B34"})
        self.assertEqual(pal["roles"]["text"], "#121B34")
        self.assertTrue(any("contrast" in w and "text" in w for w in pal["warnings"]))
        self.assertEqual(build_wrapped.palette(config.PALETTES["editor"])["warnings"], [])

    def test_every_palette_has_every_role(self):
        self.assertEqual(set(config.PALETTES), {"editor", "foil", "blueprint", "graphite"})
        for name, p in config.PALETTES.items():
            self.assertLessEqual({"edge", "panel", "text", "tok", "tok2", "highlight", "muted", "tag", "tagfg"}, set(p))

    def test_never_read(self):
        for name in (".env", ".env.local", "prod.env", "id_rsa", "aws_credentials", "server.key"):
            self.assertTrue(config.is_never_read(name), name)
        self.assertFalse(config.is_never_read("README.md"))


if __name__ == "__main__":
    unittest.main()


class TestAutoconfig(FixtureCase):
    def test_project_folder_round_trip(self):
        import autoconfig
        for repo in (self.fx["transit"], self.fx["dashboards"]):
            found = autoconfig.decode_project_folder(autoconfig.encode_project_folder(repo.resolve()))
            self.assertIsNotNone(found)
            self.assertTrue(found.samefile(repo))
        self.assertIsNone(autoconfig.decode_project_folder("C--no-such-folder-anywhere-zzz"))

    def test_detect_and_run_out_of_the_box(self):
        import autoconfig
        import datetime as dt
        import run
        home = self.tmp / "auto-home"
        for repo in (self.fx["transit"], self.fx["dashboards"]):
            (home / "projects" / autoconfig.encode_project_folder(repo.resolve())).mkdir(parents=True)
        (home / "projects" / "C--gone-away").mkdir()
        d = autoconfig.detect(home, today=dt.date(2026, 12, 4))
        self.assertEqual([Path(r).name for r in d["repos"]], ["dashboards", "transit-pipeline"])
        self.assertEqual((d["start"], d["end"]), ("2026-01-01", "2026-12-31"))
        self.assertEqual(autoconfig.default_window(dt.date(2027, 1, 15)), ("2026-01-01", "2026-12-31"))
        # the generated settings file loads, and the whole pipeline runs from it
        out = self.tmp / "auto-out"
        out.mkdir()
        d.update(names=["Alex Taylor", "ataylor"], emails=[], name="Alex Taylor")
        (out / "wrapped.toml").write_text(autoconfig.render_toml(d), encoding="utf-8")
        self.assertEqual(run.main(["--out-dir", str(out), "--claude-home", str(self.fx["claude_home"]),
                                   "--no-card-images", "--no-open"]), 0)
        facts = json.loads((out / "facts.json").read_text(encoding="utf-8"))
        self.assertEqual(facts["git"]["totals"]["commits"], 26)
        self.assertTrue((out / "wrapped.html").is_file())

    def test_a_worktree_is_the_same_repo(self):
        import autoconfig
        home = self.tmp / "worktree-home"
        for repo in (self.fx["transit"], self.fx["worktree"]):
            (home / "projects" / autoconfig.encode_project_folder(repo.resolve())).mkdir(parents=True)
        found = autoconfig.discover_repos(home)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].samefile(self.fx["transit"]))     # the main checkout, not the worktree

    def test_run_prints_a_link_and_opens_the_page_unless_told_not_to(self):
        import contextlib
        import io
        import autoconfig
        import run
        from unittest import mock
        out = self.tmp / "open out é"
        out.mkdir()
        d = autoconfig.detect(self.tmp / "no-home")
        d.update(names=["Alex Taylor", "ataylor"], emails=[], name="Alex Taylor",
                 repos=[str(self.fx["transit"])], start="2026-01-01", end="2026-12-31")
        (out / "wrapped.toml").write_text(autoconfig.render_toml(d), encoding="utf-8")
        link = (out / "wrapped.html").resolve().as_uri()
        base = ["--out-dir", str(out), "--no-claude", "--no-card-images"]
        for extra, opens in (([], True), (["--no-open"], False)):
            with self.subTest(extra=extra), mock.patch("webbrowser.open", return_value=True) as opened:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    self.assertEqual(run.main(base + extra), 0)
                self.assertIn(f"link:     {link}", buf.getvalue())
                if opens:
                    opened.assert_called_once_with(link)
                else:
                    opened.assert_not_called()
