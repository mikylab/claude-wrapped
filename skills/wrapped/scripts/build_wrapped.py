"""Build the Wrapped story page: one self-contained HTML file.

Every number on a card goes through Claims.show(), which records the facts.json path it came from. The claims are
embedded in the page so verify.py can re-check them.

Usage:
  python build_wrapped.py --config wrapped.toml --facts facts.json [--answers answers.json] --out wrapped.html
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfgmod  # noqa: E402
from claims import Claims  # noqa: E402

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
DISPLAY_STACK = '"Bahnschrift", "Avenir Next Condensed", "Roboto Condensed", "Arial Narrow", "Helvetica Neue", sans-serif'
BODY_STACK = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'

FIELD_OF = {  # which flat colour field each card sits on
    "intro": "primary", "total": "accent", "projects": "ink", "genres": "paper", "busiest_month": "paper",
    "glow_up": "primary", "quality": "accent", "claude": "ink", "collaborator": "paper", "biggest_hit": "accent",
    "tracklist": "primary", "persona": "ink", "summary": "paper",
    "clock": "primary", "streak": "ink", "instruments": "paper", "models": "primary", "tokens": "accent",
    "setup": "ink", "unreleased": "ink",
}
BANDED = {"genres", "models"}   # cards whose body is full-bleed bands
# the persona's time word comes from the same day-part fact as the clock card, so the two always agree
PERSONA_WHEN = {"early": "Early-bird", "day": "Nine-to-five", "evening": "Evening-shift", "night": "Night-owl"}
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
PERSONA_NOUN = {
    "SQL & Data": "Query Composer", "Python": "Pipeline Builder", "Tests": "Safety Netter", "Docs": "Explainer",
    "Web & UI": "Interface Maker", "CI & Config": "Systems Tuner", "Notebooks": "Explorer", "R": "Modeler",
    "Dashboards": "Chart Maker", "Other": "Generalist",
}
e = html.escape


# ---------- colour ----------

def _rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb) -> str:
    return "#" + "".join(f"{round(max(0, min(255, c))):02X}" for c in rgb)


def mix(a: str, b: str, t: float) -> str:
    return _hex(tuple(x + (y - x) * t for x, y in zip(_rgb(a), _rgb(b))))


def _lum(h: str) -> float:
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in _rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def palette(base: dict) -> dict:
    primary, accent, ink, paper = (base[k] for k in ("primary", "accent", "ink", "paper"))
    fields = {}
    for name, bg in base.items():
        fg = max((paper, ink), key=lambda c: contrast(bg, c))
        # highlight colour for display-size type: the brand colour that stands out most on this field,
        # else the other neutral, else the text colour
        brand = max((c for c in (accent, primary) if c != bg), key=lambda c: contrast(bg, c))
        other = ink if fg == paper else paper
        pop = brand if contrast(bg, brand) >= 3 else other if contrast(bg, other) >= 2.8 else fg
        fields[name] = {"bg": bg, "fg": fg, "pop": pop}
    return {"base": base, "fields": fields, "stage": mix(ink, "#000000", 0.45)}


# ---------- helpers ----------

def months_between(start: str, end: str) -> list[str]:
    a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    out, y, m = [], a.year, a.month
    while (y, m) <= (b.year, b.month):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def size_for(text: str, biggest: float = 58, budget: float = 150) -> str:
    return f"{min(biggest, budget / max(1, len(text))):.1f}"


LONG_TEXT = 280   # characters of free text past which a card may clip it, even at its smallest size


def prose_size(text: str, biggest: float, budget: float, smallest: float) -> str:
    """Font size (cqw) for a paragraph of free text. A paragraph's area grows with its length times the size squared,
    so the size falls with the square root of the length, between `smallest` and `biggest`."""
    return f"{max(smallest, min(biggest, budget / max(1, len(text)) ** 0.5)):.1f}"


def warn_if_long(K: Claims, path: str, text: str) -> None:
    if len(text) > LONG_TEXT:
        K.warnings.append(f"{path} in answers.json is {len(text)} characters and may be cut off on the {K.card} "
                          f"card; up to {LONG_TEXT} fits")


def css_fonts(value) -> str:
    """A font setting as quoted CSS family names. Commas separate families; each keeps only letters, digits, spaces
    and hyphens, so nothing in it can close the declaration, the rule or the <style> element."""
    families = []
    for part in str(value or "").split(","):
        name = " ".join("".join(ch for ch in part if ch.isalnum() or ch in " -").split())
        if name:
            families.append(f'"{name}"')
    return ", ".join(families)


def plural(n, one: str, many: str | None = None) -> str:
    return one if int(n) == 1 else (many or one + "s")


def window_label(K: Claims) -> str:
    s, t = dt.date.fromisoformat(K.get("window.start")), dt.date.fromisoformat(K.get("window.end"))
    if (s.month, s.day, t.month, t.day) == (1, 1, 12, 31) and s.year == t.year:
        return K.show("window.start", "year")
    return f'{K.show("window.start", "date_long")} to {K.show("window.end", "date_long")}'


# ---------- cards: each returns (html, None) or (None, reason skipped) ----------

def card_intro(K: Claims):
    words = K.show("person.name", "text").split() if K.has("person.name") else ["Your", "year"]
    longest = max(len(w) for w in words)
    poster = "<br>".join(e(w) for w in words)
    role = ", ".join(K.show(f"person.{k}", "text") for k in ("role", "team") if K.has(f"person.{k}"))
    label = window_label(K)
    if len(label) <= 4:   # a calendar year gets poster treatment; a custom range stays as a sentence
        when = f'<p class="say push">Wrapped</p><p class="mega" style="--size:{size_for(label, 46, 170)}">{label}</p>'
    else:
        when = f'<p class="say push">Wrapped<br>{label}</p>'
    return f'''<h1 class="poster pop" style="--size:{size_for("x" * longest, 34, 150)}">{poster}</h1>
{when}
<p class="fine" style="margin-top:3cqw">{e(role) + ". " if role else ""}A year of work, counted from git.</p>''', None


def card_total(K: Claims):
    if not K.has("git.totals.commits"):
        return None, "no commits by you in the window"
    n = K.show("git.totals.commits")
    raw = K.get("git.totals.commits")
    return f'''<p class="say">You made</p>
<p class="mega" style="--size:{size_for(n, 50)}">{n}</p>
<p class="say">{plural(raw, "commit")} this year.</p>
{year_matrix(K)}
<p class="fine" style="margin-top:4cqw">Each column is a month, each block a day; brighter means more commits.
{K.show("window.start", "date_long")} to {K.show("window.end", "date_long")}.
Counted across {K.show("git.repo_count")} {plural(K.get("git.repo_count"), "repo")},
{K.show("git.totals.active_days")} active {plural(K.get("git.totals.active_days"), "day")}.
Only commits you authored are counted.</p>''', None


def year_matrix(K: Claims) -> str:
    """The year as a block matrix: one column per month, one block per day, shaded by that day's commits."""
    import calendar
    by_day = K.get("git.totals.by_day", default={}) or {}
    top = max(by_day.values(), default=0)
    if not top:
        return ""
    cols = ""
    for ym in months_between(K.get("window.start"), K.get("window.end"))[-12:]:
        y, m = int(ym[:4]), int(ym[5:7])
        last = calendar.monthrange(y, m)[1]
        cells = ""
        for d in range(1, 32):
            if d > last:
                cells += '<i class="x"></i>'
                continue
            c = by_day.get(f"{ym}-{d:02d}", 0)
            level = 0 if not c else 1 + min(3, int(3 * (c / top) ** 0.5))
            cells += f'<i class="l{level}"></i>'
        cols += f'<div>{cells}<span>{e(_mon(ym))}</span></div>'
    return f'<div class="matrix" aria-hidden="true">{cols}</div>'


