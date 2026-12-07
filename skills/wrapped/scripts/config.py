"""Load, merge and validate /wrapped settings.

Precedence (first wins): CLI overrides > ./wrapped.toml > ~/.claude/wrapped/config.toml > preset > defaults.
Hard limits in HARD_LIMITS can never be loosened by any setting.
"""
from __future__ import annotations

import copy
import fnmatch
import os
import re
import sys
import tomllib
from pathlib import Path

# Things no config can turn on. Collectors import these directly.
HARD_LIMITS = {
    # file name globs that are never opened, listed or summarised
    "never_read": [
        ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*",
        "*credentials*", "*secret*", "*token*", ".netrc", ".npmrc", ".pypirc", "*.kdbx",
    ],
    # transcript content (prompts, replies, tool inputs/outputs) is never read
    "claude_transcript_content": False,
    # never write to repos or remotes
    "read_only": True,
}

DEFAULT_REDACT_PATTERNS = [
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+",          # email addresses
    r"\b\d{9}\b",                              # 9-digit IDs (student/employee style)
    r"\b\d{3}-\d{2}-\d{4}\b",                  # SSN-shaped
    r"\b(?:sk|pk|ghp|gho|xox[abp])[-_][A-Za-z0-9_-]{10,}\b",  # token-shaped strings
]

DEFAULTS: dict = {
    "person": {"name": "", "role": "", "team": "", "audience": "team"},
    "window": {"start": "", "end": "", "timezone": "commit"},
    "identity": {"names": [], "emails": []},
    "repos": {"include": [], "exclude": [], "exclude_paths": []},
    # aliases: show a teammate under a chosen name; key = any name or email they commit under
    "teammates": {"aliases": {}},
    "privacy": {
        "preset": "standard",
        "claude_usage": True,
        "claude_projects": {"include": ["*"], "exclude": []},
        "repo_names": "real",          # real | alias
        "teammates": "full",           # full | first | initials | hidden
        "commit_subjects": "redacted", # redacted | drop
        "docs_summaries": True,
        "loose_ends": True,
        "redact_patterns": [],         # added on top of DEFAULT_REDACT_PATTERNS
    },
    "outputs": {
        "review": True,
        "wrapped": True,
        "video": True,
        "card_images": True,           # one PNG per card, when a browser is installed
        "open": True,                  # open wrapped.html after a build that verified, and wrapped.mp4 after a video
        "browser": "",                 # path to Chrome, Edge or Chromium; empty = find one
        "cards": [
            "intro", "total", "projects", "genres", "busiest_month", "clock", "streak", "glow_up", "quality",
            "claude", "instruments", "models", "tokens", "setup", "collaborator", "biggest_hit", "unreleased",
            "tracklist", "persona", "teammate", "summary",
        ],
    },
    "review": {"paper": "Letter"},     # Letter | A4
    # theme picks the palette; primary/accent/ink/paper override single colours of it when set
    "brand": {"theme": "ember", "primary": "", "accent": "", "ink": "", "paper": "",
              "font": "Inter", "display_font": "", "logo": ""},
    "video": {"seconds": 30, "music": True, "seed": 2026,
              # the highlights; cards that were skipped drop out and the rest share the time
              "cards": ["intro", "total", "projects", "genres", "busiest_month", "clock", "claude", "instruments",
                        "persona", "teammate", "summary"]},
}

PRESETS: dict[str, dict] = {
    "strict": {"privacy": {
        "claude_usage": False, "repo_names": "alias", "teammates": "hidden",
        "commit_subjects": "drop", "docs_summaries": False, "loose_ends": False,
    }},
    "standard": {},
}
# Older names that still load. "open" was a third level identical to "standard" and was removed in 0.2.
PRESET_ALIASES = {"open": "standard"}

THEMES: dict[str, dict] = {
    # warm orange family with a violet contrast field; the default, made for Claude Code users
    "ember":    {"primary": "#E2622E", "accent": "#5B3DF5", "ink": "#1B1614", "paper": "#F6EDE0"},
    # deep green and gold
    "forest":   {"primary": "#0B4D3B", "accent": "#E3B23C", "ink": "#06241C", "paper": "#FBF4E2"},
    # terminal: phosphor green on near-black with a magenta contrast field
    "terminal": {"primary": "#17C964", "accent": "#F31260", "ink": "#0C0F0D", "paper": "#EAF7EE"},
    # high-contrast pop: hot pink and electric blue
    "neon":     {"primary": "#FF3D8B", "accent": "#2D5BFF", "ink": "#140A1F", "paper": "#FFF1F6"},
}


def brand_colors(cfg: dict) -> dict:
    """Theme colours with any single-colour overrides applied."""
    b = cfg["brand"]
    return {k: (b.get(k) or THEMES[b["theme"]][k]) for k in ("primary", "accent", "ink", "paper")}


AUDIENCE_PRESET = {"manager": "standard", "committee": "standard", "team": "standard", "social": "strict"}

