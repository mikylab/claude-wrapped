"""Nerd-out facts: small, true, playful facts picked from collected aggregates, rarest first.

choose(git, claude) returns every fact that fired as {"id", "tier", "rarity", "values"}; a fact whose line has a
second wording also carries "template", the FACTS key of that wording (template(entry) looks it up). Every number
or date a fact shows, constants from its rule included, is in its "values", so a card shows it through
Claims.show(f"nerd.{i}.values.{key}", fmt) and the verifier checks it. Templates hold no digits of their own.

Facts never name a repo, a teammate or a branch. Claude facts (CLAUDE_FACTS) fire only when Claude usage is on.
"""
from __future__ import annotations

import datetime as dt

RARITY = {"legendary": 100, "rare": 70, "uncommon": 40, "common": 10}

# Thresholds (the spec's table; tune here)
MIN_COMMITS_FOR_SHARES = 20           # surgical, minute_mode and cowritten say nothing about a handful of commits
FRIDAY_CUTOFF_HOUR = 16
FRIDAY_MIN_COMMITS = 5
FASTEST_PAIR_MAX_SECONDS = 30
LONGEST_BREAK_MIN_DAYS = 14
BUSIEST_DAY_MIN_RATIO = 3
TEN_X_MIN_RATIO = 10
MONTHS_IN_YEAR = 12
TOKENS_NOVELS_MIN = 1_000_000
TOP_TOOL_MIN_USES = 500
PROGRAMMERS_DAY = 256
FRIDAY_THE = 13
PI = 3.14159
PI_TIME = "13:59"
LUNCH_MIN_COMMITS = 10
BIGGEST_COMMIT_MIN_FILES = 50
SURGICAL_MIN_SHARE = 0.5
NO_DOCS_MIN_COMMITS = 50
LONGEST_SITTING_MIN_MINUTES = 120     # active minutes, as the streak card's longest sitting counts them
VERSIONS_MIN = 8
COWRITTEN_MIN_SHARE = 0.2
OPUS_MIN_SHARE = 0.5
MINUTE_MODE_FROM = 50                 # minutes 50-59
MINUTE_MODE_MIN_FACTOR = 1.5          # times an even share (1/60)
HOURS_IN_DAY = 24
CLOCK_COMPLETE_MIN_HOURS = 20
DAYS_IN_WEEK = 7
RUBBER_DUCK_MIN_SESSIONS = 50
SPLIT_PEAK_MIN_HOURS = 3
GREEN_SQUARES_MIN_DAYS = 7
REPO_HOPPER_MIN_REPOS = 4
MODELS_SHOPPER_MIN = 5

# Well-known lengths for the longest Claude sitting, in minutes; the longest one strictly under the sitting wins.
# Labels stay short: the fact's line sits beside its value on the cover.
LENGTHS = [("Titanic", 194), ("a transatlantic flight", 480), ("the extended LOTR trilogy", 682)]

HOLIDAYS = {"new_year": "New Year's Day", "christmas": "Christmas Day", "new_years_eve": "New Year's Eve"}
LEET_QUIPS = {"13:37": "Leet o'clock.", "12:34": "One, two, three, four.", "11:11": "Make a wish."}