def fit(text: str, cap: float, budget: float) -> str:
    """Inline size for a one-line name: as big as the cap allows, smaller for long names."""
    return f"font-size:{min(cap, budget / max(1, len(text))):.1f}cqw"


def card_projects(K: Claims):
    repos = [(i, r) for i, r in enumerate(K.get("git.repos", default=[])) if r["mine"]["commits"]][:5]
    if not repos:
        return None, "no repos with your commits"
    top = repos[0][1]["mine"]["commits"]
    rows = "".join(f'''<li><span class="rank-no" data-ordinal>{rank}</span>
<span class="rank-name fit" style="{fit(r["label"], 15 if rank == 1 else 10.5, 128)}">{e(K.show(f"git.repos.{i}.label", "text"))}</span>
<span class="rank-count">{K.show(f"git.repos.{i}.mine.commits")}</span>
<span class="rank-bar" style="--share:{r["mine"]["commits"] / top:.3f}"></span></li>'''
                   for rank, (i, r) in enumerate(repos, 1))
    return f'''<p class="say">Your most played projects</p>
<ol class="ranks">{rows}</ol>
<p class="fine push">Ranked by commits you authored.</p>''', None


def band_stack(K: Claims, pal: dict, rows: list[tuple[str, str, str, float]]) -> str:
    """Full-bleed bands sized by share. Each row is (name path, name format, share path, weight)."""
    order = ["primary", "accent", "ink", "primary", "accent"]
    bands = ""
    for i, (name_path, name_fmt, share_path, weight) in enumerate(rows):
        f = pal["fields"][order[i % len(order)]]
        bands += f'''<div class="band" style="--grow:{max(1, round(weight * 1000))};--bg:{f["bg"]};--fg:{f["fg"]}">
<span class="band-name">{e(K.show(name_path, name_fmt))}</span>
<span class="band-share">{K.show(share_path, "pct")}</span></div>'''
    return f'<div class="band-stack">{bands}</div>'


