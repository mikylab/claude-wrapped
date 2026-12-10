"""Merge collector outputs into one facts.json with a privacy manifest.

Usage:
  python merge_facts.py --config wrapped.toml --git facts.git.json --claude facts.claude.json --out facts.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfgmod  # noqa: E402
import nerd  # noqa: E402
import persona  # noqa: E402

SCHEMA_VERSION = 4


def manifest_settings(cfg: dict) -> dict:
    """The privacy settings used, for the manifest. Under repo aliases the claude_projects patterns are counted,
    not copied: a pattern like "*acme-client*" names the project it leaves out."""
    s = {k: v for k, v in cfg["privacy"].items() if k != "redact_patterns"}
    if cfg["privacy"]["repo_names"] != "real":
        cp = cfg["privacy"]["claude_projects"]
        s["claude_projects"] = {"include_patterns": len(cp.get("include", [])),
                                "exclude_patterns": len(cp.get("exclude", []))}
    return s


def merge(cfg: dict, git: dict, claude: dict | None) -> dict:
    skipped = git.get("skipped_repos", [])
    if cfg["privacy"]["repo_names"] != "real":   # reasons only, even for a facts.git.json made with other settings
        skipped = [{"reason": s.get("reason", "")} for s in skipped]
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "person": {k: cfg["person"][k] for k in ("name", "role", "team", "audience")},
        "window": git.get("window"),
        "git": git,
        "claude": claude or {"disabled": True},
        "persona": persona.choose(git),
        "nerd": nerd.choose(git, claude),
        "privacy_manifest": {
            "preset": cfg["privacy"]["preset"],
            "settings": manifest_settings(cfg),
            "custom_redact_patterns": len(cfg["privacy"]["redact_patterns"]),
            "redactions_applied": git.get("redactions", 0),
            "repos_skipped": skipped,
            "hard_limits": cfg["hard_limits"],
        },
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="wrapped.toml")
    ap.add_argument("--git", default="facts.git.json")
    ap.add_argument("--claude", default="facts.claude.json")
    ap.add_argument("--out", default="facts.json")
    a = ap.parse_args(argv)
    cfg = cfgmod.load(a.config)
    git = json.loads(Path(a.git).read_text(encoding="utf-8"))
    claude = json.loads(Path(a.claude).read_text(encoding="utf-8")) if Path(a.claude).is_file() else None
    Path(a.out).write_text(json.dumps(merge(cfg, git, claude), indent=2), encoding="utf-8")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
