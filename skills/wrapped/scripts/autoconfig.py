"""Work out sensible /wrapped settings with no questions asked, and write <out>/wrapped.toml.

Detected, all without opening any transcript or data file:
  - name and emails: `git config` (global, plus each repo's local identity)
  - repos: folders you've used Claude Code in, decoded from the folder NAMES under ~/.claude/projects
  - window: the current calendar year (the previous one during January and February)

Usage:
  python autoconfig.py [--out-dir ~/wrapped/2026] [--claude-home ~/.claude] [--force]
Prints a JSON summary of what it chose. An existing wrapped.toml is kept unless --force is given.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfgmod  # noqa: E402


def _norm(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", name)


def encode_project_folder(path: str | Path) -> str:
    """How Claude Code names a project folder for a working directory."""
    return _norm(str(path))


def decode_project_folder(folder: str) -> Path | None:
    """Find the real directory behind a ~/.claude/projects folder name by matching directory names on disk."""
    m = re.match(r"^([A-Za-z])--(.*)$", folder)
    if m and os.name == "nt":
        root, rest = Path(m.group(1).upper() + ":/"), m.group(2)
    elif folder.startswith("-"):
        root, rest = Path("/"), folder[1:]
    else:
        return None
    tokens = rest.split("-") if rest else []
    fold = (lambda s: s.lower()) if os.name == "nt" else (lambda s: s)

    def walk(base: Path, left: list[str]) -> Path | None:
        if not left:
            return base
        try:
            entries = [e.name for e in os.scandir(base) if e.is_dir()]
        except OSError:
            return None
        by_norm: dict[str, list[str]] = {}
        for name in entries:
            by_norm.setdefault(fold(_norm(name)), []).append(name)
        for n in range(1, len(left) + 1):
            for name in by_norm.get(fold("-".join(left[:n])), []):
                found = walk(base / name, left[n:])
                if found:
                    return found
        return None

    return walk(root, tokens) if root.exists() else None


def _git(args: list[str], cwd: Path | None = None) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
    except OSError:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def discover_repos(claude_home: Path) -> list[Path]:
    """Git repos behind the folders the person has used Claude Code in."""
    proj = claude_home / "projects"
    found: dict[str, Path] = {}
    if not proj.is_dir():
        return []
    for d in sorted(proj.iterdir()):
        if not d.is_dir():
            continue
        real = decode_project_folder(d.name)
        if not real:
            continue
        top = _git(["rev-parse", "--show-toplevel"], cwd=real)
        if top:
            p = Path(top)
            # a linked worktree shares its main checkout's git folder: list the repository once, as the main checkout
            # no --path-format=absolute (git 2.31+ only; older git echoes it back): resolve against the folder
            shared = _git(["rev-parse", "--git-common-dir"], cwd=real)
            shared = os.path.realpath(Path(real) / shared) if shared else None
            key = os.path.normcase(os.path.realpath(shared or str(p)))
            main = Path(shared).parent if shared and Path(shared).name == ".git" else None
            if main is not None and main.is_dir():
                p = main
            found.setdefault(key, p)
    return sorted(found.values(), key=lambda p: p.name.lower())


def discover_identity(repos: list[Path]) -> tuple[list[str], list[str]]:
    names, emails = [], []
    for cwd in [None, *repos]:
        n, e = _git(["config", "user.name"], cwd), _git(["config", "user.email"], cwd)
        if n and n not in names:
            names.append(n)
        if e and e.lower() not in [x.lower() for x in emails]:
            emails.append(e)
    return names, emails


def authors_seen(repos: list[Path], limit: int = 12) -> list[dict]:
    """Authors across the repos with commit counts, and whether each looks like this computer's user."""
    import collections
    import getpass
    counts: collections.Counter = collections.Counter()
    for repo in repos:
        for line in _git(["log", "--branches", "--remotes", "--tags", "--no-merges", "--use-mailmap", "--format=%aN%x1f%aE"], repo).splitlines():
            name, _, email = line.partition("\x1f")
            counts[(name.strip(), email.strip().lower())] += 1
    try:
        user = re.sub(r"[^a-z0-9]", "", getpass.getuser().lower())
    except Exception:
        user = ""
    out = []
    for (name, email), n in counts.most_common(limit):
        flat = re.sub(r"[^a-z0-9]", "", name.lower())
        local = re.sub(r"[^a-z0-9]", "", email.split("@")[0])
        likely = bool(user) and len(user) >= 3 and any(
            user in x or (len(x) >= 3 and x in user) for x in (flat, local) if x)
        out.append({"name": name, "email": email, "commits": n, "looks_like_you": likely})
    return out