def card_genres(K: Claims, pal: dict):
    areas = K.get("git.totals.areas", default=[])[:5]
    if not areas:
        return None, "no file areas recorded"
    stack = band_stack(K, pal, [(f"git.totals.areas.{i}.area", "text", f"git.totals.areas.{i}.share", a["share"])
                                for i, a in enumerate(areas)])
    return f'''<div class="bands-head"><p class="say">Your top genres</p>
<p class="fine" style="margin-top:2cqw">Share of your commits, by the kind of file each one mostly touched.</p></div>
{stack}''', None


def card_models(K: Claims, pal: dict):
    models = K.get("claude.models", default=[])[:4]
    if not models:
        return None, "Claude usage is off or no model was recorded"
    stack = band_stack(K, pal, [(f"claude.models.{i}.model", "model", f"claude.models.{i}.share", m["share"])
                                for i, m in enumerate(models)])
    return f'''<div class="bands-head"><p class="say">Your year by model</p>
<p class="fine" style="margin-top:2cqw">Share of Claude's replies to you, by the model that wrote them.</p></div>
{stack}''', None


def card_clock(K: Claims):
    if not K.has("git.totals.clock.parts"):
        return None, "no commits by you in the window"
    base = "git.totals.clock"
    top = f'{base}.parts.{K.get(base + ".top")}'
    label = K.show(top + ".label", "text")
    by_wd = K.get("git.totals.by_weekday", default={}) or {}
    peak = K.get(base + ".top_weekday.day")
    most = max(by_wd.values(), default=0) or 1
    bars = "".join(f'<div class="{"peak" if d == peak else ""}"><i style="--v:{by_wd.get(d, 0) / most:.3f}"></i>'
                   f'<span>{d[0]}</span></div>' for d in WEEKDAYS)
    hours = ", ".join(f'{p["key"]} is {K.show(f"{base}.parts.{i}.start", "hour12")} to '
                      f'{K.show(f"{base}.parts.{i}.end", "hour12")}'
                      for i, p in enumerate(K.get(base + ".parts")))
    return f'''<p class="say">Your clock says</p>
<h2 class="display pop" style="--size:{size_for("x" * max((len(w) for w in label.split()), default=1), 27, 150)};margin-top:4cqw">{"<br>".join(e(w) for w in label.split())}</h2>
<div class="months week" aria-hidden="true">{bars}</div>
<p class="say" style="margin-top:5cqw;font-size:5.4cqw"><span class="pop">{K.show(base + ".weekend_share", "pct")}</span> of your commits landed on a weekend.
Your busiest weekday was {e(K.show(base + ".top_weekday.day", "text"))}.</p>
<p class="fine" style="margin-top:4cqw">{K.show(top + ".share", "pct")} of your commits fall in the {e(K.get(top + ".key"))} hours:
more per hour than any other part of the day. Here {e(hours)}.</p>''', None