# id -> (tier, (value key, value format), line template). Keys with a dot are second wordings of the fact before
# the dot. The order here is the tie-break within a tier (the spec's table order; the two "low priority" facts,
# cowritten and opus_share, go last among the commons, and binary is always last).
FACTS: dict[str, tuple[str, tuple[str, str], str]] = {
    "hex_word": ("legendary", ("word", "text"), "One of your commit IDs starts with {word:text}."),
    "leet": ("rare", ("time", "text"), "You committed at exactly {time:clock}. {quip:text}"),
    "latest_night": ("uncommon", ("time", "clock"), "Your latest-night commit, on {date:date_short}."),
    "pi_day": ("uncommon", ("date", "date_short"), "You committed on Pi Day."),
    "pi_day.time": ("legendary", ("date", "date_short"), "You committed on Pi Day at {time:clock}. {pi:text}."),
    "holiday": ("uncommon", ("date", "date_short"), "You committed on {name:text}."),
    "friday_after_4": ("uncommon", ("n", "int"), "commits on Friday afternoons after {cutoff:hour12}. Brave."),
    "fastest_pair": ("common", ("seconds", "int"), "seconds between your two fastest back-to-back commits."),
    "fastest_pair.one": ("common", ("seconds", "int"), "second between your two fastest back-to-back commits."),
    "longest_break": ("common", ("days", "int"), "days: your longest break. Back on {back_on:date_short}."),
    "busiest_day": ("common", ("n", "int"), "commits on {date:date_short}. Your busiest day."),
    "busiest_day.month": ("common", ("n", "int"),
                          "commits on {date:date_short}. More than all of {month:month_name}."),
    "every_month": ("uncommon", ("months", "int"), "of {total:int} months. You committed in every month of the year."),
    "tokens_novels": ("uncommon", ("novels", "decimal1"),
                      "novels' worth of text: what your {tokens:compact} output tokens add up to."),
    "bash_runs": ("common", ("uses", "int"), "times you ran {tool:text} through Claude."),
    "programmers_day": ("rare", ("date", "date_short"),
                        "You committed on Programmer's Day, day {day:int} of the year."),
    "may_4th": ("uncommon", ("date", "date_short"), "You committed on Star Wars Day."),
    "friday_13th": ("uncommon", ("date", "date_short"), "You committed on Friday the {day:int}th. Fearless."),
    "halloween": ("uncommon", ("date", "date_short"), "You committed on Halloween. Spooky."),
    "lunch": ("common", ("n", "int"), "commits over lunch. Did you eat?"),
    "after_midnight": ("rare", ("time", "text"), "A commit at {time:clock}. The new day started with code."),
    "biggest_commit": ("common", ("files", "int"),
                       "files in your biggest single commit. Find-and-replace, we assume."),
    "surgical": ("common", ("share", "pct"), "of your commits changed a single file. Surgical."),
    "no_docs": ("uncommon", ("docs", "int"),
                "of your {commits:int} commits touched docs. The code is the documentation."),
    "longest_session": ("uncommon", ("minutes", "duration"), "Your longest Claude sitting."),
    "longest_session.film": ("uncommon", ("minutes", "duration"),
                             "Your longest Claude sitting. Longer than {film:text} ({film_minutes:duration})."),
    "versions": ("common", ("count", "int"), "versions of Claude Code this year. You update on release day."),
    "minute_mode": ("rare", ("minute", "int"),
                    "minutes past the hour: your favourite time to commit. Squeezing it in before meetings."),
    "clock_complete": ("rare", ("hours", "int"), "of {total:int} hours of the day you've committed in."),
    "every_weekday": ("uncommon", ("days", "int"), "of {total:int}. You committed on every day of the week."),
    "rubber_duck": ("common", ("sessions", "int"), "sessions with your rubber duck."),
    "split_peak": ("uncommon", ("git_hour", "hour12"),
                   "is when you commit most, but you ask Claude most at {claude_hour:hour12}."),
    "green_squares": ("common", ("days", "int"), "days in a row: your longest streak of green squares."),
    "ten_x_day": ("rare", ("ratio", "decimal1"),
                  "times the commits of your average day, on {date:date_short}. A ten-x day."),
    "repo_hopper": ("uncommon", ("repos", "int"), "repos in a single day. The most you juggled."),
    "models": ("uncommon", ("n", "int"), "Claude model all year. Loyal."),
    "models.many": ("uncommon", ("n", "int"), "Claude models this year. You like to shop around."),
    "last_of_year": ("rare", ("time", "clock"), "Your last commit of the year, on New Year's Eve."),
    "cowritten": ("common", ("share", "pct"), "of your commits were co-written with Claude."),
    "opus_share": ("common", ("share", "pct"), "of Claude's replies came from Opus. Big-brain mode."),
    "binary": ("common", ("commits", "binary"), "Your commit count, {commits:int}, in binary."),
}

CLAUDE_FACTS = {"tokens_novels", "bash_runs", "longest_session", "versions", "cowritten", "opus_share",
                "rubber_duck", "split_peak", "models"}

ORDER = [k for k in FACTS if "." not in k]


def template(entry: dict) -> tuple[str, tuple[str, str], str]:
    """The (tier, value, template) a fact entry is shown with."""
    return FACTS[entry.get("template", entry["id"])]


def _hex_tier(word: str) -> str:
    return "legendary" if len(word) >= 5 else "rare" if len(word) == 4 else "uncommon"


def _calendar_year(window: dict | None) -> bool:
    try:
        start, end = dt.date.fromisoformat(window["start"]), dt.date.fromisoformat(window["end"])
    except (TypeError, KeyError, ValueError):
        return False
    return (start.month, start.day, end.month, end.day) == (1, 1, 12, 31) and start.year == end.year


