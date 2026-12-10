"""Collect git facts for /wrapped. Read-only, stdlib only.

Usage:
  python collect_git.py --config wrapped.toml --out facts.git.json
  python collect_git.py --config wrapped.toml --dry-run
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import fnmatch
import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfgmod  # noqa: E402

RS, US, GS = "\x1e", "\x1f", "\x1d"
LOG_FORMAT = f"{RS}%H{US}%aN{US}%aE{US}%aI{US}%s{US}%b{GS}"
PR_RE = re.compile(r"(?:(?<=\s)|(?<=\()|^)#(\d{1,6})\b")
CLAUDE_TRAILER_RE = re.compile(r"co-authored-by:\s*claude\b|noreply@anthropic\.com", re.I)
CLAUDE_AUTHOR_RE = re.compile(r"noreply@anthropic\.com$", re.I)
COAUTHOR_RE = re.compile(r"^co-authored-by:\s*(.+?)\s*<([^>]*)>", re.I | re.M)

DOC_FILES = ["CHANGELOG.md", "CHANGELOG", "CHANGES.md", "README.md", "README", "CLAUDE.md"]
DOC_DIRS = ["docs/adr", "docs/decisions", "adr", "decisions"]

# Area ("genre") classification by path. First match wins.
AREA_RULES: list[tuple[str, list[str]]] = [
    ("Tests", ["test/*", "tests/*", "*/test/*", "*/tests/*", "test_*", "*_test.*", "*.test.*", "*.spec.*",
               "*/test_*"]),
    ("Docs", ["*.md", "*.rst", "*.txt", "docs/*", "*/docs/*"]),
    ("CI & Config", [".github/*", "*.yml", "*.yaml", "*.toml", "*.ini", "*.cfg", "*.json", "Dockerfile",
                     "*.lock", ".gitignore", "Makefile"]),
    ("SQL & Data", ["*.sql", "*.dbt", "*/models/*.sql"]),
    ("Notebooks", ["*.ipynb", "*.qmd", "*.Rmd"]),
    ("Python", ["*.py"]),
    ("R", ["*.R", "*.r"]),
    ("Web & UI", ["*.html", "*.css", "*.scss", "*.js", "*.jsx", "*.ts", "*.tsx", "*.vue", "*.svelte"]),
    ("Dashboards", ["*.pbix", "*.twb", "*.twbx", "*.lkml"]),
]


# The day in four parts for the "clock" card: key, label, first hour, hour it ends (not included).
DAY_PARTS = [("early", "Early bird", 5, 9), ("day", "Nine-to-five", 9, 17),
             ("evening", "Evening shift", 17, 21), ("night", "Night owl", 21, 5)]


def clock_facts(mine: list[dict]) -> dict | None:
    """When the person commits: share per day-part, the part they favour, weekend share, top weekday.

    The favoured part is the one with the most commits per hour of its length, so an eight-hour working day
    does not win just by being long.
    """
    if not mine:
        return None
    n = len(mine)
    by_hour = collections.Counter(m["t"].hour for m in mine)
    by_wd = collections.Counter(m["t"].strftime("%A") for m in mine)
    parts = []
    for key, label, start, end in DAY_PARTS:
        hours = [h % 24 for h in range(start, end if end > start else end + 24)]
        k = sum(by_hour[h] for h in hours)
        parts.append({"key": key, "label": label, "start": start, "end": end, "hours": len(hours),
                      "commits": k, "share": round(k / n, 4)})
    top = max(range(len(parts)), key=lambda i: (parts[i]["commits"] / parts[i]["hours"], parts[i]["commits"], -i))
    day, k = by_wd.most_common(1)[0]
    return {"parts": parts, "top": top,
            "weekend_share": round((by_wd["Saturday"] + by_wd["Sunday"]) / n, 4),
            "top_weekday": {"day": day, "commits": k}}


GIT_TIMEOUT = 600   # seconds for one git command; a repo that takes longer is skipped, not waited on forever


class GitError(RuntimeError):
    """git failed on one repo. The message is a short skip reason that never names the repo."""


class GitNotFound(cfgmod.ConfigError):
    """git itself is missing: nothing can be collected."""


def skip_reason(stderr: str) -> str:
    if "dubious ownership" in stderr:
        return "git refused it: owned by another user (see git safe.directory)"
    return "git could not read it"


def git(repo: Path, *args: str, check: bool = True) -> str:
    try:
        # core.quotePath=false: file names with non-ASCII letters come out as they are, not as "d\303\251/f.py"
        r = subprocess.run(["git", "-c", "core.quotePath=false", "-C", str(repo), *args], capture_output=True,
                           text=True,
                           encoding="utf-8", errors="replace", timeout=GIT_TIMEOUT)
    except FileNotFoundError:
        raise GitNotFound("git was not found. Install Git (https://git-scm.com) so that `git --version` works in "
                          "a terminal, then run /wrapped again") from None
    except subprocess.TimeoutExpired:
        raise GitError("git took too long") from None
    if check and r.returncode != 0:
        raise GitError(skip_reason(r.stderr))
    return r.stdout


def classify(path: str) -> str:
    p = path.replace("\\", "/")
    name = PurePosixPath(p).name
    for area, globs in AREA_RULES:
        if any(fnmatch.fnmatch(p, g) or fnmatch.fnmatch(name, g) for g in globs):
            return area
    return "Other"


def path_excluded(path: str, patterns: list[str]) -> bool:
    p = path.replace("\\", "/")
    return cfgmod.is_never_read(p) or any(fnmatch.fnmatch(p, g) for g in patterns)


class Identity:
    def __init__(self, names: list[str], emails: list[str]):
        self.names = {n.strip().lower() for n in names if n.strip()}
        self.emails = {e.strip().lower() for e in emails if e.strip()}
        if not self.names and not self.emails:
            raise cfgmod.ConfigError("identity.names or identity.emails must list at least one value: "
                                     "the names and emails you commit under")

    def matches(self, name: str, email: str) -> bool:
        return name.strip().lower() in self.names or email.strip().lower() in self.emails


def parse_window(cfg: dict):
    w = cfg["window"]
    if not w.get("start") or not w.get("end"):
        raise cfgmod.ConfigError("window.start and window.end are required (YYYY-MM-DD)")
    try:
        start, end = dt.date.fromisoformat(str(w["start"])), dt.date.fromisoformat(str(w["end"]))
    except ValueError:
        raise cfgmod.ConfigError(f"window.start and window.end must be dates like 2026-01-01, got "
                                 f"{str(w['start'])!r} and {str(w['end'])!r}") from None
    if end < start:
        raise cfgmod.ConfigError("window.end is before window.start")
    tzname = w.get("timezone", "commit")
    tz = None
    if str(tzname).upper() in UTC_NAMES:
        # built in, so it works without a zone database (Python from python.org on Windows has none of its own)
        tz = dt.timezone.utc
    elif tzname not in ("commit", "", None):
        import zoneinfo
        try:
            tz = zoneinfo.ZoneInfo(str(tzname))
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            # Python from python.org on Windows has no time zone database of its own
            raise cfgmod.ConfigError(f"window.timezone {str(tzname)!r} is not a time zone this Python knows. "
                                     f"Check the name (like \"America/Denver\"), run `pip install tzdata`, or "
                                     f"set timezone = \"commit\"") from None
    return start, end, tz


UTC_NAMES = {"UTC", "ETC/UTC", "GMT", "ETC/GMT", "Z", "ZULU", "UNIVERSAL", "ETC/UNIVERSAL"}


def local_time(iso: str, tz) -> dt.datetime:
    t = dt.datetime.fromisoformat(iso)
    return t.astimezone(tz) if tz else t  # "commit" = the author's own clock


def common_dir(repo: Path) -> str:
    """The repository's shared git folder: the same for a checkout and every linked worktree of it."""
    # no --path-format=absolute: git before 2.31 doesn't know it and prints it back instead of failing. The answer
    # may be relative to the repo ("." or ".git"), so it is resolved against it.
    out = git(repo, "rev-parse", "--git-common-dir").strip()
    return os.path.normcase(os.path.realpath(Path(repo) / out))