def card_streak(K: Claims):
    if not K.has("git.totals.longest_streak.days"):
        return None, "no commits by you in the window"
    days = K.get("git.totals.longest_streak.days")
    n = K.show("git.totals.longest_streak.days")
    when = (f'{K.show("git.totals.longest_streak.start", "date_short")} to '
            f'{K.show("git.totals.longest_streak.end", "date_short")}.' if days > 1
            else f'On {K.show("git.totals.longest_streak.start", "date_short")}.')
    sitting = note = ""
    if K.has("claude.longest_sitting.active_minutes"):
        length = K.show("claude.longest_sitting.active_minutes", "duration")
        sitting = (f'<p class="say" style="margin-top:12cqw;font-size:5.4cqw">Longest Claude Code sitting</p>'
                   f'<h2 class="display pop" style="--size:{size_for(length, 22, 110)};margin-top:3cqw">{length}</h2>')
        note = (f' A sitting is the active time in one session; pauses over '
                f'{K.show("claude.longest_sitting.gap_minutes")} min are not counted.')
    return f'''<p class="say">Your longest run</p>
<p class="mega" style="--size:{size_for(n, 50)}">{n}</p>
<p class="say">{plural(days, "day")} in a row with a commit.</p>
{sitting}
<p class="fine push">{when}{note}</p>''', None


def card_instruments(K: Claims):
    tools = K.get("claude.top_tools", default=[])[:5]
    if not tools:
        return None, "Claude usage is off or no tool was used"
    top = tools[0]["uses"] or 1
    rows = "".join(f'''<li><span class="rank-no" data-ordinal>{rank}</span>
<span class="rank-name fit" style="{fit(t["tool"], 15 if rank == 1 else 10.5, 128)}">{e(K.show(f"claude.top_tools.{i}.tool", "text"))}</span>
<span class="rank-count">{K.show(f"claude.top_tools.{i}.uses")}</span>
<span class="rank-bar" style="--share:{t["uses"] / top:.3f}"></span></li>'''
                   for rank, (i, t) in enumerate(enumerate(tools), 1))
    grouped = " MCP tools are added up per server." if any(t.get("mcp") for t in tools) else ""
    return f'''<p class="say">Your top instruments</p>
<ol class="ranks">{rows}</ol>
<p class="fine push">The tools Claude Code reached for most in your sessions, by number of calls.{grouped}
Tool names only; what went into them was never read.</p>''', None


def card_tokens(K: Claims):
    if not K.has("claude.tokens_human.count"):
        return None, "Claude usage is off or too few tokens to count"
    novels = K.get("claude.tokens_human.unit") == "novels"
    n = K.show("claude.tokens_human.count", "decimal1" if novels else "int")
    one = float(K.get("claude.tokens_human.count")) == 1
    what = ("novel&rsquo;s worth of words" if one else "novels&rsquo; worth of words") if novels else \
        ("page of words" if one else "pages of words")
    return f'''<p class="say">Claude wrote you</p>
<p class="mega" style="--size:{size_for(n, 50)}">{n}</p>
<p class="say">{what}.</p>
<p class="fine push">{K.show("claude.tokens.output_tokens", "compact")} output tokens, at about
{K.show("claude.tokens_human.tokens_per_novel")} tokens to a novel and {K.show("claude.tokens_human.tokens_per_page")} to a page.
A rough guide to scale, not a word count.</p>''', None


def card_unreleased(K: Claims):
    base = "git.loose_ends"
    if not K.has(base + ".repos"):
        if K.get("privacy_manifest.settings.loose_ends") is False:
            return None, "loose ends are switched off (privacy.loose_ends)"
        if K.get(base + ".repos") == 0:
            return None, "no repos were checked for loose ends"
        return None, "no loose-ends counts in the facts"
    kinds = [("unmerged_branches", "unmerged branch", "unmerged branches"),
             ("unpushed_commits", "unpushed commit", "unpushed commits"),
             ("uncommitted_files", "uncommitted file", "uncommitted files")]
    if not any(K.get(f"{base}.{k}") for k, _, _ in kinds):
        return None, "nothing unmerged, unpushed or uncommitted"
    cells = "".join(f'<div class="stat"><b>{K.show(f"{base}.{k}")}</b>'
                    f'<span>{plural(K.get(f"{base}.{k}"), one, many)}</span></div>' for k, one, many in kinds)
    return f'''<p class="say">Still in the vault</p>
<div class="stats single">{cells}</div>
<p class="fine push">Work that has not gone out yet, as your {K.show(base + ".repos")}
{plural(K.get(base + ".repos"), "repo")} stood when this was made. Counts only.</p>''', None