ENUMS = {
    ("person", "audience"): {"manager", "committee", "team", "social"},
    ("privacy", "preset"): set(PRESETS),
    ("privacy", "repo_names"): {"real", "alias"},
    ("privacy", "teammates"): {"full", "first", "initials", "hidden"},
    ("privacy", "commit_subjects"): {"redacted", "drop"},
    ("review", "paper"): {"Letter", "A4"},
}

USER_CONFIG = Path.home() / ".claude" / "wrapped" / "config.toml"


class ConfigError(ValueError):
    pass


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _read_toml(path: Path) -> dict:
    if not path.is_file():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def load(project_config: str | Path | None = None, overrides: dict | None = None,
         user_config: str | Path | None = USER_CONFIG) -> dict:
    """Merge layers and return a validated config dict."""
    layers = [
        _read_toml(Path(user_config)) if user_config else {},
        _read_toml(Path(project_config)) if project_config else {},
        overrides or {},
    ]
    explicit: dict = {}
    for layer in layers:
        explicit = deep_merge(explicit, layer)

    # preset: explicit choice, else suggested by audience
    audience = explicit.get("person", {}).get("audience", DEFAULTS["person"]["audience"])
    preset = explicit.get("privacy", {}).get("preset") or AUDIENCE_PRESET.get(audience, "standard")
    preset = PRESET_ALIASES.get(preset, preset)
    explicit.get("privacy", {}).pop("preset", None)
    if preset not in PRESETS:
        raise ConfigError(f"privacy.preset must be one of {sorted(PRESETS)}, got {preset!r}")

    cfg = deep_merge(DEFAULTS, PRESETS[preset])
    cfg = deep_merge(cfg, explicit)        # explicit per-setting overrides beat the preset
    cfg["privacy"]["preset"] = preset
    validate(cfg)
    cfg["hard_limits"] = copy.deepcopy(HARD_LIMITS)  # always re-attached, cannot be overridden
    return cfg


def validate(cfg: dict) -> None:
    if "hard_limits" in cfg and cfg["hard_limits"] != HARD_LIMITS:
        raise ConfigError("hard_limits cannot be changed in config")
    for (section, key), allowed in ENUMS.items():
        val = cfg.get(section, {}).get(key)
        if val not in allowed:
            raise ConfigError(f"{section}.{key} must be one of {sorted(allowed)}, got {val!r}")
    for p in cfg["privacy"]["redact_patterns"]:
        try:
            re.compile(p)
        except re.error as e:
            raise ConfigError(f"bad redact pattern {p!r}: {e}") from e
    if cfg["brand"]["theme"] not in THEMES:
        raise ConfigError(f"brand.theme must be one of {sorted(THEMES)}, got {cfg['brand']['theme']!r}")
    for k in ("primary", "accent", "ink", "paper"):
        if cfg["brand"][k] and not re.fullmatch(r"#[0-9A-Fa-f]{6}", cfg["brand"][k]):
            raise ConfigError(f"brand.{k} must be a #RRGGBB colour (or empty to use the theme)")
    for k in ("font", "display_font"):
        # the names go into the page's CSS, so only letters, digits, spaces, commas, quotes and hyphens
        if not isinstance(cfg["brand"][k], str) or not re.fullmatch(r"[\w ,'\"-]*", cfg["brand"][k]):
            raise ConfigError(f"brand.{k} must be font names like \"Inter\" or \"IBM Plex Sans, sans-serif\" "
                              f"(letters, digits, spaces, commas, quotes and hyphens only)")
    for where in ("outputs", "video"):
        unknown = set(cfg[where]["cards"]) - set(DEFAULTS["outputs"]["cards"])
        if unknown:
            raise ConfigError(f"unknown cards in {where}.cards: {sorted(unknown)}")
    twice = sorted({c for c in cfg["video"]["cards"] if cfg["video"]["cards"].count(c) > 1})
    if twice:
        raise ConfigError(f"video.cards lists a card more than once: {twice}")
    seconds = cfg["video"]["seconds"]
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 1 <= seconds <= 600:
        raise ConfigError(f"video.seconds must be a number from 1 to 600, got {seconds!r}")


# ---------- helpers used by the collectors ----------

def is_never_read(path: str | Path) -> bool:
    name = Path(path).name.lower()
    return any(fnmatch.fnmatch(name, g) for g in HARD_LIMITS["never_read"])


def redactor(cfg: dict):
    pats = [re.compile(p) for p in DEFAULT_REDACT_PATTERNS + list(cfg["privacy"]["redact_patterns"])]
    counter = {"n": 0}

    def redact(text: str) -> str:
        for p in pats:
            text, n = p.subn("[redacted]", text)
            counter["n"] += n
        return text

    redact.count = counter  # type: ignore[attr-defined]
    return redact


def safe_console() -> None:
    """Never crash on print: a console that cannot show a character (cp1252 on Windows) gets a '?' instead."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (ValueError, OSError):
                pass


def expand(path: str) -> str:
    return os.path.abspath(os.path.expanduser(path))


def path_key(path: str | Path) -> str:
    """A folder path for comparing: ~ expanded, symlinks resolved, and on Windows case and slashes folded."""
    return os.path.normcase(os.path.realpath(os.path.expanduser(str(path))))