def default_window(today: dt.date | None = None) -> tuple[str, str]:
    today = today or dt.date.today()
    year = today.year - 1 if today.month <= 2 else today.year
    return f"{year}-01-01", f"{year}-12-31"


def detect(claude_home: Path, today: dt.date | None = None) -> dict:
    repos = discover_repos(claude_home)
    names, emails = discover_identity(repos)
    start, end = default_window(today)
    return {"name": names[0] if names else "", "names": names, "emails": emails,
            "repos": [p.as_posix() for p in repos], "start": start, "end": end}


def render_toml(d: dict) -> str:
    q = json.dumps
    return f'''# Written by /wrapped autoconfig. Edit anything and rerun. Every option:
# skills/wrapped/config.example.toml in the plugin folder.

[person]
name = {q(d["name"])}
role = ""
team = ""
audience = "team"            # manager | committee | team | social

[window]
start = {q(d["start"])}
end = {q(d["end"])}
timezone = "commit"

[identity]                   # every name/email you commit under
names = {q(d["names"])}
emails = {q(d["emails"])}

[repos]                      # found from the folders you've used Claude Code in; delete any that shouldn't count
include = [
{"".join(f"  {q(r)},{chr(10)}" for r in d["repos"])}]
exclude = []
exclude_paths = []

[privacy]                    # with no preset, audience picks it: social -> strict, anything else -> standard
# preset = "standard"        # strict | standard; uncomment (or /wrapped configure strict) to choose it yourself

[brand]
theme = "editor"   # editor | foil | blueprint | graphite
'''


def default_out_dir() -> Path:
    """~/wrapped/<year of the default window>, where every script looks when no --out-dir is given."""
    return Path(cfgmod.expand(f"~/wrapped/{default_window()[0][:4]}"))


def ensure_settings(out: Path, claude_home: Path) -> tuple[Path, bool]:
    """<out>/wrapped.toml, written with detected defaults if it isn't there. Returns (path, whether it was written)."""
    target = out / "wrapped.toml"
    if target.exists():
        return target, False
    out.mkdir(parents=True, exist_ok=True)
    target.write_text(render_toml(detect(claude_home)), encoding="utf-8")
    return target, True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--claude-home", default=str(Path.home() / ".claude"))
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    d = detect(Path(cfgmod.expand(a.claude_home)))
    out = Path(cfgmod.expand(a.out_dir or f"~/wrapped/{d['start'][:4]}"))
    target = out / "wrapped.toml"
    wrote = False
    if a.force or not target.exists():
        out.mkdir(parents=True, exist_ok=True)
        target.write_text(render_toml(d), encoding="utf-8")
        wrote = True
    cfg = cfgmod.load(target)   # what will really be used, including a kept file and ~/.claude/wrapped/config.toml
    problems = []
    seen = None
    if not cfg["identity"]["names"] and not cfg["identity"]["emails"]:
        seen = authors_seen([Path(cfgmod.expand(r)) for r in cfg["repos"]["include"]])
        problems.append("No git identity is configured. Ask which of authors_seen are the person (those marked "
                        "looks_like_you are a guess from the computer's username), then set identity.names / "
                        "identity.emails in wrapped.toml.")
    if not cfg["repos"]["include"]:
        problems.append("No repos found. List folders under repos.include in wrapped.toml.")
    print(json.dumps({
        "config": target.as_posix(), "written": wrote,
        "name": cfg["person"]["name"], "identity": cfg["identity"],
        "window": {k: str(cfg["window"][k]) for k in ("start", "end")},
        "repos": [Path(r).name for r in cfg["repos"]["include"]],
        "privacy_preset": cfg["privacy"]["preset"], "claude_usage": cfg["privacy"]["claude_usage"],
        "theme": cfg["brand"]["theme"], "problems": problems,
        **({"authors_seen": seen} if seen is not None else {}),
    }, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