def card_setup(K: Claims):
    base = "claude.setup"
    kinds = [("skills", "skill"), ("agents", "agent"), ("commands", "command")]
    versions = K.has("claude.claude_code_versions.first")
    if not (any(K.get(f"{base}.{k}") for k, _ in kinds) or versions):
        return None, "Claude usage is off or no skills, agents or commands were found"
    cells = "".join(f'<div class="stat"><b>{K.show(f"{base}.{k}")}</b>'
                    f'<span>{plural(K.get(f"{base}.{k}", default=0), one)}</span></div>' for k, one in kinds
                    if K.get(f"{base}.{k}") is not None)
    journey = ""
    if versions:
        first = K.show("claude.claude_code_versions.first", "text")
        same = K.get("claude.claude_code_versions.first") == K.get("claude.claude_code_versions.last")
        to = "" if same else f' &rarr; <span class="pop">{e(K.show("claude.claude_code_versions.last", "text"))}</span>'
        journey = (f'<p class="say" style="margin-top:9cqw;font-size:5.4cqw">Claude Code<br>'
                   f'<span class="pop">{e(first)}</span>{to}</p>')
    return f'''<p class="say">Your rig</p>
<div class="stats single">{cells}</div>
{journey}
<p class="fine push">What you have set up for Claude Code{", and the versions you ran first and last" if versions and not same else ""}.
Counted from folder names; nothing is listed by name.</p>''', None


def card_busiest_month(K: Claims):
    if not K.has("git.totals.busiest_month.commits"):
        return None, "no monthly data"
    peak = K.get("git.totals.busiest_month.month")
    month = K.show("git.totals.busiest_month.month", "month_name")
    months = months_between(K.get("window.start"), K.get("window.end"))[-14:]
    top = K.get("git.totals.busiest_month.commits")
    bars = "".join(
        f'<div class="{"peak" if m == peak else ""}">'
        f'<i style="--v:{K.get(f"git.totals.by_month.{m}", default=0) / top:.3f}"></i>'
        f'<span>{e(_mon(m))}</span></div>'
        for m in months)
    return f'''<p class="say">Your loudest month was</p>
<h2 class="display pop" style="--size:{size_for(month, 30, 150)};margin-top:3cqw">{e(month)}</h2>
<p class="say" style="margin-top:3cqw">{K.show("git.totals.busiest_month.commits")} {plural(top, "commit")}.</p>
<div class="months" aria-hidden="true">{bars}</div>
<p class="fine push">Busiest single day: {K.show("git.totals.busiest_day.date", "date_short")},
with {K.show("git.totals.busiest_day.commits")} {plural(K.get("git.totals.busiest_day.commits"), "commit")}.
Longest streak: {K.show("git.totals.longest_streak_days")} {plural(K.get("git.totals.longest_streak_days"), "day")} in a row.</p>''', None


def _mon(ym: str) -> str:
    import calendar
    return calendar.month_abbr[int(ym[5:7])][:1]


def card_glow_up(K: Claims):
    if not (K.has("glow_up.before", "answers") and K.has("glow_up.after", "answers")):
        return None, "no before/after metric in your answers (add glow_up to answers.json)"
    after = K.show("glow_up.after", "text", "answers")
    return f'''<p class="say">Your glow-up</p>
<p class="fine" style="margin-top:2cqw">{e(K.show("glow_up.label", "text", "answers", default=""))}</p>
<div class="shift"><span class="display from">{e(K.show("glow_up.before", "text", "answers"))}</span>
<span class="display to" style="font-size:{size_for(after, 24, 130)}cqw">{e(after)}</span></div>
<p class="fine push">In your own words, not measured from git.</p>''', None


def card_quality(K: Claims):
    if not K.has("git.totals.commits_touching_tests"):
        return None, "none of your commits touched test files"
    n = K.show("git.totals.commits_touching_tests")
    filled = round(float(K.get("git.totals.test_commit_share")) * 100)
    dots = "".join(f'<i class="{"on" if i < filled else ""}"></i>' for i in range(100))
    return f'''<p class="say">You kept the safety net up</p>
<div class="hundred" aria-hidden="true">{dots}</div>
<p class="say" style="margin-top:6cqw"><span class="pop">{K.show("git.totals.test_commit_share", "pct")}</span> of your commits touched tests.</p>
<p class="fine push">{n} {plural(K.get("git.totals.commits_touching_tests"), "commit")} changed a test file.
Each block is one percent of your commits this year.</p>''', None


