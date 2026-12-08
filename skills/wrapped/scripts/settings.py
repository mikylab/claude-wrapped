"""Change one /wrapped setting, or show the settings and the commands, with no conversation.

Usage:
  python settings.py [--out-dir ~/wrapped/2026] show
  python settings.py [--out-dir ~/wrapped/2026] set <name> <value>
  python settings.py [--out-dir ~/wrapped/2026] set strict|standard      (short for: set preset ...)

Names: preset, theme, open, card-images, paper, video-seconds, music. Everything else is edited in wrapped.toml.

Reads only <out>/wrapped.toml and your defaults in <claude-home>/wrapped/config.toml. If wrapped.toml isn't there
it is written with detected defaults first, as run.py does. Never reads git history or Claude Code usage.
`set` rewrites the one line it needs and keeps every other line, comment and line ending exactly as it was.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import autoconfig  # noqa: E402
import config as cfgmod  # noqa: E402

# friendly name -> (section, key, allowed): a tuple of choices, bool, or float (a number from 1 to 600)
SETTINGS: dict[str, tuple[str, str, object]] = {
    "preset": ("privacy", "preset", tuple(cfgmod.PRESETS)),
    "theme": ("brand", "theme", tuple(cfgmod.PALETTES)),
    "open": ("outputs", "open", bool),
    "card-images": ("outputs", "card_images", bool),
    "paper": ("review", "paper", ("Letter", "A4")),
    "video-seconds": ("video", "seconds", float),
    "music": ("video", "music", bool),
}
ON, OFF = {"on", "true", "yes"}, {"off", "false", "no"}

HEADER = re.compile(r"^\s*\[\s*([A-Za-z0-9_-]+)\s*\]\s*(?:#.*)?$")
TABLE_ARRAY = re.compile(r"^\s*\[\[")
VALUE = r'("(?:[^"\\]|\\.)*"|\'[^\']*\'|[^\s#]+)'


class SettingError(ValueError):
    """A wrong name or value; the message is one line for the person."""


def allowed_text(allowed) -> str:
    if allowed is bool:
        return "on | off"
    if allowed is float:
        return "1 to 600"
    return " | ".join(allowed)


def parse_value(name: str, raw: str):
    allowed = SETTINGS[name][2]
    if allowed is bool:
        if raw.lower() in ON | OFF:
            return raw.lower() in ON
    elif allowed is float:
        try:
            v = float(raw)
        except ValueError:
            v = math.nan
        if math.isfinite(v) and 1 <= v <= 600:
            return int(v) if v.is_integer() else v
        raise SettingError(f"settings: {name} must be a number from 1 to 600, got {raw!r}")
    else:
        if name == "theme":
            raw = cfgmod.THEME_ALIASES.get(raw.lower(), raw)     # old names still work, and are written as the new one
        for choice in allowed:
            if raw.lower() == choice.lower():
                return choice
    raise SettingError(f"settings: {name} must be {allowed_text(allowed)}, got {raw!r}")


def toml_literal(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    return json.dumps(v)


def shown(v) -> str:
    if isinstance(v, bool):
        return "on" if v else "off"
    if isinstance(v, float):
        return f"{v:g}"
    return "(unset)" if v is None else str(v)


def _replaced(line: str, prefix: str, rest: str, literal: str) -> str:
    """`line` as `prefix + literal`, keeping its trailing comment in the same column and its line ending."""
    content = line.rstrip("\r\n")
    ending = line[len(content):]
    new = prefix + literal
    comment = rest.lstrip()
    if comment.startswith("#"):
        column = len(content) - len(comment)
        new += " " * max(1, column - len(new)) + comment
    else:
        new += rest
    return new + ending


def set_in_text(text: str, section: str, key: str, literal: str) -> str:
    """`text` with `key = literal` in [section]: the line replaced if it's there (its comment kept in the same
    column), else added under the section header, else a new section appended. Line endings are kept."""
    bom = "﻿" if text.startswith("﻿") else ""
    body = text[len(bom):]
    eol = "\r\n" if "\r\n" in body else "\n"
    lines = body.splitlines(keepends=True)
    key_line = re.compile(rf"^(\s*{re.escape(key)}\s*=\s*){VALUE}(.*)$")
    # a commented-out line such as `# preset = "standard"`, used when the section has no live line for the key
    commented = re.compile(rf"^(\s*)#\s*({re.escape(key)}\s*=\s*){VALUE}(.*)$")
    current, header_at, commented_at = None, None, None
    for i, line in enumerate(lines):
        content = line.rstrip("\r\n")
        m = HEADER.match(content)
        if m:
            current = m.group(1)
            if current == section and header_at is None:
                header_at = i
            continue
        if TABLE_ARRAY.match(content):
            current = None
            continue
        if current != section:
            continue
        m = key_line.match(content)
        if m:
            lines[i] = _replaced(line, m.group(1), m.group(3), literal)
            return bom + "".join(lines)
        m = commented.match(content)
        if m and commented_at is None:
            commented_at = (i, m.group(1) + m.group(2), m.group(4))
    if commented_at is not None:
        i, prefix, rest = commented_at
        lines[i] = _replaced(lines[i], prefix, rest, literal)
        return bom + "".join(lines)
    added = f"{key} = {literal}{eol}"
    if header_at is not None:
        if not lines[header_at].endswith(("\n", "\r")):
            lines[header_at] += eol
        lines.insert(header_at + 1, added)
        return bom + "".join(lines)
    if body and not body.endswith(("\n", "\r")):
        body += eol
    return bom + body + f"{eol}[{section}]{eol}" + added


def load(target: Path, home: Path) -> dict:
    return cfgmod.load(target, user_config=home / "wrapped" / "config.toml")


def one_line(exc: Exception) -> str:
    return (str(exc).strip().splitlines() or [type(exc).__name__])[0]


def do_set(target: Path, home: Path, name: str, value) -> int:
    section, key, _ = SETTINGS[name]
    where = f"{section}.{key}"
    try:
        raw = target.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"settings: could not read {target.as_posix()}: {one_line(exc)}")
        return 1
    try:
        old = load(target, home)[section].get(key)
    except (cfgmod.ConfigError, tomllib.TOMLDecodeError):
        old = None
    if old is not None and old == value and isinstance(old, bool) == isinstance(value, bool):
        print(f"{where}: already {shown(value)}  ({target.as_posix()})")
        return 0
    new_text = set_in_text(text, section, key, toml_literal(value))
    try:
        target.write_bytes(new_text.encode("utf-8"))
        cfg = load(target, home)
    except (cfgmod.ConfigError, tomllib.TOMLDecodeError, OSError) as exc:
        target.write_bytes(raw)
        print(f"settings: not changed, wrapped.toml would not load with {where} = {toml_literal(value)}: "
              f"{one_line(exc)}")
        return 1
    print(f"{where}: {shown(old)} -> {shown(cfg[section][key])}  ({target.as_posix()})")
    if name == "preset":
        expected = cfgmod.deep_merge(cfgmod.DEFAULTS, cfgmod.PRESETS[value])["privacy"]
        kept = [k for k in ("claude_usage", "repo_names", "teammates") if cfg["privacy"][k] != expected[k]]
        if kept:
            print(f"note: privacy.{', privacy.'.join(kept)} also set in wrapped.toml or your defaults, and wins "
                  f"over the preset")
    print("Type /wrapped to rebuild with it.")
    return 0


def describe_privacy(p: dict) -> str:
    teammates = {"full": "teammates shown", "first": "teammates by first name", "initials": "teammates as initials",
                 "hidden": "teammates hidden"}[p["teammates"]]
    return ", ".join(["real repo names" if p["repo_names"] == "real" else "repo names as aliases", teammates,
                      "Claude usage as metadata only" if p["claude_usage"] else "Claude usage off"])


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def commands(target: Path) -> list[str]:
    rows = [f"      {n:<15} {allowed_text(SETTINGS[n][2])}" for n in SETTINGS]
    rows[0] += "   (or just: /wrapped configure strict)"
    return ["", "Commands",
            "  /wrapped                            build it, no questions",
            "  /wrapped configure                  change settings in a short conversation",
            "  /wrapped configure <name> <value>   change one setting now, without building:",
            *rows,
            "  /wrapped check                      show what would be read, build nothing",
            "  /wrapped video                      make the video (needs Playwright and ffmpeg)",
            "  /wrapped help                       this list",
            f"Everything else (repos, identities, window, cards, colours): edit {target.as_posix()}",
            "  (every option is described in config.example.toml in the plugin folder)"]


def do_show(target: Path, home: Path) -> int:
    row = "{:<15}{}".format
    try:
        cfg = load(target, home)
    except (cfgmod.ConfigError, tomllib.TOMLDecodeError, OSError) as exc:
        print(row("settings:", target.as_posix()))
        print(f"problem:       {one_line(exc)} (fix it in wrapped.toml, or run /wrapped configure)")
        print("\n".join(commands(target)))
        return 1
    skip = {cfgmod.path_key(r) for r in cfg["repos"]["exclude"]}
    repos = [r for r in cfg["repos"]["include"] if cfgmod.path_key(r) not in skip]
    ident = cfg["identity"]
    p = cfg["privacy"]
    print("\n".join([
        row("settings:", target.as_posix()),
        row("window:", f"{cfg['window']['start']} to {cfg['window']['end']}"),
        row("repos:", len(repos)),
        row("identities:", f"{plural(len(ident['names']), 'name')}, {plural(len(ident['emails']), 'email')}"),
        row("preset:", f"{p['preset']} ({describe_privacy(p)})"),
        row("theme:", cfg["brand"]["theme"]),
        row("open:", f"{shown(cfg['outputs']['open'])} (open the page after a build)"),
        row("card-images:", shown(cfg["outputs"]["card_images"])),
        row("paper:", cfg["review"]["paper"]),
        row("video-seconds:", shown(cfg["video"]["seconds"])),
        row("music:", shown(cfg["video"]["music"])),
        *commands(target),
    ]))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--claude-home", default=str(Path.home() / ".claude"))
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("show", help="print the settings and the commands")
    s = sub.add_parser("set", help="change one setting")
    s.add_argument("name")
    s.add_argument("value", nargs="?")
    a = ap.parse_args(argv)
    cfgmod.safe_console()

    value = None
    if a.command == "set":
        name, raw = a.name.lower(), a.value
        if raw is None and name in cfgmod.PRESETS:
            name, raw = "preset", name
        if name not in SETTINGS:
            print(f"settings: can't set {a.name!r} here; the names are {', '.join(SETTINGS)} "
                  f"(everything else is edited in wrapped.toml)")
            return 2
        if raw is None:
            print(f"settings: give a value too, e.g. set {name} {allowed_text(SETTINGS[name][2]).split(' ')[0]}")
            return 2
        try:
            value = parse_value(name, raw)
        except SettingError as exc:
            print(exc)
            return 2

    home = Path(cfgmod.expand(a.claude_home))
    out = Path(cfgmod.expand(a.out_dir)) if a.out_dir else autoconfig.default_out_dir()
    try:
        target, wrote = autoconfig.ensure_settings(out, home)
    except OSError as exc:
        print(f"settings: could not write {(out / 'wrapped.toml').as_posix()}: {one_line(exc)}")
        return 1
    if wrote:
        print(f"settings: wrote {target.as_posix()} with detected defaults")
    return do_set(target, home, name, value) if a.command == "set" else do_show(target, home)


if __name__ == "__main__":
    sys.exit(main())
