"""Build a fully fictional person, git repos and ~/.claude folder for tests and demos.

Everyone and everything here is invented. Run:
  python examples/make_fixtures.py <empty-dir>
then try:
  python skills/wrapped/scripts/collect_git.py --config <dir>/wrapped.toml --dry-run
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PERSON = {"name": "Jordan Lee", "emails": ["jordan@example.com", "jlee@users.noreply.example.com"],
          "names": ["Jordan Lee", "jlee"]}
TEAMMATE = ("Sam Okafor", "sam@example.com")
OUTSIDER = ("Riley Park", "riley@example.com")

# Strings that must never appear in any facts file. Tests grep for them.
SECRETS = ["SECRET_PROMPT_TEXT", "SECRET_TOOL_INPUT", "SECRET_TOOL_RESULT", "SECRET_HISTORY",
           "SECRET_SETTING_VALUE", "SECRET_DOTENV", "SECRET_ASSISTANT_TEXT"]


def _git(repo: Path, *args, env=None):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def _commit(repo: Path, author: tuple[str, str], date: str, msg: str, files: dict[str, str]):
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        _git(repo, "add", "--", rel)
    env = {**os.environ, "GIT_AUTHOR_NAME": author[0], "GIT_AUTHOR_EMAIL": author[1], "GIT_AUTHOR_DATE": date,
           "GIT_COMMITTER_NAME": author[0], "GIT_COMMITTER_EMAIL": author[1], "GIT_COMMITTER_DATE": date}
    _git(repo, "commit", "-q", "-m", msg, env=env)


def _init(repo: Path):
    repo.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "commit.gpgsign", "false")


def _as(author: tuple[str, str], date: str) -> dict:
    return {**os.environ, "GIT_AUTHOR_NAME": author[0], "GIT_AUTHOR_EMAIL": author[1], "GIT_AUTHOR_DATE": date,
            "GIT_COMMITTER_NAME": author[0], "GIT_COMMITTER_EMAIL": author[1], "GIT_COMMITTER_DATE": date}


def build_extras(root: Path, tp: Path, db: Path, J1: tuple[str, str]) -> dict:
    """Repos that are not in the fixture's wrapped.toml; tests list them through overrides."""
    extra = root / "repos-extra"
    # a linked worktree of transit-pipeline and a second clone of dashboards: same commits, must count once
    wt = extra / "transit-worktree"
    _git(tp, "worktree", "add", "-q", "--detach", str(wt))
    clone = extra / "dashboards-copy"
    subprocess.run(["git", "clone", "-q", str(db), str(clone)], check=True, capture_output=True)
    # a file under a non-ASCII folder name, which git quotes ("d\303\251/f.py") unless core.quotePath is off
    uni = extra / "unicode-names"
    _init(uni)
    _commit(uni, J1, "2026-02-02T10:00:00-07:00", "Add module", {"dé/f.py": "x=1\n"})
    # a folder whose .git points nowhere: git fails on it, and the run must carry on without it
    broken = extra / "broken"
    broken.mkdir(parents=True)
    (broken / ".git").write_text(f"gitdir: {(extra / 'nowhere').as_posix()}\n", encoding="utf-8")
    # a repo with no commits yet
    empty = extra / "empty"
    _init(empty)
    return {"worktree": wt, "clone": clone, "unicode": uni, "broken": broken, "empty": empty}