def card_claude(K: Claims):
    if not K.has("claude.sessions"):
        return None, "Claude usage is off or there were no sessions in the window"
    n = K.show("claude.sessions")
    lines = []
    if K.has("claude.top_tools.0.uses"):
        lines.append(f'Most used tool: {e(K.show("claude.top_tools.0.tool", "text"))}, '
                     f'{K.show("claude.top_tools.0.uses")} {plural(K.get("claude.top_tools.0.uses"), "time")}.')
    if K.has("git.totals.claude_assisted_commits"):
        c = K.get("git.totals.claude_assisted_commits")
        lines.append(f'{K.show("git.totals.claude_assisted_commits")} {plural(c, "commit")} co-written with Claude.')
    if K.get("claude.peak_hour") is not None:
        lines.append(f'Busiest around {K.show("claude.peak_hour", "hour12")}.')
    if K.has("claude.tokens.output_tokens"):
        lines.append(f'{K.show("claude.tokens.output_tokens", "compact")} tokens written back to you.')
    return f'''<p class="say">You and Claude</p>
<p class="mega" style="--size:{size_for(n)}">{n}</p>
<p class="say">Claude Code {plural(K.get("claude.sessions"), "session")}
on {K.show("claude.active_days")} {plural(K.get("claude.active_days"), "day")}.</p>
<p class="fine push">{"<br>".join(lines)}<br>Counted from session metadata only. No conversation text was read.</p>''', None


def card_collaborator(K: Claims):
    if not (K.has("git.top_collaborators.0.commits") and K.has("git.top_collaborators.0.name")):
        return None, "no collaborators (solo repos, or teammate names are hidden)"
    name = K.show("git.top_collaborators.0.name", "text")
    longest = max((len(w) for w in name.split()), default=1)
    c = K.get("git.top_collaborators.0.commits")
    others = K.get("git.top_collaborators", default=[])[1:4]
    also = ""
    if others:
        rows = "".join(
            f'<li><span>{e(K.show(f"git.top_collaborators.{i}.name", "text"))}</span>'
            f'<span class="track-len">{K.show(f"git.top_collaborators.{i}.commits")}</span></li>'
            for i in range(1, 1 + len(others)))
        also = f'<p class="say" style="margin-top:14cqw;font-size:5.4cqw">Also in the room</p><ul class="tracks also">{rows}</ul>'
    return f'''<p class="say">Your top collaborator</p>
<h2 class="display pop" style="--size:{size_for("x" * longest, 30, 150)};margin-top:5cqw">{"<br>".join(e(w) for w in name.split())}</h2>
{also}
<p class="fine push">{K.show("git.top_collaborators.0.commits")} {plural(c, "commit")} in the repos you worked in,
including any you co-authored. Their work is counted separately from yours.</p>''', None


def card_biggest_hit(K: Claims):
    if not K.has("biggest_hit.title", "answers"):
        return None, "no headline launch in your answers (add biggest_hit to answers.json)"
    title = K.show("biggest_hit.title", "text", "answers")
    longest = max((len(w) for w in title.split()), default=1)
    detail = K.show("biggest_hit.detail", "text", "answers", default="")
    warn_if_long(K, "biggest_hit.detail", detail)
    return f'''<p class="say">Your biggest hit</p>
<h2 class="display pop" style="--size:{size_for("x" * longest, 26, 150)};margin-top:5cqw">{e(title)}</h2>
<p class="say push" style="font-size:{prose_size(detail, 5.4, 54, 3.2)}cqw">{e(detail)}</p>
<p class="fine" style="margin-top:3cqw">In your own words.</p>''', None


def card_tracklist(K: Claims):
    if not K.has("git.totals.commits"):
        return None, "no monthly data"
    months = months_between(K.get("window.start"), K.get("window.end"))[-12:]
    peak = K.get("git.totals.busiest_month.month")
    rows = "".join(f'''<li class="{"peak" if m == peak else ""}"><span class="track-n" data-ordinal>{i}</span>
<span>{e(_month_name(m))}</span>
<span class="track-len">{K.show(f"git.totals.by_month.{m}", default=0)}</span></li>'''
                   for i, m in enumerate(months, 1))
    return f'''<p class="say">The tracklist</p>
<p class="fine" style="margin-top:2cqw">Your commits, month by month.</p>
<ol class="tracks">{rows}</ol>''', None


def _month_name(ym: str) -> str:
    import calendar
    return calendar.month_name[int(ym[5:7])]


