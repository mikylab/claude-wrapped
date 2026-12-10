"""Collect Claude Code usage facts for /wrapped. Metadata only, stdlib only.

What is kept from ~/.claude/projects/*/*.jsonl (and */<session>/subagents/*.jsonl), per line, and nothing else
(each line is parsed in memory; only these fields are copied out):
  timestamp, sessionId, cwd, version, type, uuid, requestId, message.id,
  message.model, message.usage.{input,output,cache_creation_input,cache_read_input}_tokens,
  message.content[].name and .id for blocks of type "tool_use" (the tool's name, never its input),
  whether a block is a tool_result, and the isSidechain / isMeta / isCompactSummary flags (so only lines the
  person typed count as prompts).
uuid, requestId, message.id and the tool_use id are only used to count a reply once: Claude Code writes one line
per content block, each repeating the reply's usage, and a resumed session repeats earlier lines in a new file.
cwd is only compared with the repos.include / repos.exclude paths, so a session that `cd`s into a subfolder still
belongs to its repo (and stays excluded with it); what is kept is a repo or folder name, never the path. A
session in the home folder (whose name is the user name) or with no working folder is kept as "Other folders".
Prompt text, replies, tool inputs and tool results are never copied out. history.jsonl is never opened.

What is kept from config: names of skills/agents/commands folders, names of installed plugins,
key names (never values) of settings.json, number of hooks, and whether CLAUDE.md exists.

Usage:
  python collect_claude.py --config wrapped.toml --out facts.claude.json [--claude-home ~/.claude] [--dry-run]
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import fnmatch
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfgmod  # noqa: E402
from autoconfig import encode_project_folder  # noqa: E402
from collect_git import parse_window  # noqa: E402

USAGE_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
NEVER_OPEN = {"history.jsonl", ".credentials.json", "credentials.json"}


OTHER_FOLDERS = "Other folders"  # the home folder or no folder: its name would be the user name or a whole path
SITTING_GAP_MINUTES = 30       # a pause longer than this is not counted as time spent in a session
TOKENS_PER_NOVEL = 120_000      # rough: a 90,000-word novel at about 0.75 words per token
TOKENS_PER_PAGE = 330           # rough: 250 words a page


def group_tools(tools: collections.Counter, alias: bool, limit: int = 10) -> list[dict]:
    """Tool names with uses, most used first. MCP tools (mcp__<server>__<tool>) are added up per server."""
    grouped: dict[tuple[str, bool], int] = {}
    for name, uses in tools.items():
        mcp = name.startswith("mcp__")
        key = ((name[5:].split("__")[0] or "unnamed") if mcp else name, mcp)
        grouped[key] = grouped.get(key, 0) + uses
    ranked = sorted(grouped.items(), key=lambda kv: -kv[1])
    out, servers = [], 0
    for (name, mcp), uses in ranked:
        if mcp:
            servers += 1
            name = f"MCP server {servers}" if alias else f"{name} (MCP)"
        out.append({"tool": name, "uses": uses, "mcp": mcp})
    return out[:limit]


def active_minutes(times: list[dt.datetime], gap: int = SITTING_GAP_MINUTES) -> int:
    """Minutes between a session's first and last record, leaving out every pause longer than `gap` minutes."""
    times = sorted(times)
    total = sum(s for s in ((b - a).total_seconds() for a, b in zip(times, times[1:])) if s <= gap * 60)
    return round(total / 60)


def tokens_human(output_tokens: int) -> dict | None:
    """Output tokens as novels (one decimal), or as whole pages below one novel. None when under a page."""
    rates = {"tokens_per_novel": TOKENS_PER_NOVEL, "tokens_per_page": TOKENS_PER_PAGE}
    if output_tokens >= TOKENS_PER_NOVEL:
        return {"unit": "novels", "count": round(output_tokens / TOKENS_PER_NOVEL, 1), **rates}
    pages = round(output_tokens / TOKENS_PER_PAGE)
    return {"unit": "pages", "count": pages, **rates} if pages else None


def setup_counts(inv: dict) -> dict:
    return {"skills": len(inv.get("skills", [])), "agents": len(inv.get("agents", [])),
            "commands": len(inv.get("commands", [])), "plugins": len(inv.get("plugins", [])),
            "hooks": int(inv.get("hook_count", 0))}