def _patch_ids(repo: Path, *args: str) -> set[str]:
    """`git patch-id --stable` of a diff or a log -p, as a set. Bytes in, bytes out: a diff need not be UTF-8."""
    base = ["git", "-c", "core.quotePath=false", "-C", str(repo)]
    try:
        diff = subprocess.run([*base, *args], capture_output=True, timeout=GIT_TIMEOUT)
        if diff.returncode != 0 or not diff.stdout.strip():
            return set()
        r = subprocess.run([*base, "patch-id", "--stable"], input=diff.stdout, capture_output=True,
                           timeout=GIT_TIMEOUT)
    except FileNotFoundError:
        raise GitNotFound("git was not found") from None
    except subprocess.TimeoutExpired:
        raise GitError("git took too long") from None
    return {ln.split()[0] for ln in r.stdout.decode("ascii", "replace").splitlines() if ln.split()}


def squash_merged(repo: Path, in_window=lambda iso: True) -> set[str]:
    """Commits that live only on a branch whose whole change is already on the main branch as one commit: a squash
    merge (or a rebase squashed into one) with the old branch, local or remote, still around. Those commits are
    the same work as the squash commit, so they are not counted again. Read-only: diff, log and patch-id.
    A branch with no commit in the window is not checked: it changes no count, and an old one would be slow."""
    main = main_branch(repo)
    refs = [r for r in git(repo, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes",
                           check=False).split() if r and not r.endswith("/HEAD")]
    on_main: dict[str, set[str]] = {}       # merge base -> patch ids of main's commits since it
    drop: set[str] = set()
    for ref in refs:
        rows = [ln.split() for ln in git(repo, "log", "--no-merges", "--format=%H %aI", f"{main}..{ref}",
                                         check=False).splitlines() if ln.strip()]
        only = [r[0] for r in rows if len(r) == 2]
        if not any(in_window(r[1]) for r in rows if len(r) == 2):
            continue                        # merged the ordinary way, main itself, or nothing in the window
        base = git(repo, "merge-base", main, ref, check=False).strip()
        if not base:
            continue
        if base not in on_main:
            on_main[base] = _patch_ids(repo, "log", "-p", "--no-merges", "--no-ext-diff", "--no-color",
                                       f"{base}..{main}")
        if on_main[base] and _patch_ids(repo, "diff", "--no-ext-diff", "--no-color", base, ref) & on_main[base]:
            drop.update(only)
    return drop