def hours_chart(K: Claims, peak: int) -> str:
    """24 bars, midnight to midnight, from the person's commits by hour."""
    by_hour = K.get("git.totals.by_hour", default={}) or {}
    top = max(by_hour.values(), default=0)
    if not top:
        return '<div class="push"></div>'
    ticks = {0: "12a", 6: "6a", 12: "12p", 18: "6p"}
    bars = "".join(
        f'<div class="{"peak" if h == peak else ""}"><i style="--v:{by_hour.get(str(h), 0) / top:.3f}"></i>'
        f'<span data-ordinal>{ticks.get(h, "")}</span></div>' for h in range(24))
    return f'<div class="months hours" aria-hidden="true">{bars}</div>'


def card_persona(K: Claims):
    if not (K.has("git.totals.areas.0.area") and K.has("git.totals.clock.parts")):
        return None, "not enough data for a persona"
    hour = int(K.get("git.totals.peak_hour"))
    part = f'git.totals.clock.parts.{K.get("git.totals.clock.top")}'
    when = PERSONA_WHEN[K.get(part + ".key")]
    noun = PERSONA_NOUN.get(K.get("git.totals.areas.0.area"), "Generalist")
    quote = ""
    if K.has("principle", "answers"):
        principle = K.show("principle", "text", "answers")
        warn_if_long(K, "principle", principle)
        quote = (f'<p class="quote" style="font-size:{prose_size(principle, 6.2, 59, 3.4)}cqw">'
                 f'&ldquo;{e(principle)}&rdquo;</p>')
    return f'''<p class="say">Your data persona</p>
<h2 class="display pop" style="--size:{size_for("x" * max(len(w) for w in (when + " " + noun).split()), 25, 150)};margin-top:5cqw">{e(when)}<br>{"<br>".join(e(w) for w in noun.split())}</h2>
{quote}
{hours_chart(K, hour)}
<p class="fine" style="margin-top:4cqw">Your day, hour by hour. Your commits are thickest from {K.show(part + ".start", "hour12")} to {K.show(part + ".end", "hour12")},
and {K.show("git.totals.areas.0.share", "pct")} of them are mostly {e(K.show("git.totals.areas.0.area", "text"))}.
{"The quote is a principle you gave." if quote else ""}</p>''', None


def card_summary(K: Claims):
    if not K.has("git.totals.commits"):
        return None, "no commits by you in the window"
    cells = [
        (K.show("git.totals.commits"), plural(K.get("git.totals.commits"), "commit")),
        (K.show("git.repo_count"), plural(K.get("git.repo_count"), "repo")),
        (K.show("git.totals.active_days"), "active " + plural(K.get("git.totals.active_days"), "day")),
        (K.show("git.totals.longest_streak_days"), "day streak"),
    ]
    if K.has("claude.sessions"):
        cells.append((K.show("claude.sessions"), "Claude Code " + plural(K.get("claude.sessions"), "session")))
    if K.has("git.totals.commits_touching_tests"):
        cells.append((K.show("git.totals.commits_touching_tests"),
                      plural(K.get("git.totals.commits_touching_tests"), "commit") + " touching tests"))
    if K.has("git.totals.claude_assisted_commits"):
        cells.append((K.show("git.totals.claude_assisted_commits"),
                      plural(K.get("git.totals.claude_assisted_commits"), "commit") + " co-written with Claude"))
    grid = "".join(f'<div class="stat"><b>{v}</b><span>{e(label)}</span></div>' for v, label in cells)
    top = ""
    if K.has("git.repos.0.mine.commits"):
        top = (f'<div class="stat wide"><b class="fit" style="{fit(K.get("git.repos.0.label"), 13, 172)}">'
               f'{e(K.show("git.repos.0.label", "text"))}</b>'
               f'<span>most played project</span></div>')
    title = f'{e(K.show("person.name", "text"))}, wrapped' if K.has("person.name") else "Your year, wrapped"
    return f'''<p class="say">{title}</p>
<div class="stats">{top}{grid}</div>
<p class="fine push">{window_label(K)}. Your commits only.</p>''', None


