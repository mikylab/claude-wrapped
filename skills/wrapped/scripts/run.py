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
import verify  # noqa: E402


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
    out = Path(cfgmod.expand(a.out_dir or f"~/wrapped/{autoconfig.default_window()[0][:4]}"))
    target = out / "wrapped.toml"
    if not target.exists():
        out.mkdir(parents=True, exist_ok=True)
        target.write_text(autoconfig.render_toml(autoconfig.detect(home)), encoding="utf-8")
        print(f"settings: wrote {target.as_posix()} with detected defaults")
    else:
        print(f"settings: using {target.as_posix()}")
    cfg = cfgmod.load(target, overrides={"privacy": {"claude_usage": False}} if a.no_claude else None)

    git = collect_git.collect(cfg)
    claude = collect_claude.collect(cfg, home) if cfg["privacy"]["claude_usage"] else None
    facts = merge_facts.merge(cfg, git, claude)
    (out / "facts.json").write_text(json.dumps(facts, indent=2), encoding="utf-8")
    print(f"facts:    {git['totals']['commits']} commits by you in {git['repo_count']} of {len(git['repos'])} repos"
          + (f", {claude.get('sessions', 0)} Claude Code sessions" if claude else ", Claude usage off"))

    answers_file = out / "answers.json"
    answers = json.loads(answers_file.read_text(encoding="utf-8")) if answers_file.is_file() else {}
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
            made = export_cards.export(out / "wrapped.html", out / "cards", found)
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