def history_refs(repo: Path) -> list[str]:
    """Branches, remote branches and tags, plus HEAD when it is valid (a detached checkout). Never refs/stash or
    refs/notes: those hold git's own bookkeeping commits, not work."""
    head = git(repo, "rev-parse", "--verify", "-q", "HEAD", check=False).strip()
    return ["--branches", "--remotes", "--tags", *(["HEAD"] if head else [])]


def read_log(repo: Path) -> list[dict]:
    """Commits on every branch, remote branch and tag, all of history; the window is checked per commit by the
    caller. No --since: git stops walking at the first commit older than it, so a commit behind an out-of-order
    one (a rebase, a cherry-pick, a clock that was wrong) would be dropped silently. A huge repo that takes too
    long is skipped with a reason by the git timeout instead."""
    out = git(repo, "log", *history_refs(repo), "--no-merges", "--use-mailmap", f"--format={LOG_FORMAT}",
              "--name-only")
    commits = []
    for rec in out.split(RS)[1:]:
        head, _, files = rec.partition(GS)
        h, an, ae, ad, subj, body = (head.split(US) + [""] * 6)[:6]
        commits.append({
            "hash": h, "name": an, "email": ae, "date": ad, "subject": subj, "body": body,
            "files": [f for f in files.strip().splitlines() if f.strip()],
        })
    return commits


def display_person(name: str, mode: str, index: dict) -> str:
    if mode == "full":
        return name
    if mode == "first":
        return name.split()[0] if name.split() else name
    if mode == "initials":
        return "".join(w[0].upper() + "." for w in name.split() if w) or "?"
    index.setdefault(name, f"Teammate {len(index) + 1}")
    return index[name]