def _git_facts(git: dict) -> dict[str, dict]:
    """id -> values (plus "template"/"tier" overrides) for every git fact that fires."""
    t = git.get("totals", {})
    m = t.get("moments") or {}
    special = m.get("special_days") or {}
    out: dict[str, dict] = {}

    if m.get("hex_word"):
        out["hex_word"] = {"values": {"word": m["hex_word"]}, "tier": _hex_tier(m["hex_word"])}
    if m.get("leet") in LEET_QUIPS:
        out["leet"] = {"values": {"time": m["leet"], "quip": LEET_QUIPS[m["leet"]]}}
    night = m.get("latest_night")
    # 00:00-00:04 is after_midnight's, which says the same time; one commit should not fill two rows
    if night and "00:05" <= night["time"] <= "04:59":
        out["latest_night"] = {"values": dict(night)}
    if "pi_day" in special:
        if m.get("pi_time"):
            out["pi_day"] = {"values": {"date": special["pi_day"], "time": PI_TIME, "pi": PI},
                             "template": "pi_day.time", "tier": "legendary"}
        else:
            out["pi_day"] = {"values": {"date": special["pi_day"]}}
    holidays = [k for k in HOLIDAYS if k in special and not (k == "new_years_eve" and m.get("last_of_year"))]
    if holidays:
        key = min(holidays, key=lambda k: special[k])
        out["holiday"] = {"values": {"date": special[key], "name": HOLIDAYS[key]}}
    if m.get("friday_after_4", 0) >= FRIDAY_MIN_COMMITS:
        out["friday_after_4"] = {"values": {"n": m["friday_after_4"], "cutoff": FRIDAY_CUTOFF_HOUR}}
    seconds = m.get("fastest_pair_seconds")
    if seconds is not None and 1 <= seconds <= FASTEST_PAIR_MAX_SECONDS:     # 0 seconds is a copy (older facts)
        out["fastest_pair"] = {"values": {"seconds": seconds}}
        if seconds == 1:
            out["fastest_pair"]["template"] = "fastest_pair.one"
    brk = m.get("longest_break")
    if brk and brk["days"] >= LONGEST_BREAK_MIN_DAYS:
        out["longest_break"] = {"values": dict(brk)}
    ratio, busiest = m.get("busiest_day_ratio"), t.get("busiest_day")
    if ratio is not None and busiest and ratio >= TEN_X_MIN_RATIO:
        out["ten_x_day"] = {"values": {"ratio": ratio, "date": busiest["date"]}}
    elif ratio is not None and busiest and ratio >= BUSIEST_DAY_MIN_RATIO:
        n = busiest["commits"]
        own = busiest["date"][:7]
        # the biggest month (with commits, not the busiest day's own) that the busiest day still beats
        beaten = [(k, c) for k, c in (t.get("by_month") or {}).items() if k != own and 0 < c < n]
        if beaten:
            month, count = min(beaten, key=lambda kc: (-kc[1], kc[0]))   # a tie goes to the earlier month
            out["busiest_day"] = {"values": {"n": n, "date": busiest["date"], "month": month,
                                             "month_commits": count}, "template": "busiest_day.month"}
        else:
            out["busiest_day"] = {"values": {"n": n, "date": busiest["date"]}}
    if m.get("months_used") == MONTHS_IN_YEAR and _calendar_year(git.get("window")):
        out["every_month"] = {"values": {"months": MONTHS_IN_YEAR, "total": MONTHS_IN_YEAR}}
    if "programmers_day" in special:
        out["programmers_day"] = {"values": {"date": special["programmers_day"], "day": PROGRAMMERS_DAY}}
    if "may_4th" in special:
        out["may_4th"] = {"values": {"date": special["may_4th"]}}
    if "friday_13th" in special:
        out["friday_13th"] = {"values": {"date": special["friday_13th"], "day": FRIDAY_THE}}
    if "halloween" in special:
        out["halloween"] = {"values": {"date": special["halloween"]}}
    if m.get("lunch", 0) >= LUNCH_MIN_COMMITS:
        out["lunch"] = {"values": {"n": m["lunch"]}}
    if m.get("after_midnight") and "00:00" <= m["after_midnight"] <= "00:04":
        out["after_midnight"] = {"values": {"time": m["after_midnight"]}}
    if m.get("max_files_one_commit", 0) >= BIGGEST_COMMIT_MIN_FILES:
        out["biggest_commit"] = {"values": {"files": m["max_files_one_commit"]}}
    shares_ok = t["commits"] >= MIN_COMMITS_FOR_SHARES
    if shares_ok and m.get("single_file_share", 0) >= SURGICAL_MIN_SHARE:
        out["surgical"] = {"values": {"share": m["single_file_share"]}}
    if t.get("commits_touching_docs") == 0 and t.get("commits", 0) >= NO_DOCS_MIN_COMMITS:
        out["no_docs"] = {"values": {"docs": 0, "commits": t["commits"]}}
    mm = m.get("minute_mode")
    if shares_ok and mm and mm["minute"] >= MINUTE_MODE_FROM and mm["share"] >= MINUTE_MODE_MIN_FACTOR / 60 - 1e-9:
        out["minute_mode"] = {"values": {"minute": mm["minute"], "share": mm["share"]}}
    if m.get("hours_used", 0) >= CLOCK_COMPLETE_MIN_HOURS:
        out["clock_complete"] = {"values": {"hours": m["hours_used"], "total": HOURS_IN_DAY}}
    if m.get("weekdays_used") == DAYS_IN_WEEK:
        out["every_weekday"] = {"values": {"days": DAYS_IN_WEEK, "total": DAYS_IN_WEEK}}
    if t.get("longest_streak_days", 0) >= GREEN_SQUARES_MIN_DAYS:
        out["green_squares"] = {"values": {"days": t["longest_streak_days"]}}
    if m.get("max_repos_one_day", 0) >= REPO_HOPPER_MIN_REPOS:
        out["repo_hopper"] = {"values": {"repos": m["max_repos_one_day"]}}
    if m.get("last_of_year"):
        out["last_of_year"] = {"values": dict(m["last_of_year"])}
    out["binary"] = {"values": {"commits": t["commits"]}}
    return out