def extract(line: str) -> dict | None:
    """Pull allowlisted metadata out of one transcript line. Returns None for unusable lines."""
    try:
        rec = json.loads(line)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(rec, dict) or not isinstance(rec.get("timestamp"), str) or not rec["timestamp"]:
        return None
    msg = rec.get("message") if isinstance(rec.get("message"), dict) else {}
    usage = msg.get("usage") if isinstance(msg.get("usage"), dict) else {}
    tools = []
    content = msg.get("content")
    if isinstance(content, list):
        tools = [(b.get("id") if isinstance(b.get("id"), str) else None, b.get("name")) for b in content
                 if isinstance(b, dict) and b.get("type") == "tool_use" and isinstance(b.get("name"), str)]
    ident = lambda v: v if isinstance(v, str) and v else None  # noqa: E731
    return {
        "timestamp": rec["timestamp"],
        "uuid": ident(rec.get("uuid")),
        # one reply is written as one line per content block, each repeating message.id, requestId and usage
        "reply": (ident(msg.get("id")), ident(rec.get("requestId"))) if ident(msg.get("id")) else None,
        "session": str(rec.get("sessionId") or ""),
        "cwd": ident(rec.get("cwd")),     # compared with the configured repo paths; only a folder name is kept
        "version": rec.get("version") if isinstance(rec.get("version"), str) else None,
        "type": rec.get("type") if rec.get("type") in ("user", "assistant") else None,
        "model": msg.get("model") if isinstance(msg.get("model"), str) else None,
        "usage": {k: int(usage.get(k) or 0) for k in USAGE_KEYS if isinstance(usage.get(k, 0), (int, float))},
        "tools": tools,
        "tool_result": isinstance(content, list) and any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in content),
        # a user line the person didn't type: a subagent's brief, a compaction summary, a command's own output
        "not_typed": any(rec.get(k) is True for k in ("isSidechain", "isMeta", "isCompactSummary")),
    }


def _parse_ts(ts, tz) -> dt.datetime | None:
    if not isinstance(ts, str):
        return None
    try:
        t = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone(tz) if tz else t.astimezone()  # "commit" tz → this machine's local clock


class Places:
    """Which configured repo a working folder belongs to. A folder inside a repo (after a `cd src`) belongs to it."""

    def __init__(self, cfg: dict):
        def entry(p):
            return cfgmod.path_key(cfgmod.expand(p)), Path(cfgmod.expand(p)).name
        self.included = [entry(p) for p in cfg["repos"]["include"]]
        self.excluded = [entry(p)[0] for p in cfg["repos"]["exclude"]]
        fold = (lambda s: s.lower()) if os.name == "nt" else (lambda s: s)
        self.fold = fold
        # ~/.claude/projects folder names are the starting folder with every other character turned into "-"
        self.folders_excluded = {fold(encode_project_folder(Path(cfgmod.expand(p)).resolve()))
                                 for p in cfg["repos"]["exclude"]}
        self.folders_included = {fold(encode_project_folder(Path(cfgmod.expand(p)).resolve())): name
                                 for p, (_, name) in zip(cfg["repos"]["include"], self.included)}
        self.cache: dict[str, tuple[bool, str | None]] = {}
        self.home = cfgmod.path_key(str(Path.home()))

    @staticmethod
    def _inside(key: str, root: str) -> bool:
        return key == root or key.startswith(root.rstrip(os.sep) + os.sep)

    def of(self, cwd: str) -> tuple[bool, str | None]:
        """(in an excluded repo, name of the included repo it is in or None)."""
        if cwd not in self.cache:
            key = cfgmod.path_key(cwd)
            if any(self._inside(key, r) for r in self.excluded):
                self.cache[cwd] = (True, None)
            else:
                inside = [(len(r), n) for r, n in self.included if self._inside(key, r)]
                self.cache[cwd] = (False, max(inside)[1] if inside else None)
        return self.cache[cwd]

    def is_home_or_above(self, cwd: str) -> bool:
        """True for the home folder itself or a folder that holds it (C:\\Users, /home, a drive root)."""
        return self._inside(self.home, cfgmod.path_key(cwd))

    def folder(self, name: str) -> tuple[bool, str | None]:
        """The same, for a transcript folder name."""
        name = self.fold(name)
        return name in self.folders_excluded, self.folders_included.get(name)


def project_allowed(label: str, rules: dict) -> bool:
    inc, exc = rules.get("include", ["*"]), rules.get("exclude", [])
    return any(fnmatch.fnmatch(label, g) for g in inc) and not any(fnmatch.fnmatch(label, g) for g in exc)