CARDS = {
    "intro": card_intro, "total": card_total, "projects": card_projects, "genres": card_genres,
    "busiest_month": card_busiest_month, "glow_up": card_glow_up, "quality": card_quality, "claude": card_claude,
    "collaborator": card_collaborator, "biggest_hit": card_biggest_hit, "tracklist": card_tracklist,
    "persona": card_persona, "summary": card_summary,
    "clock": card_clock, "streak": card_streak, "instruments": card_instruments, "models": card_models,
    "tokens": card_tokens, "unreleased": card_unreleased, "setup": card_setup,
}
TITLES = {
    "intro": "Intro", "total": "Total commits", "projects": "Top projects", "genres": "Top genres",
    "busiest_month": "Busiest month", "glow_up": "Glow-up", "quality": "Testing", "claude": "You and Claude",
    "collaborator": "Top collaborator", "biggest_hit": "Biggest hit", "tracklist": "Tracklist",
    "persona": "Persona", "summary": "Summary",
    "clock": "Your clock", "streak": "Longest streak", "instruments": "Top tools", "models": "Models",
    "tokens": "Tokens", "unreleased": "Unreleased work", "setup": "Your setup",
}


def build(cfg: dict, facts: dict, answers: dict) -> tuple[str, list[dict]]:
    K = Claims(facts, answers)
    pal = palette(cfgmod.brand_colors(cfg))
    sections, report = [], []
    for key in cfg["outputs"]["cards"]:
        K.card = key
        before, warned = len(K.items), len(K.warnings)
        body, reason = CARDS[key](K, pal) if key in BANDED else CARDS[key](K)
        if body is None:
            del K.items[before:]
            del K.warnings[warned:]
            report.append({"card": key, "built": False, "reason": reason})
            continue
        warnings = K.warnings[warned:]
        for w in warnings:      # printed here so every caller (run.py, this script) shows it
            print(f"warning:  {w}")
        f = pal["fields"][FIELD_OF[key]]
        cls = "card bands" if key in BANDED else "card"
        sections.append(
            f'<section class="{cls}" data-card="{key}" aria-label="{e(TITLES[key])}" '
            f'style="--bg:{f["bg"]};--fg:{f["fg"]};--pop:{f["pop"]};--chrome-on:{f["fg"]}">'
            f'<div class="card-body">{body}</div></section>')
        report.append({"card": key, "built": True, **({"warnings": warnings} if warnings else {})})

    name = str(facts.get("person", {}).get("name") or "").strip() or "Your year"
    # "<" escaped so no claim text can close the script tag; built here because Python 3.11 allows no backslash
    # inside an f-string's braces
    claims_json = json.dumps(K.items).replace("<", "\\u003c")
    font = css_fonts(cfg["brand"]["font"])
    display = css_fonts(cfg["brand"].get("display_font"))
    css = (TEMPLATES / "wrapped.css").read_text(encoding="utf-8")
    js = (TEMPLATES / "wrapped.js").read_text(encoding="utf-8")
    built = [r for r in report if r["built"]]
    bars = "".join(f'<button type="button" aria-label="Go to card {i}: {e(TITLES[r["card"]])}"></button>'
                   for i, r in enumerate(built, 1))
    b = pal["base"]
    page = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(name)} Wrapped</title>
<style>
:root {{
  --primary: {b["primary"]}; --accent: {b["accent"]}; --ink: {b["ink"]}; --paper: {b["paper"]};
  --stage: {pal["stage"]}; --chrome: {b["paper"]};
  --font-body: {font + ", " if font else ""}{BODY_STACK};
  --font-display: {display + ", " if display else ""}{DISPLAY_STACK};
}}
{css}
</style>
</head>
<body>
<nav class="progress" aria-label="Cards">{bars}</nav>
<main class="deck" tabindex="0" aria-label="Wrapped story, {len(built)} cards">
{"".join(sections)}
</main>
<div class="nav"><button type="button">Back</button><output aria-live="polite"></output><button type="button">Next</button></div>
<script type="application/json" id="wrapped-claims">{claims_json}</script>
<script>
{js}
</script>
</body>
</html>
'''
    return page, report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="wrapped.toml")
    ap.add_argument("--facts", default="facts.json")
    ap.add_argument("--answers", default="answers.json")
    ap.add_argument("--out", default="wrapped.html")
    a = ap.parse_args(argv)
    cfg = cfgmod.load(a.config)
    facts = json.loads(Path(a.facts).read_text(encoding="utf-8"))
    answers = json.loads(Path(a.answers).read_text(encoding="utf-8")) if Path(a.answers).is_file() else {}
    page, report = build(cfg, facts, answers)
    Path(a.out).write_text(page, encoding="utf-8")
    for r in report:
        print(f'  {"built  " if r["built"] else "skipped"} {r["card"]}' + ("" if r["built"] else f': {r["reason"]}'))
    print(f"wrote {a.out} ({sum(r['built'] for r in report)} cards)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