def _claude_facts(git: dict, claude: dict) -> dict[str, dict]:
    t = git.get("totals", {})
    out: dict[str, dict] = {}
    output_tokens = (claude.get("tokens") or {}).get("output_tokens", 0)
    human = claude.get("tokens_human") or {}
    if output_tokens >= TOKENS_NOVELS_MIN and human.get("unit") == "novels":
        out["tokens_novels"] = {"values": {"novels": human["count"], "tokens": output_tokens}}
    tools = claude.get("top_tools") or []
    if tools and tools[0].get("uses", 0) >= TOP_TOOL_MIN_USES:
        out["bash_runs"] = {"values": {"uses": tools[0]["uses"], "tool": tools[0]["tool"]}}
    # the longest sitting (active minutes, gaps over the sitting's cut-off left out), as the streak card counts it;
    # the session's wall-clock length counts idle hours, so it is not used
    minutes = (claude.get("longest_sitting") or {}).get("active_minutes") or 0
    if minutes >= LONGEST_SITTING_MIN_MINUTES:
        under = [(name, mins) for name, mins in LENGTHS if mins < minutes]
        if under:
            name, mins = max(under, key=lambda nm: nm[1])
            out["longest_session"] = {"values": {"minutes": minutes, "film": name, "film_minutes": mins},
                                      "template": "longest_session.film"}
        else:
            out["longest_session"] = {"values": {"minutes": minutes}}
    versions = (claude.get("claude_code_versions") or {}).get("count", 0)
    if versions >= VERSIONS_MIN:
        out["versions"] = {"values": {"count": versions}}
    commits, assisted = t.get("commits", 0), t.get("claude_assisted_commits", 0)
    if commits >= MIN_COMMITS_FOR_SHARES and assisted / commits >= COWRITTEN_MIN_SHARE:
        out["cowritten"] = {"values": {"share": round(assisted / commits, 4), "assisted": assisted,
                                       "commits": commits}}
    models = [x for x in claude.get("models") or [] if not str(x.get("model", "")).startswith("<")]
    opus = round(sum(x.get("share", 0) for x in models if "opus" in str(x.get("model", "")).lower()), 4)
    if opus >= OPUS_MIN_SHARE:
        out["opus_share"] = {"values": {"share": opus}}
    if claude.get("sessions", 0) >= RUBBER_DUCK_MIN_SESSIONS:
        out["rubber_duck"] = {"values": {"sessions": claude["sessions"]}}
    gh, ch = t.get("peak_hour"), claude.get("peak_hour")
    if gh is not None and ch is not None:
        d = abs(int(gh) - int(ch)) % 24
        if min(d, 24 - d) >= SPLIT_PEAK_MIN_HOURS:
            out["split_peak"] = {"values": {"git_hour": int(gh), "claude_hour": int(ch)}}
    if len(models) == 1:
        out["models"] = {"values": {"n": 1}}
    elif len(models) >= MODELS_SHOPPER_MIN:
        out["models"] = {"values": {"n": len(models)}, "template": "models.many"}
    return out


def choose(git: dict, claude: dict | None) -> list[dict]:
    """Every fact that fired, rarest first (ties in FACTS order), binary always last; [] with no commits."""
    if not git.get("totals", {}).get("commits"):
        return []
    fired = _git_facts(git)
    if claude and not claude.get("disabled"):
        fired.update(_claude_facts(git, claude))
    out = []
    for fid in ORDER:
        if fid not in fired:
            continue
        f = fired[fid]
        tier = f.get("tier", FACTS[fid][0])
        entry = {"id": fid, "tier": tier, "rarity": RARITY[tier], "values": f["values"]}
        if "template" in f:
            entry["template"] = f["template"]
        out.append(entry)
    out.sort(key=lambda e: (e["id"] == "binary", -e["rarity"], ORDER.index(e["id"])))
    return out
