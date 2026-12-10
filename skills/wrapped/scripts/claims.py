"""Shared by build_wrapped.py and verify.py: how a fact becomes text on a card.

A claim is {"card", "source" ("facts" | "answers"), "path", "fmt", "shown"}. The builder can only put a number on a
card through Claims.show(), so every number has a path; the verifier re-resolves each path and re-formats it.
"""
from __future__ import annotations

import calendar
import datetime as dt
import math
import re

MISSING = object()


def resolve(data, path: str, default=MISSING):
    cur = data
    for part in path.split("."):
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                cur = MISSING
        elif isinstance(cur, dict):
            cur = cur.get(part, MISSING)
        else:
            cur = MISSING
        if cur is MISSING:
            if default is MISSING:
                raise KeyError(path)
            return default
    return cur


def _hour12(h) -> str:
    h = int(h)
    return f"{h % 12 or 12} {'am' if h < 12 else 'pm'}"


def _compact(n) -> str:
    n = int(n)
    for div, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if n >= div:
            return f"{n / div:.1f}".rstrip("0").rstrip(".") + suffix
    return str(n)


def _date(s) -> dt.date:
    return dt.date.fromisoformat(str(s))


def _clock(hhmm) -> str:
    """"02:47" -> "2:47 am", "13:37" -> "1:37 pm", "00:01" -> "12:01 am"."""
    h, m = (int(x) for x in str(hhmm).split(":"))
    return f"{h % 12 or 12}:{m:02d} {'am' if h < 12 else 'pm'}"


def _duration(minutes) -> str:
    h, m = divmod(int(minutes), 60)
    return " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m or not h else "") if x)


def _model(model_id) -> str:
    """A model ID tidied mechanically: the vendor prefix and a trailing date are dropped, nothing is invented."""
    return re.sub(r"-\d{8}$", "", re.sub(r"^claude-", "", str(model_id)))


def peak_week(by_week: dict) -> str:
    """The Monday of the week with the most commits (a tie goes to the earlier week), from {monday: commits}."""
    best = None
    for monday in sorted(by_week):
        if best is None or by_week[monday] > by_week[best]:
            best = monday
    if best is None:
        raise ValueError("no weeks")
    return best


def _pct(v: float) -> str:
    """A share as a whole percent, except that a little is never 0% and nearly all is never 100%: "1 commit
    touched tests" next to "0% of your commits" reads as a contradiction. Words, not "<1%": the value goes into
    HTML as it is."""
    n = round(v * 100)
    if n == 0 and v > 0:
        return "under 1%"
    if n == 100 and v < 1:
        return "over 99%"
    return f"{n}%"


FORMATTERS = {
    "duration": _duration,
    "model": _model,
    "decimal1": lambda v: f"{float(v):.1f}".removesuffix(".0"),
    "int": lambda v: f"{int(v):,}",
    "pct": lambda v: _pct(float(v)),
    # rounded down, for a share under a cut-off: 49.7% must not print as the 50% it falls short of
    "pct_down": lambda v: f"{math.floor(round(float(v) * 100, 6))}%",
    "hour12": _hour12,
    "compact": _compact,
    "text": lambda v: str(v),
    "month_name": lambda v: calendar.month_name[int(str(v)[5:7])],
    "month_short": lambda v: calendar.month_abbr[int(str(v)[5:7])],
    "date_short": lambda v: f"{calendar.month_abbr[_date(v).month]} {_date(v).day}",
    "date_long": lambda v: f"{calendar.month_abbr[_date(v).month]} {_date(v).day}, {_date(v).year}",
    "year": lambda v: str(_date(v).year),
    "year_short": lambda v: f"{_date(v).year % 100:02d}",
    "clock": _clock,
    "binary": lambda v: format(int(v), "b"),
    # the busiest week's Monday as "Mar 16", from the whole {monday: commits} map, so the label's date is checked
    "peak_week": lambda v: f"{calendar.month_abbr[_date(peak_week(v)).month]} {_date(peak_week(v)).day}",
}


# The only places a card may show a stand-in for an absent value, and the only stand-in each may use. The verifier
# takes a claim's default from this table, never from the page, so a page cannot back a number with its own default.
DEFAULTS = [
    (re.compile(r"glow_up\.label"), "answers", ""),
    (re.compile(r"biggest_hit\.detail"), "answers", ""),
    (re.compile(r"git\.totals\.by_month\.\d{4}-\d{2}"), "facts", 0),   # a month in the window with no commits
]


def allowed_default(source: str, path: str):
    """The builder's default for this path, or MISSING if a default is not allowed there."""
    for pattern, src, value in DEFAULTS:
        if src == source and pattern.fullmatch(path):
            return value
    return MISSING


def _same(a, b) -> bool:
    return type(a) is type(b) and a == b


class Claims:
    def __init__(self, facts: dict, answers: dict):
        self.data = {"facts": facts, "answers": answers}
        self.items: list[dict] = []
        self.warnings: list[str] = []
        self.card = ""

    def has(self, path: str, source: str = "facts") -> bool:
        """Something to show: not absent, empty, zero, or text that is only whitespace."""
        v = resolve(self.data[source], path, None)
        return v not in (None, "", [], {}, 0) and not (isinstance(v, str) and not v.strip())

    def get(self, path: str, source: str = "facts", default=None):
        return resolve(self.data[source], path, default)

    def show(self, path: str, fmt: str = "int", source: str = "facts", default=MISSING) -> str:
        """Format the value at `path` and record that this card displays it."""
        if default is not MISSING and not _same(default, allowed_default(source, path)):
            raise ValueError(f"no default is allowed for {source}:{path} (see claims.DEFAULTS)")
        value = resolve(self.data[source], path, default)
        shown = FORMATTERS[fmt](value)
        item = {"card": self.card, "source": source, "path": path, "fmt": fmt, "shown": shown}
        if default is not MISSING:
            item["default"] = default
        self.items.append(item)
        return shown