def main_branch(repo: Path) -> str:
    """The repo's main branch, local copy first (work merged locally but not pushed is unpushed, not unmerged):
    the branch origin/HEAD names, else main or master, else whatever is checked out."""
    remote = git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", check=False).strip()
    names = [remote.split("/", 1)[-1]] if remote else []
    for name in [*names, "main", "master"]:
        if git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}", check=False).strip():
            return name
    if remote and git(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}", check=False).strip():
        return remote             # no local copy of the main branch: the remote's is the next best
    return git(repo, "symbolic-ref", "--quiet", "--short", "HEAD", check=False).strip() or "HEAD"


def loose_ends(repo: Path, exclude_paths: list[str]) -> dict:
    default = main_branch(repo)
    branches = [b for b in git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").split() if b]
    unmerged = [b for b in git(repo, "branch", "--no-merged", default, "--format=%(refname:short)",
                               check=False).split() if b != default]
    unpushed = 0
    for b in branches:
        up = git(repo, "rev-parse", "--abbrev-ref", f"{b}@{{upstream}}", check=False).strip()
        if up:
            unpushed += int(git(repo, "rev-list", "--count", f"{up}..{b}", check=False).strip() or 0)
    status = git(repo, "status", "--porcelain", "--untracked-files=normal", check=False).splitlines()
    dirty = [ln for ln in status if ln.strip() and not path_excluded(ln[3:].strip('"'), exclude_paths)]
    # counts only: branch names can name clients or projects, so they are never kept
    return {"unmerged_branches": len(unmerged), "unpushed_commits": unpushed, "uncommitted_files": len(dirty)}


def alias_label(n: int) -> str:
    """Project A ... Project Z, Project AA, Project AB, ... for the n-th repo (from 0)."""
    letters = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        letters = chr(65 + r) + letters
    return f"Project {letters}"


def doc_counts(docs: dict) -> dict:
    """Docs summaries without their text (which can name the project): how many lines or titles of each."""
    return {k: (len(v) if isinstance(v, list) else 1) for k, v in sorted(docs.items())}


def _plain_file_in(repo: Path, f: Path) -> bool:
    """A regular file inside the repo. A symlink is never followed: README.md -> ../.env would get past the
    name check, since only the link's own name is checked."""
    try:
        return f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(repo.resolve())
    except OSError:
        return False


def doc_summaries(repo: Path, exclude_paths: list[str], redact, max_lines: int = 12) -> dict:
    """First heading + first paragraph of standard docs; ADR titles. Never opens hard-limit files or symlinks."""
    out: dict = {}
    for name in DOC_FILES:
        f = repo / name
        if _plain_file_in(repo, f) and not path_excluded(name, exclude_paths):
            text = f.read_text(encoding="utf-8", errors="replace").splitlines()
            key = name.split(".")[0].lower()
            if key == "changelog":
                out[key] = [redact(ln.strip()) for ln in text if ln.startswith(("## ", "- ", "* "))][:40]
            else:
                para, started = [], False
                for ln in text:
                    if ln.strip():
                        para.append(ln.strip()); started = True
                    elif started and len(para) > 1:
                        break
                    if len(para) >= max_lines:
                        break
                out[key] = redact(" ".join(para))
    adrs = []
    for d in DOC_DIRS:
        dd = repo / d
        if dd.is_dir():
            for f in sorted(dd.glob("*.md")):
                rel = f.relative_to(repo).as_posix()
                if path_excluded(rel, exclude_paths) or not _plain_file_in(repo, f):
                    continue
                first = next((ln.lstrip("# ").strip() for ln in
                              f.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()), f.stem)
                adrs.append(redact(first))
    if adrs:
        out["decisions"] = adrs
    return out


def collect(cfg: dict) -> dict:
    ident = Identity(cfg["identity"]["names"], cfg["identity"]["emails"])
    start, end, tz = parse_window(cfg)
    priv = cfg["privacy"]
    alias = priv["repo_names"] != "real"   # no repo, branch or document text that could name a project
    redact = cfgmod.redactor(cfg)
    excl_repos = {cfgmod.path_key(p) for p in cfg["repos"]["exclude"]}
    excl_paths = cfg["repos"]["exclude_paths"]
    teammate_index: dict = {}
    spellings: dict[str, collections.Counter] = {}   # one person (by email) may commit under several names

    def person_key(name: str, email: str) -> str:
        key = email.strip().lower() or name.strip().lower()
        spellings.setdefault(key, collections.Counter())[name.strip()] += 1
        return key

    aliases = {k.strip().lower(): v for k, v in cfg.get("teammates", {}).get("aliases", {}).items()}

    def shown(key: str) -> str:
        name = spellings[key].most_common(1)[0][0]
        for candidate in (key, *spellings[key]):       # the person's email, then every name they commit under
            if candidate.strip().lower() in aliases:
                name = aliases[candidate.strip().lower()]
                break
        return display_person(name, priv["teammates"], teammate_index)

    seen: set[str] = set()          # across the whole run: a commit counts under the first repo listed that has it
    seen_work: set[tuple] = set()   # (author email, author date, subject): copies of one commit with new hashes

    def read_repo(path: Path, index: int) -> tuple[dict, list[dict], set[str], set[tuple]]:
        """One repo's facts, its commits by the person, the hashes it read and the (email, date, subject) keys it
        counted. Changes nothing outside.

        Each of the person's commits keeps its hash and the repo's index in memory, for moments() only; neither
        is written to the facts."""
        mine, others = [], collections.Counter()
        coauthors = collections.Counter()
        claude_authored = 0
        hashes: set[str] = set()
        work: set[tuple] = set()
        try:
            squashed = squash_merged(path, lambda iso: start <= local_time(iso, tz).date() <= end)
        except GitError:               # too slow or unreadable: count every commit rather than skip the repo
            squashed = set()
        for c in read_log(path):
            if c["hash"] in seen or c["hash"] in hashes:
                continue
            hashes.add(c["hash"])
            # a rebase-merged or cherry-picked copy keeps its author, time and subject: the same work once
            key = (c["email"].strip().lower(), c["date"], c["subject"])
            if c["hash"] in squashed or key in seen_work or key in work:
                continue
            work.add(key)
            t = local_time(c["date"], tz)
            if not (start <= t.date() <= end):
                continue
            if ident.matches(c["name"], c["email"]):
                files = [f for f in c["files"] if not path_excluded(f, excl_paths)]
                areas = collections.Counter(classify(f) for f in files)
                text = c["subject"] + "\n" + c["body"]
                for n, e in COAUTHOR_RE.findall(c["body"]):
                    if not CLAUDE_TRAILER_RE.search(f"co-authored-by: {n} <{e}>") and not ident.matches(n, e):
                        coauthors[person_key(n, e)] += 1
                mine.append({
                    "t": t, "subject": c["subject"], "hash": c["hash"], "repo": index,
                    "area": areas.most_common(1)[0][0] if areas else "Other",
                    "touches_tests": areas.get("Tests", 0) > 0,
                    "touches_docs": areas.get("Docs", 0) > 0,
                    "n_files": len(files),
                    "claude": bool(CLAUDE_TRAILER_RE.search(c["body"])),
                    "refs": sorted({int(n) for n in PR_RE.findall(text)}),
                })
            elif CLAUDE_AUTHOR_RE.search(c["email"]) or c["name"].strip().lower() == "claude":
                claude_authored += 1   # committed under Claude's own name: nobody's personal total
            else:
                others[person_key(c["name"], c["email"])] += 1

        repo_fact = {
            "mine": summarize(mine),
            "_others": others, "_coauthors": coauthors,
            "claude_authored_commits": claude_authored,
        }
        if priv["commit_subjects"] == "redacted":
            repo_fact["subjects"] = [{"date": m["t"].date().isoformat(), "subject": redact(m["subject"])}
                                     for m in sorted(mine, key=lambda m: m["t"])]
        if priv["docs_summaries"]:
            docs = doc_summaries(path, excl_paths, redact)
            repo_fact["docs"] = doc_counts(docs) if alias else docs
        if priv["loose_ends"]:
            repo_fact["loose_ends"] = loose_ends(path, excl_paths)
        return repo_fact, mine, hashes, work

    repos_out, skipped = [], []
    all_mine: list[dict] = []
    seen_dirs: set[str] = set()     # a worktree or a second listing of one repository is read once
    def skip(path: Path, reason: str) -> None:
        skipped.append({"reason": reason} if alias else {"repo": path.name, "reason": reason})

    for raw in cfg["repos"]["include"]:
        path = Path(cfgmod.expand(raw))
        if cfgmod.path_key(path) in excl_repos:
            skip(path, "excluded"); continue
        if not (path / ".git").exists():
            skip(path, "not a git repo"); continue
        try:
            shared = common_dir(path)
            if shared in seen_dirs:
                skip(path, "same repository as one listed earlier"); continue
            repo_fact, mine, hashes, work = read_repo(path, len(repos_out))
        except GitError as exc:        # one unreadable repo is noted and left out; the rest still count
            skip(path, str(exc)); continue
        except OSError:
            skip(path, "could not read it"); continue
        seen_dirs.add(shared)
        seen |= hashes
        seen_work |= work
        label = alias_label(len(repos_out)) if alias else path.name
        repos_out.append({"label": label, **repo_fact})
        all_mine.extend(mine)

    for r in repos_out:   # names are resolved last, once every spelling of each person has been seen
        for field in ("others", "coauthors"):
            merged = collections.Counter()
            for key, k in r.pop("_" + field).items():
                merged[shown(key)] += k
            r[field] = [{"name": n, "commits": k} for n, k in merged.most_common()]

    # people across repos: top collaborator = most commits by others in repos where I also committed
    collab = collections.Counter()
    for r in repos_out:
        if r["mine"]["commits"]:
            for o in r["others"]:
                collab[o["name"]] += o["commits"]
            for o in r["coauthors"]:
                collab[o["name"]] += o["commits"]
    if priv["teammates"] == "hidden":
        collab = collections.Counter()

    totals = summarize(all_mine, (start, end))
    clock = clock_facts(all_mine)
    if clock:
        totals["clock"] = clock
    if all_mine:
        totals["moments"] = moments(all_mine, start, end)
    ends = [r["loose_ends"] for r in repos_out if "loose_ends" in r]
    return {
        "window": {"start": start.isoformat(), "end": end.isoformat(),
                   "timezone": cfg["window"].get("timezone", "commit")},
        "totals": totals,
        **({"loose_ends": {"repos": len(ends), **{k: sum(e[k] for e in ends) for k in
                                                    ("unmerged_branches", "unpushed_commits", "uncommitted_files")}}}
           if priv["loose_ends"] else {}),
        "repos": sorted(repos_out, key=lambda r: -r["mine"]["commits"]),
        "repo_count": sum(1 for r in repos_out if r["mine"]["commits"]),
        "skipped_repos": skipped,
        "top_collaborators": [{"name": n, "commits": k} for n, k in collab.most_common(5)],
        "claude_authored_commits": sum(r["claude_authored_commits"] for r in repos_out),
        "redactions": redact.count["n"],
    }


def week_counts(mine: list[dict], start: dt.date, end: dt.date) -> dict[str, int]:
    """Commits per ISO week, keyed by the week's Monday, every week of the window present (0 when empty)."""
    def monday(d: dt.date) -> dt.date:
        return d - dt.timedelta(days=d.weekday())
    weeks: dict[str, int] = {}
    w = monday(start)
    while w <= end:
        weeks[w.isoformat()] = 0
        w += dt.timedelta(days=7)
    for m in mine:
        d = m["t"].date()
        if start <= d <= end:
            weeks[monday(d).isoformat()] += 1
    return weeks


# Words a commit hash can start with, for the hex-word fact. moments() tries the longest first, then list order.
HEX_WORDS = ["c0ffee", "decade", "facade", "decaf", "c0de", "f00d", "beef", "dead", "cafe", "bad", "ace", "fab"]
LEET_TIMES = ["13:37", "12:34", "11:11"]
SPECIAL_DAYS = {"new_year": (1, 1), "christmas": (12, 25), "new_years_eve": (12, 31), "pi_day": (3, 14),
                "may_4th": (5, 4), "halloween": (10, 31)}


def moments(mine: list[dict], start: dt.date, end: dt.date) -> dict:
    """Small facts about when and how the person commits, already reduced to counts, times and flags.

    Times are each commit's own clock (as in `t`). Keys are present only when they can be computed. No hash and
    no full timestamp is returned: hex_word keeps only the matched word.
    """
    if not mine:
        return {}
    mine = sorted(mine, key=lambda m: m["t"])
    n = len(mine)
    hhmm = lambda t: t.strftime("%H:%M")  # noqa: E731
    out: dict = {
        "friday_after_4": sum(m["t"].weekday() == 4 and m["t"].hour >= 16 for m in mine),
        "lunch": sum(m["t"].hour == 12 for m in mine),
    }
    night = [m["t"] for m in mine if m["t"].hour < 5]
    if night:
        latest = max(night, key=lambda t: (t.time(), t))
        out["latest_night"] = {"time": hhmm(latest), "date": latest.date().isoformat()}
    midnight = [m["t"] for m in mine if m["t"].hour == 0 and m["t"].minute <= 4]
    if midnight:
        out["after_midnight"] = hhmm(min(midnight, key=lambda t: (t.time(), t)))
    clock = {hhmm(m["t"]) for m in mine}
    leet = next((x for x in LEET_TIMES if x in clock), None)
    if leet:
        out["leet"] = leet
    minutes = collections.Counter(m["t"].minute for m in mine)
    minute, k = max(minutes.items(), key=lambda kv: (kv[1], -kv[0]))
    out["minute_mode"] = {"minute": minute, "commits": k, "share": round(k / n, 4)}
    out["hours_used"] = len({m["t"].hour for m in mine})
    out["weekdays_used"] = len({m["t"].weekday() for m in mine})
    out["months_used"] = len({(m["t"].year, m["t"].month) for m in mine})
    # a 0-second gap is a copy, not a fast pair (a cherry-pick or a pre-rebase copy keeps the author date)
    gaps = [int((b["t"] - a["t"]).total_seconds()) for a, b in zip(mine, mine[1:])]
    if any(g >= 1 for g in gaps):
        out["fastest_pair_seconds"] = min(g for g in gaps if g >= 1)
    by_day = collections.Counter(m["t"].date() for m in mine)
    days = sorted(by_day)
    if len(days) > 1:
        # the days with no commit between two active days; the first such break wins a tie
        gap, back = max((((b - a).days - 1, b) for a, b in zip(days, days[1:])),
                        key=lambda g: (g[0], -g[1].toordinal()))
        out["longest_break"] = {"days": gap, "back_on": back.isoformat()}
    out["busiest_day_ratio"] = round(max(by_day.values()) / (n / len(days)), 1)
    repos_by_day: dict = collections.defaultdict(set)
    for m in mine:
        repos_by_day[m["t"].date()].add(m["repo"])
    out["max_repos_one_day"] = max(len(r) for r in repos_by_day.values())
    out["max_files_one_commit"] = max(m["n_files"] for m in mine)
    out["single_file_share"] = round(sum(m["n_files"] == 1 for m in mine) / n, 4)
    special: dict[str, str] = {}
    for d in days:                                   # in date order, so each key keeps its first date
        keys = [k for k, md in SPECIAL_DAYS.items() if (d.month, d.day) == md]
        if d.timetuple().tm_yday == 256:
            keys.append("programmers_day")
        if d.day == 13 and d.weekday() == 4:
            keys.append("friday_13th")
        for key in keys:
            special.setdefault(key, d.isoformat())
    if special:
        out["special_days"] = special
    if any((m["t"].month, m["t"].day, m["t"].hour, m["t"].minute) == (3, 14, 13, 59) for m in mine):
        out["pi_time"] = True
    last = mine[-1]["t"]
    if (last.month, last.day) == (12, 31) and last.hour >= 23:
        out["last_of_year"] = {"time": hhmm(last), "date": last.date().isoformat()}
    word = next((w for w in sorted(HEX_WORDS, key=len, reverse=True)
                 if any(m["hash"].lower().startswith(w) for m in mine)), None)
    if word:
        out["hex_word"] = word
    return out


def summarize(mine: list[dict], window: tuple[dt.date, dt.date] | None = None) -> dict:
    """Counts for a list of the person's commits; with a window (start, end), commits per week as well."""
    if not mine:
        return {"commits": 0}
    by_month = collections.Counter(m["t"].strftime("%Y-%m") for m in mine)
    by_day = collections.Counter(m["t"].date().isoformat() for m in mine)
    by_wd = collections.Counter(m["t"].strftime("%A") for m in mine)
    by_hour = collections.Counter(m["t"].hour for m in mine)
    areas = collections.Counter(m["area"] for m in mine)
    n = len(mine)
    days = sorted(dt.date.fromisoformat(d) for d in by_day)
    streak = best = 1
    best_end = days[0]
    for a, b in zip(days, days[1:]):
        streak = streak + 1 if (b - a).days == 1 else 1
        if streak > best:
            best, best_end = streak, b
    first, last = min(m["t"] for m in mine), max(m["t"] for m in mine)
    bm, bd = by_month.most_common(1)[0], by_day.most_common(1)[0]
    return {
        "commits": n,
        "first_commit": first.date().isoformat(),
        "last_commit": last.date().isoformat(),
        "active_days": len(by_day),
        "longest_streak_days": best,
        "longest_streak": {"days": best, "start": (best_end - dt.timedelta(days=best - 1)).isoformat(),
                           "end": best_end.isoformat()},
        "busiest_month": {"month": bm[0], "commits": bm[1]},
        "busiest_day": {"date": bd[0], "commits": bd[1]},
        "by_month": dict(sorted(by_month.items())),
        "by_day": dict(sorted(by_day.items())),
        "by_weekday": dict(by_wd.most_common()),
        "by_hour": {str(h): by_hour[h] for h in sorted(by_hour)},
        "peak_hour": by_hour.most_common(1)[0][0],
        "areas": [{"area": a, "commits": k, "share": round(k / n, 4)} for a, k in areas.most_common()],
        "commits_touching_tests": sum(m["touches_tests"] for m in mine),
        "test_commit_share": round(sum(m["touches_tests"] for m in mine) / n, 4),
        "commits_touching_docs": sum(m["touches_docs"] for m in mine),
        "docs_commit_share": round(sum(m["touches_docs"] for m in mine) / n, 4),
        "median_files_per_commit": round(float(statistics.median(m["n_files"] for m in mine)), 1),
        "claude_assisted_commits": sum(m["claude"] for m in mine),
        "refs": sorted({r for m in mine for r in m["refs"]}),
        **({"by_week": week_counts(mine, *window)} if window else {}),
    }


def dry_run(cfg: dict) -> dict:
    plan = {"repos": [], "fields_read": ["hash (to count each commit once and for the hex-word fact; never kept)",
                                          "author name/email (for matching only)", "author date",
                                          "subject", "body (for #refs and Co-authored-by only)",
                                          "changed file paths (for areas only)"],
            "never_read": cfgmod.HARD_LIMITS["never_read"]}
    excl = {cfgmod.path_key(p) for p in cfg["repos"]["exclude"]}
    alias = cfg["privacy"]["repo_names"] != "real"
    for n, raw in enumerate(cfg["repos"]["include"]):
        p = Path(cfgmod.expand(raw))
        entry = {"repo": f"Repo {n + 1}" if alias else p.name, "git": (p / ".git").exists(),
                 "excluded": cfgmod.path_key(p) in excl}
        if cfg["privacy"]["docs_summaries"] and entry["git"]:
            entry["doc_files"] = [n for n in DOC_FILES if (p / n).is_file()
                                  and not path_excluded(n, cfg["repos"]["exclude_paths"])]
        plan["repos"].append(entry)
    return plan


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="wrapped.toml")
    ap.add_argument("--out", default="facts.git.json")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    cfg = cfgmod.load(a.config)
    if a.dry_run:
        print(json.dumps(dry_run(cfg), indent=2))
        return 0
    facts = collect(cfg)
    Path(a.out).write_text(json.dumps(facts, indent=2), encoding="utf-8")
    print(f"wrote {a.out}: {facts['totals']['commits']} of your commits across {len(facts['repos'])} repos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
