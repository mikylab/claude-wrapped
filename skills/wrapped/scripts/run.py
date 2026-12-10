"""One command: settings -> collect -> facts.json -> wrapped.html -> verify -> card images.

Usage:
  python run.py [--out-dir ~/wrapped/2026] [--claude-home ~/.claude]
Creates wrapped.toml with detected defaults if there isn't one, then builds everything into the output folder.
Prints only aggregate counts, never file contents.
"""
from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import autoconfig  # noqa: E402
import browser as browsermod  # noqa: E402
import build_wrapped  # noqa: E402
import export_cards  # noqa: E402
import collect_claude  # noqa: E402
import collect_git  # noqa: E402
import config as cfgmod  # noqa: E402
import merge_facts  # noqa: E402
import persona  # noqa: E402
import verify  # noqa: E402


def problem(exc: Exception, target: Path) -> str | None:
    """One line for the person about a settings or setup problem, or None for anything unexpected."""
    first = (str(exc).strip().splitlines() or [type(exc).__name__])[0]
    where = target.as_posix()
    if isinstance(exc, collect_git.GitNotFound):
        return first
    if isinstance(exc, tomllib.TOMLDecodeError):
        return f"{where} is not valid TOML ({first}); fix it, or delete it to start again with detected defaults"
    if isinstance(exc, (cfgmod.ConfigError, ValueError)):
        return f"{first} (in {where}; fix it there or run /wrapped configure)"
    if isinstance(exc, OSError):
        return f"could not read or write {exc.filename or where}: {exc.strerror or first}"
    return None


HISTORY_SLACK_DAYS = 31   # a first session within a month of the window's start is just when you started


def history_note(claude: dict | None, window: dict) -> str | None:
    """One line when the Claude Code history on disk starts well after the window: Claude Code deletes session
    files older than cleanupPeriodDays (30 by default), so the Claude cards cover only what is left."""
    import datetime as dt
    try:
        first = dt.date.fromisoformat((claude or {})["first_day"])
        start = dt.date.fromisoformat(window["start"])
    except (KeyError, TypeError, ValueError):
        return None
    if (first - start).days <= HISTORY_SLACK_DAYS:
        return None
    return (f"your Claude Code history starts {first:%b} {first.day}, not {start:%b} {start.day}: Claude Code "
            f"deletes sessions after cleanupPeriodDays (30 days by default), so the Claude cards cover only what "
            f"is left. For a full year next time, add \"cleanupPeriodDays\": 400 to ~/.claude/settings.json")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--claude-home", default=str(Path.home() / ".claude"))
    ap.add_argument("--no-claude", action="store_true",
                    help="skip Claude Code usage for this run; no transcript file is opened")
    ap.add_argument("--no-card-images", action="store_true", help="skip the per-card PNGs for this run")
    ap.add_argument("--no-open", action="store_true", help="don't open the page in a browser when it's built")
    a = ap.parse_args(argv)
    cfgmod.safe_console()
    home = Path(cfgmod.expand(a.claude_home))
    out = Path(cfgmod.expand(a.out_dir)) if a.out_dir else autoconfig.default_out_dir()
    target = out / "wrapped.toml"
    try:
        target, wrote = autoconfig.ensure_settings(out, home)
        print(f"settings: wrote {target.as_posix()} with detected defaults" if wrote
              else f"settings: using {target.as_posix()}")
        cfg = cfgmod.load(target, overrides={"privacy": {"claude_usage": False}} if a.no_claude else None)
        git = collect_git.collect(cfg)
        claude = collect_claude.collect(cfg, home) if cfg["privacy"]["claude_usage"] else None
    except Exception as exc:  # noqa: BLE001 - only the expected kinds get a friendly line; the rest re-raise
        line = problem(exc, target)
        if line is None:
            raise
        print(f"problem:  {line}")
        return 2
    facts = merge_facts.merge(cfg, git, claude)
    (out / "facts.json").write_text(json.dumps(facts, indent=2), encoding="utf-8")
    print(f"facts:    {git['totals']['commits']} commits by you in {git['repo_count']} of {len(git['repos'])} repos"
          + (f", {claude.get('sessions', 0)} Claude Code sessions" if claude else ", Claude usage off"))
    note = history_note(claude, git.get("window") or {})
    if note:
        print(f"claude:   {note}")
    if facts.get("persona"):
        print(f"persona:  {persona.summary_line(facts['persona'])}")
    if facts.get("nerd"):
        print(f"nerd:     {facts['nerd'][0]['id']} ({len(facts['nerd'])} facts fired)")

    answers_file = out / "answers.json"
    try:
        # utf-8-sig: a file saved by Notepad or PowerShell 5.1 starts with a byte order mark
        answers = json.loads(answers_file.read_text(encoding="utf-8-sig")) if answers_file.is_file() else {}
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        print(f"problem:  {answers_file.as_posix()} is not valid JSON ({exc}). Fix it (a trailing comma is the "
              f"usual cause) or delete it, then run again")
        return 2
    if not isinstance(answers, dict):
        print(f"problem:  {answers_file.as_posix()} must be a JSON object ({{...}}), then run again")
        return 2
    page, report = build_wrapped.build(cfg, facts, answers)
    (out / "wrapped.html").write_text(page, encoding="utf-8")
    for r in report:
        if not r["built"]:
            print(f"skipped:  {r['card']} ({r['reason']})")
    result = verify.verify(page, facts, answers)
    for line in result["problems"]:
        print("PROBLEM", line)
    print(f"page:     {(out / 'wrapped.html').as_posix()} ({sum(r['built'] for r in report)} cards, "
          f"{result['claims']} numbers checked, {'OK' if result['ok'] else 'FAILED'})")
    if result["ok"] and cfg["outputs"]["card_images"] and not a.no_card_images:
        found = browsermod.find_browser(cfg)
        if found:
            try:
                made = export_cards.export(out / "wrapped.html", out / "cards", found)
            except OSError as exc:  # includes browser.OutputLocked: a card image open in another program
                print(f"cards:    {(str(exc).strip().splitlines() or [type(exc).__name__])[0]}")
            else:
                print(f"cards:    {len(made)} images in {(out / 'cards').as_posix()}"
                      if made else "cards:    the browser could not save card images; the page itself is fine")
        else:
            print("cards:    no Chrome, Edge or Chromium found, so no card images (the page itself is fine)")
    if result["ok"]:
        link = (out / "wrapped.html").resolve().as_uri()
        print(f"link:     {link}")
        if cfg["outputs"]["open"] and not a.no_open:
            import webbrowser
            if not webbrowser.open(link):
                print("open:     couldn't open a browser here; use the link above")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