def config_inventory(home: Path) -> dict:
    def names(d: Path, pattern="*"):
        return sorted(p.stem if p.is_file() else p.name for p in d.glob(pattern)) if d.is_dir() else []

    inv: dict = {
        "skills": names(home / "skills"),
        "agents": names(home / "agents", "*.md"),
        "commands": names(home / "commands", "*.md"),
        "has_global_claude_md": (home / "CLAUDE.md").is_file(),
    }
    plugins_file = home / "plugins" / "installed_plugins.json"
    if plugins_file.is_file():
        try:
            data = json.loads(plugins_file.read_text(encoding="utf-8-sig"))   # -sig: a BOM is skipped
            plugs = data.get("plugins", data) if isinstance(data, dict) else {}
            inv["plugins"] = sorted(k.split("@")[0] for k in plugs) if isinstance(plugs, dict) else []
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            inv["plugins"] = []
    settings = home / "settings.json"
    if settings.is_file():
        try:
            s = json.loads(settings.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            s = {}
        inv["settings_keys"] = sorted(s.keys()) if isinstance(s, dict) else []
        hooks = s.get("hooks", {}) if isinstance(s, dict) else {}
        inv["hook_count"] = sum(len(v) for v in hooks.values() if isinstance(v, list)) if isinstance(hooks, dict) else 0
    return inv


def collect(cfg: dict, home: Path) -> dict:
    start, end, tz = parse_window(cfg)
    rules = cfg["privacy"]["claude_projects"]
    alias = cfg["privacy"]["repo_names"] == "alias"
    proj_root = home / "projects"

    sessions: dict[str, dict] = {}
    tools = collections.Counter()
    models = collections.Counter()
    tokens = collections.Counter()
    by_hour = collections.Counter()
    by_weekday = collections.Counter()
    versions: set[str] = set()
    prompts = 0
    skipped_projects = 0
    seen_lines: set[str] = set()                  # uuids: a resumed session repeats earlier lines in a new file
    replies: dict[tuple, set] = {}                # (message.id, requestId) -> tool_use ids counted for that reply
    reply_usage: dict[tuple, dict] = {}           # (message.id, requestId) -> the largest usage seen for that reply

    places = Places(cfg)
    # a subagent's own transcript sits in <project>/<session>/subagents/; it belongs to the project folder
    files = sorted([*proj_root.glob("*/*.jsonl"), *proj_root.glob("*/*/subagents/*.jsonl")]) \
        if proj_root.is_dir() else []
    for f in files:
        if f.name in NEVER_OPEN or cfgmod.is_never_read(f):
            continue
        folder_name = f.relative_to(proj_root).parts[0]
        folder_excluded, folder_repo = places.folder(folder_name)
        start_dir = None              # the folder the session started in: a later `cd` doesn't change its project
        with f.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = extract(line)
                if not m:
                    continue
                t = _parse_ts(m["timestamp"], tz)
                if t is None or not (start <= t.date() <= end):
                    continue
                if m["uuid"]:
                    if m["uuid"] in seen_lines:
                        continue
                    seen_lines.add(m["uuid"])
                if m["type"] == "assistant" and m["reply"] and m["reply"] in replies:
                    # another block of a reply already counted: only tool uses not seen yet are added
                    done = replies[m["reply"]]
                    for tid, name in m["tools"]:
                        if tid is None or tid not in done:
                            done.add(tid)
                            tools[name] += 1
                    # a block written before the reply finished can carry a partial count: keep the largest
                    seen = reply_usage[m["reply"]]
                    for k, v in m["usage"].items():
                        seen[k] = max(seen.get(k, 0), v)
                    continue
                cwd = m["cwd"]
                start_dir = start_dir or cwd
                excluded, repo = places.of(cwd) if cwd else (False, None)
                start_excluded, start_repo = places.of(start_dir) if start_dir else (False, None)
                repo_name = repo or folder_repo or start_repo
                # a session in your home folder (its name is your user name) or with no working folder at all
                # (the transcript folder's name is the whole path) is kept as "Other folders"; the patterns in
                # claude_projects still see the real name
                match_name = repo_name or (Path(start_dir).name if start_dir else None) or folder_name
                label = repo_name or (Path(start_dir).name if start_dir and not places.is_home_or_above(start_dir)
                                      else OTHER_FOLDERS)
                if excluded or start_excluded or folder_excluded or not project_allowed(match_name, rules):
                    skipped_projects += 1
                    continue
                sid = m["session"] or f.stem
                s = sessions.setdefault(sid, {"project": label, "first": t, "last": t, "turns": 0, "times": []})
                s["first"], s["last"] = min(s["first"], t), max(s["last"], t)
                s["times"].append(t)
                if m["type"] == "user" and not m["tool_result"] and not m["not_typed"]:
                    prompts += 1
                if m["type"] == "assistant":
                    s["turns"] += 1
                    if m["model"] and not m["model"].startswith("<"):
                        models[m["model"]] += 1
                    tools.update(name for _, name in m["tools"])
                    if m["reply"]:
                        replies[m["reply"]] = {tid for tid, _ in m["tools"]}
                        reply_usage[m["reply"]] = dict(m["usage"])
                    else:
                        tokens.update(m["usage"])
                    by_hour[t.hour] += 1
                    by_weekday[t.strftime("%A")] += 1
                if m["version"]:
                    versions.add(m["version"])

    for usage in reply_usage.values():
        tokens.update(usage)
    inventory = config_inventory(home)
    setup = setup_counts(inventory)
    if alias:   # skill, agent, command and plugin names can name a project or client: counts only
        for k in ("skills", "agents", "commands", "plugins"):
            inventory.pop(k, None)
    if not sessions:
        return {"sessions": 0, "config": inventory, "setup": setup}

    # every day with a record, so a session resumed over several days counts each of them
    days = sorted({t.date() for s in sessions.values() for t in s["times"]})
    streak = best = 1
    for a, b in zip(days, days[1:]):
        streak = streak + 1 if (b - a).days == 1 else 1
        best = max(best, streak)
    by_month = collections.Counter(s["first"].strftime("%Y-%m") for s in sessions.values())
    per_proj = collections.Counter(s["project"] for s in sessions.values())
    labels = {p: (f"Claude project {i + 1}" if alias else p) for i, (p, _) in enumerate(per_proj.most_common())}
    total_assistant = sum(models.values()) or 1

    def ver_key(v):
        return tuple(int(x) if x.isdigit() else 0 for x in v.split("."))

    return {
        "sessions": len(sessions),
        "active_days": len(days),
        # the earliest day still on disk: Claude Code deletes sessions after cleanupPeriodDays (30 by default)
        "first_day": days[0].isoformat(),
        "longest_streak_days": best,
        "prompts": prompts,
        "assistant_turns": sum(s["turns"] for s in sessions.values()),
        "busiest_month": dict(zip(("month", "sessions"), by_month.most_common(1)[0])),
        "by_month": dict(sorted(by_month.items())),
        "by_hour": {str(h): by_hour[h] for h in sorted(by_hour)},
        "by_weekday": dict(by_weekday.most_common()),
        "peak_hour": by_hour.most_common(1)[0][0] if by_hour else None,
        "longest_sitting": {"active_minutes": max(active_minutes(s["times"]) for s in sessions.values()),
                            "gap_minutes": SITTING_GAP_MINUTES},
        "top_tools": group_tools(tools, alias),
        "models": [{"model": k, "share": round(v / total_assistant, 4)} for k, v in models.most_common()],
        "tokens": {k: tokens.get(k, 0) for k in USAGE_KEYS},
        **({"tokens_human": human} if (human := tokens_human(tokens.get("output_tokens", 0))) else {}),
        "projects": [{"project": labels[p], "sessions": n} for p, n in per_proj.most_common()],
        "claude_code_versions": {"first": min(versions, key=ver_key), "last": max(versions, key=ver_key),
                                 "count": len(versions)} if versions else {},
        "filtered_out_records": skipped_projects,
        "config": inventory,
        "setup": setup,
    }


def dry_run(cfg: dict, home: Path) -> dict:
    proj_root = home / "projects"
    folders = sorted(p.name for p in proj_root.iterdir() if p.is_dir()) if proj_root.is_dir() else []
    return {
        "claude_home": str(home),
        "enabled": cfg["privacy"]["claude_usage"],
        "project_folders": len(folders),
        "transcript_files": (len(list(proj_root.glob("*/*.jsonl")))
                             + len(list(proj_root.glob("*/*/subagents/*.jsonl")))) if proj_root.is_dir() else 0,
        "fields_read": ["timestamp", "sessionId", "cwd (matched to your repos; only a repo or folder name is kept)",
                        "version", "type",
                        "uuid, requestId, message.id (to count each reply once)",
                        "message.model", "message.usage token counts", "tool_use block names and ids",
                        "isSidechain / isMeta / isCompactSummary flags (so only what you typed counts as a prompt)"],
        "never_read": sorted(NEVER_OPEN),
        "never_kept": ["prompt/response text", "tool inputs", "tool results", "settings.json values"],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="wrapped.toml")
    ap.add_argument("--out", default="facts.claude.json")
    ap.add_argument("--claude-home", default=str(Path.home() / ".claude"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    cfg = cfgmod.load(a.config)
    home = Path(cfgmod.expand(a.claude_home))
    if a.dry_run:
        print(json.dumps(dry_run(cfg, home), indent=2))
        return 0
    if not cfg["privacy"]["claude_usage"]:
        Path(a.out).write_text(json.dumps({"disabled": True}, indent=2), encoding="utf-8")
        print("Claude usage collection is off (privacy.claude_usage = false)")
        return 0
    facts = collect(cfg, home)
    Path(a.out).write_text(json.dumps(facts, indent=2), encoding="utf-8")
    print(f"wrote {a.out}: {facts['sessions']} Claude Code sessions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