def build(root: Path) -> dict:
    root = Path(root)
    J1 = (PERSON["names"][0], PERSON["emails"][0])   # identity 1
    J2 = (PERSON["names"][1], PERSON["emails"][1])   # identity 2

    # --- transit-pipeline: Jordan + teammate, the attribution trap ---
    tp = root / "repos" / "transit-pipeline"
    _init(tp)
    _commit(tp, J1, "2025-12-20T10:00:00-07:00", "Prototype loader (before window)", {"src/load.py": "x=1\n"})
    _commit(tp, J1, "2025-12-31T20:00:00-07:00", "New year's eve tweak", {"src/load.py": "x=2\n"})
    _commit(tp, J1, "2026-01-10T09:00:00-07:00", "Add ridership loader", {"src/load.py": "x=3\n"})
    _commit(tp, TEAMMATE, "2026-02-02T11:00:00-07:00", "Build fixed-report engine",
            {"src/report_engine.py": "r=1\n"})
    _commit(tp, TEAMMATE, "2026-02-03T11:00:00-07:00", "Fixed-report engine: PDF export (#7)",
            {"src/report_engine.py": "r=2\n"})
    for i, (f, body) in enumerate([("sql/stops.sql", "select 1;\n"), ("tests/test_load.py", "def test(): pass\n"),
                                    ("sql/routes.sql", "select 2;\n")]):
        _commit(tp, J2, f"2026-03-03T1{i}:00:00-07:00", f"Model step {i} (#{20 + i})", {f: body})
    _commit(tp, J1, "2026-03-04T09:00:00-07:00", "Document loader; contact jordan@example.com",
            {"docs/loader.md": "# Loader\n"})
    _commit(tp, J1, "2026-06-01T14:00:00-07:00",
            "Add retry logic (#42)\n\nFixes #41\n\nCo-Authored-By: Claude <noreply@anthropic.com>",
            {"src/retry.py": "r=1\n", "tests/test_retry.py": "def test(): pass\n"})
    _commit(tp, J1, "2026-06-02T14:00:00-07:00",
            "Pair on schema\n\nCo-authored-by: Sam Okafor <sam@example.com>", {"sql/schema.sql": "s;\n"})
    (tp / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0\n- Ridership loader\n- Retry logic\n", encoding="utf-8")
    (tp / "README.md").write_text("# Transit Pipeline\n\nLoads ridership data nightly.\nOwned by the analytics team.\n",
                                  encoding="utf-8")
    (tp / "docs" / "adr").mkdir(parents=True)
    (tp / "docs" / "adr" / "0001-use-sql-models.md").write_text("# Use SQL models over notebooks\n\nBecause.\n",
                                                                 encoding="utf-8")
    _commit(tp, J1, "2026-06-10T09:00:00-07:00", "Add changelog, readme, ADR",
            {"CHANGELOG.md": (tp / "CHANGELOG.md").read_text(), "README.md": (tp / "README.md").read_text(),
             "docs/adr/0001-use-sql-models.md": (tp / "docs/adr/0001-use-sql-models.md").read_text()})
    # unmerged branch with one of Jordan's commits
    _git(tp, "checkout", "-q", "-b", "feature/unfinished")
    _commit(tp, J1, "2026-07-01T09:00:00-07:00", "WIP: incremental loads", {"src/incremental.py": "i=1\n"})
    _git(tp, "checkout", "-q", "main")
    # a git note and a stash entry, both written as Jordan inside the window: neither is a commit of the work
    when = "2026-08-01T09:00:00-07:00"
    _git(tp, "notes", "add", "-m", "reviewed", "HEAD", env=_as(J1, when))
    stash = subprocess.run(["git", "-C", str(tp), "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m",
                            "WIP on main: stash"], check=True, capture_output=True, text=True,
                           env=_as(J1, when)).stdout.strip()
    _git(tp, "update-ref", "refs/stash", stash)
    # loose ends in the working tree; the data/ file and .env must not be counted or read
    (tp / "notes.txt").write_text("todo\n", encoding="utf-8")
    (tp / ".env").write_text("API_KEY=SECRET_DOTENV\n", encoding="utf-8")
    (tp / "data").mkdir()
    (tp / "data" / "placeholder.txt").write_text("folder the person excluded\n", encoding="utf-8")

    # --- dashboards: mostly Jordan ---
    db = root / "repos" / "dashboards"
    _init(db)
    _commit(db, J1, "2026-03-15T10:00:00-06:00", "Ridership dashboard", {"web/index.html": "<p>hi</p>\n"})
    # a local bare remote that only has the first commit, so the later ones count as unpushed
    remote = root / "remotes" / "dashboards.git"
    remote.mkdir(parents=True)
    _git(remote, "init", "-q", "--bare")
    _git(db, "remote", "add", "origin", remote.as_posix())
    _git(db, "push", "-q", "-u", "origin", "main")
    _commit(db, J2, "2026-11-20T16:30:00-07:00", "Dark mode", {"web/app.js": "1\n", "web/app.css": "a{}\n"})
    _commit(db, OUTSIDER, "2026-04-01T10:00:00-06:00", "Fix typo", {"web/index.html": "<p>hello</p>\n"})
    # the same teammate under a second name, and a commit authored under Claude's own name
    _commit(db, ("sokafor", TEAMMATE[1]), "2026-04-02T10:00:00-06:00", "Tweak legend", {"web/legend.js": "1\n"})
    _commit(db, ("Claude", "noreply@anthropic.com"), "2026-04-03T10:00:00-06:00", "Refactor chart",
            {"web/chart.js": "1\n"})

    # --- personal repo the person excludes ---
    pd = root / "repos" / "dotfiles"
    _init(pd)
    _commit(pd, J1, "2026-05-05T10:00:00-06:00", "vimrc", {".vimrc": "set nu\n"})

    # --- a folder that is not a git repo ---
    (root / "repos" / "not-a-repo").mkdir()

    extras = build_extras(root, tp, db, J1)
    home = build_claude_home(root / "claude-home")

    cfg_path = root / "wrapped.toml"
    rp = lambda p: p.as_posix()  # noqa: E731
    cfg_path.write_text(f'''# Fictional example config
[person]
name = "Jordan Lee"
role = "Data Engineer"
team = "Analytics"
audience = "manager"

[window]
start = "2026-01-01"
end = "2026-12-31"
timezone = "commit"

[identity]
names = {json.dumps(PERSON["names"])}
emails = {json.dumps(PERSON["emails"])}

[repos]
include = ["{rp(tp)}", "{rp(db)}", "{rp(pd)}", "{rp(root / "repos" / "not-a-repo")}"]
exclude = ["{rp(pd)}"]
exclude_paths = ["data/*", "data/**"]

[privacy]
claude_projects = {{ include = ["*"], exclude = ["*scratch*"] }}
''', encoding="utf-8")
    return {"root": root, "config": cfg_path, "claude_home": home, "transit": tp, "dashboards": db,
            "dotfiles": pd, **extras}


def build_claude_home(home: Path) -> Path:
    proj = home / "projects"

    def session(folder: str, cwd: str, sid: str, start_hour: int, day: str, resumed: bool = False):
        d = proj / folder
        d.mkdir(parents=True, exist_ok=True)
        at = lambda clock: f"{day}T{start_hour:02d}:{clock}Z"  # noqa: E731
        first_usage = {"input_tokens": 100, "output_tokens": 50, "cache_read_input_tokens": 1000,
                       "cache_creation_input_tokens": 10}
        # Claude Code writes one line per content block of a reply; every line repeats the reply's message.id,
        # requestId and usage. This reply has two blocks, so two lines: it is still one turn with one usage.
        reply = {"model": "claude-opus-5-5", "role": "assistant", "id": f"msg_{sid}_1", "usage": first_usage}
        lines = [
            {"type": "user", "timestamp": at("00:00.000"), "sessionId": sid, "cwd": cwd, "uuid": f"{sid}-u1",
             "version": "2.1.100", "message": {"role": "user", "content": "SECRET_PROMPT_TEXT please help"}},
            {"type": "assistant", "timestamp": at("01:00.000"), "sessionId": sid, "cwd": cwd, "uuid": f"{sid}-a1",
             "requestId": f"req_{sid}_1", "version": "2.1.100",
             "message": {**reply, "content": [{"type": "text", "text": "SECRET_ASSISTANT_TEXT"}]}},
            {"type": "assistant", "timestamp": at("01:00.500"), "sessionId": sid, "cwd": cwd, "uuid": f"{sid}-a2",
             "requestId": f"req_{sid}_1", "version": "2.1.100",
             "message": {**reply, "content": [{"type": "tool_use", "id": f"toolu_{sid}_1", "name": "Bash",
                                               "input": {"command": "echo SECRET_TOOL_INPUT"}}]}},
            {"type": "user", "timestamp": at("02:00.000"), "sessionId": sid, "cwd": cwd, "uuid": f"{sid}-u2",
             "version": "2.1.100",
             "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"toolu_{sid}_1",
                                                      "content": "SECRET_TOOL_RESULT"}]}},
            {"type": "assistant", "timestamp": at("45:00.000"), "sessionId": sid, "cwd": cwd, "uuid": f"{sid}-a3",
             "requestId": f"req_{sid}_2", "version": "2.1.120",
             "message": {"model": "claude-sonnet-5-5", "role": "assistant", "id": f"msg_{sid}_2",
                         "usage": {"input_tokens": 200, "output_tokens": 80},
                         "content": [{"type": "tool_use", "id": "t2", "name": "Edit", "input": {"x": 1}},
                                     {"type": "tool_use", "id": "t3", "name": "Bash", "input": {"x": 2}}]}},
            # a record whose timestamp is not a string: skipped, never fatal
            {"type": "user", "timestamp": 1767225600, "sessionId": sid, "cwd": cwd, "version": "2.1.100",
             "message": {"role": "user", "content": "SECRET_PROMPT_TEXT odd"}},
        ]
        with (d / f"{sid}.jsonl").open("a", encoding="utf-8") as fh:
            for ln in lines:
                fh.write(json.dumps(ln) + "\n")
            fh.write("not json at all\n")
        if resumed:
            # a resumed session starts a new file that repeats the earlier messages (same uuids and message ids)
            # under the new session's id; nothing in it is new, so it adds nothing
            with (d / f"{sid}-resumed.jsonl").open("w", encoding="utf-8") as fh:
                for ln in lines:
                    fh.write(json.dumps({**ln, "sessionId": f"{sid}-resumed"}) + "\n")

    session("C--work-transit-pipeline", "C:/work/transit-pipeline", "s1", 15, "2026-03-03", resumed=True)
    session("C--work-transit-pipeline", "C:/work/transit-pipeline", "s2", 22, "2026-03-04")
    session("C--work-dashboards", "C:/work/dashboards", "s3", 16, "2026-11-20")
    session("C--work-dashboards", "C:/work/dashboards", "s0", 16, "2025-11-20")   # out of window
    session("C--work-scratch", "C:/work/scratch", "s4", 10, "2026-05-05")          # excluded project

    # one long sitting with a break in the middle, MCP tools on two servers and a dated model id
    def turn(clock: str, model: str, out: int, tools: list[str], tokens_in: int = 1000):
        return {"type": "assistant", "timestamp": f"2026-06-01T{clock}:00.000Z", "sessionId": "s5",
                "cwd": "C:/work/transit-pipeline", "version": "2.1.300",
                "message": {"model": model, "role": "assistant",
                            "usage": {"input_tokens": tokens_in, "output_tokens": out},
                            "content": [{"type": "tool_use", "id": f"t{i}", "name": t,
                                         "input": {"q": "SECRET_TOOL_INPUT"}} for i, t in enumerate(tools)]}}

    def prompt(clock: str):
        return {"type": "user", "timestamp": f"2026-06-01T{clock}:00.000Z", "sessionId": "s5",
                "cwd": "C:/work/transit-pipeline", "version": "2.1.300",
                "message": {"role": "user", "content": "SECRET_PROMPT_TEXT again"}}

    with (proj / "C--work-transit-pipeline" / "s5.jsonl").open("w", encoding="utf-8") as fh:
        for ln in [prompt("14:00"),
                   turn("14:10", "claude-haiku-5-5-20261001", 100_000, ["Read", "mcp__github__create_issue"]),
                   turn("14:25", "claude-haiku-5-5-20261001", 100_000,
                        ["Read", "mcp__github__list_prs", "mcp__linear__get_issue"]),
                   turn("14:40", "claude-opus-5-5", 50_000, ["Read", "mcp__github__create_issue", "Grep"]),
                   prompt("16:00"),                                   # an 80 minute break: not active time
                   turn("16:20", "claude-opus-5-5", 610, ["Edit"], tokens_in=500)]:
            fh.write(json.dumps(ln) + "\n")

    for folder, names in (("agents", ["reviewer", "planner"]), ("commands", ["ship"])):
        (home / folder).mkdir()
        for n in names:
            (home / folder / f"{n}.md").write_text(f"# {n}\n", encoding="utf-8")

    (home / "history.jsonl").write_text(json.dumps({"display": "SECRET_HISTORY"}) + "\n", encoding="utf-8")
    (home / "settings.json").write_text(json.dumps({
        "env": {"API_KEY": "SECRET_SETTING_VALUE"}, "model": "opus",
        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": []}], "Stop": [{"hooks": []}]},
    }), encoding="utf-8")
    (home / "CLAUDE.md").write_text("# my rules\n", encoding="utf-8")
    (home / "skills" / "wrapped").mkdir(parents=True)
    (home / "skills" / "wrapped" / "SKILL.md").write_text("---\nname: wrapped\n---\n", encoding="utf-8")
    (home / "plugins").mkdir()
    (home / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"superpowers@claude-plugins-official": [{}]}}), encoding="utf-8")
    return home


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = Path(sys.argv[1])
    if out.exists():
        try:
            out.rmdir()            # succeeds only for an empty folder; build() makes it again
        except OSError:
            sys.exit(f"{out} is not empty")
    paths = build(out)
    print(f"fixtures written to {out}\nconfig: {paths['config']}")
