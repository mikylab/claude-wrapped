"""Choose a persona (an animal with gear) and an ideal teammate from the git facts.

The animal comes from working style, three yes/no measures that differ even between people on the same schedule:
  rhythm  share of your commits on your busiest fifth of active days      bursty at BURSTY or more, else steady
  range   share of your commits in your top repo                          focused at FOCUSED or more, else roaming
  size    median files changed per commit                                 small at SMALL_FILES or fewer, else big
Fewer than MIN_DAYS active days makes a Hatchling. The gear comes from what you work on (your top area) and the
sky from when you work (the clock card's day-part). The teammate fills your gaps: the opposite animal, the
day-part you use least, and the area you touch least. Pure function of the facts; it reads no repo names.
"""
from __future__ import annotations

import math

BURSTY = 0.50
FOCUSED = 0.60
SMALL_FILES = 2
MIN_DAYS = 10
TESTS_GAP = 0.25
DOCS_GAP = 0.10

# (bursty, focused, small) -> (animal, style word)
ANIMALS = {
    (False, True, True): ("ant", "Methodical"),
    (False, True, False): ("beaver", "Steady"),
    (False, False, True): ("bee", "Busy"),
    (False, False, False): ("elephant", "Unstoppable"),
    (True, True, True): ("woodpecker", "Rapid-fire"),
    (True, True, False): ("bear", "Feast-or-famine"),
    (True, False, True): ("squirrel", "Scurrying"),
    (True, False, False): ("octopus", "Many-armed"),
}
HATCHLING = ("hatchling", "Fresh")
HATCHLING_TEAMMATE = "elephant"
# the hidden one: within CAT_MARGIN of the rhythm and range cut-offs and CAT_FILES_MARGIN of the size cut-off,
# so impossible to sort. Its teammate is the opposite of the animal it would otherwise have been.
CAT = ("cat", "Unbothered")
CAT_MARGIN = 0.05
CAT_FILES_MARGIN = 0.5
STYLE_WORD = {animal: word for animal, word in [*ANIMALS.values(), HATCHLING, CAT]}

# area -> (name, gear); gear keys are art.GEARS
AREAS = {
    "Python": ("Pipeline Builder", "hardhat"),
    "Tests": ("Safety Netter", "net"),
    "Docs": ("Explainer", "glasses"),
    "CI & Config": ("Systems Tuner", "wrench"),
    "SQL & Data": ("Query Composer", "magnifier"),
    "Web & UI": ("Interface Maker", "paintbrush"),
    "Notebooks": ("Explorer", "compass"),
    "R": ("Modeler", "pencil"),
    "Dashboards": ("Chart Maker", "clipboard"),
    "Other": ("Generalist", "multitool"),
}
COMPLEMENT = {
    "Python": "Tests", "R": "Tests", "Notebooks": "Tests", "SQL & Data": "Tests",
    "Web & UI": "CI & Config", "Dashboards": "CI & Config",
    "Tests": "Docs",
    "Docs": "Python", "CI & Config": "Python", "Other": "Python",
}


# Docs and Tests ride along with code changes, so they pick your gear only when over half your commits are mostly
# them; otherwise your top code area does
NON_CODE = ("Docs", "Tests")
NON_CODE_WINS = 0.5
# a complement you already work in fills no gap: at ALREADY or more of your commits, take the code area you touch
# least from FALLBACK instead (ties in list order)
ALREADY = 0.15
FALLBACK = ("Python", "CI & Config", "SQL & Data", "Web & UI", "R", "Notebooks", "Dashboards")


def _top_area(areas: list[dict]) -> dict:
    top = areas[0]
    if top["area"] not in NON_CODE or top["share"] > NON_CODE_WINS:
        return top
    return next((a for a in areas if a["area"] not in NON_CODE), top)


def _hours(part: dict) -> list[int]:
    start, end = part["start"], part["end"]
    return [h % 24 for h in range(start, end if end > start else end + 24)]


def _area_fields(area: str) -> dict:
    noun, gear = AREAS.get(area, AREAS["Other"])
    return {"area": area, "noun": noun, "gear": gear}


def _teammate_area(area: str, t: dict) -> tuple[str, str, float | None]:
    """(area, reason, the share quoted as the reason or None): tests first, then docs, then a complement you
    don't already work in."""
    tests, docs = t.get("test_commit_share"), t.get("docs_commit_share")
    if area != "Tests" and tests is not None and tests < TESTS_GAP:
        return "Tests", "tests", tests
    if area != "Docs" and docs is not None and docs < DOCS_GAP:
        return "Docs", "docs", docs
    share = {a["area"]: a["share"] for a in t.get("areas") or []}
    mate = COMPLEMENT.get(area, "Python")
    if share.get(mate, 0) >= ALREADY:
        options = [a for a in FALLBACK if a != area]
        mate = min(options, key=lambda a: (share.get(a, 0), options.index(a)))
    return mate, "complement", None


def choose(git: dict) -> dict | None:
    """The persona for these git facts, or None when there are no commits, no areas or no clock."""
    t = git.get("totals") or {}
    commits = t.get("commits") or 0
    clock = t.get("clock")
    if not commits or not t.get("areas") or not clock or t.get("median_files_per_commit") is None:
        return None
    parts, top = clock["parts"], clock["top"]
    part = parts[top]

    days = sorted(t["by_day"].items(), key=lambda kv: (-kv[1], kv[0]))
    busiest = days[:math.ceil(len(days) / 5)]
    rhythm_share = round(sum(k for _, k in busiest) / commits, 4)
    range_share = round(max(r["mine"]["commits"] for r in git.get("repos") or [{"mine": {"commits": commits}}])
                        / commits, 4)
    files = float(t["median_files_per_commit"])
    bursty, focused, small = rhythm_share >= BURSTY, range_share >= FOCUSED, files <= SMALL_FILES

    if t.get("active_days", len(days)) < MIN_DAYS:
        animal, mate = HATCHLING[0], HATCHLING_TEAMMATE
    else:
        animal = ANIMALS[(bursty, focused, small)][0]
        mate = ANIMALS[(not bursty, not focused, not small)][0]
        if (abs(rhythm_share - BURSTY) <= CAT_MARGIN and abs(range_share - FOCUSED) <= CAT_MARGIN
                and abs(files - SMALL_FILES) <= CAT_FILES_MARGIN):
            animal = CAT[0]

    by_hour = {int(h): k for h, k in t.get("by_hour", {}).items()}
    peak = max(_hours(part), key=lambda h: (by_hour.get(h, 0), -_hours(part).index(h)))

    def distance(i: int) -> int:
        d = abs(i - top) % len(parts)
        return min(d, len(parts) - d)

    mate_part = min(range(len(parts)),
                    key=lambda i: (parts[i]["commits"] / parts[i]["hours"], -distance(i), i))
    top_area = _top_area(t["areas"])
    area = top_area["area"]
    mate_area, reason, value = _teammate_area(area, t)
    return {
        "animal": animal, "word": STYLE_WORD[animal],
        "style": {"rhythm": "bursty" if bursty else "steady", "range": "focused" if focused else "roaming",
                  "size": "small" if small else "big"},
        "rhythm_share": rhythm_share, "range_share": range_share, "files_per_commit": files,
        "busiest_days": len(busiest), "active_days": len(days),
        # close enough to a cut-off that the card says "just" (the same margins that make the cat)
        "near": {"rhythm": abs(rhythm_share - BURSTY) <= CAT_MARGIN, "range": abs(range_share - FOCUSED) <= CAT_MARGIN,
                 "size": abs(files - SMALL_FILES) <= CAT_FILES_MARGIN},
        "claude_share": round((t.get("claude_assisted_commits") or 0) / commits, 4),
        "cutoffs": {"bursty": BURSTY, "focused": FOCUSED, "small_files": SMALL_FILES},   # quoted on the card
        "part": part["key"], "peak_hour": peak, **_area_fields(area), "area_share": top_area["share"],
        "teammate": {"animal": mate, "word": STYLE_WORD[mate], "part": parts[mate_part]["key"],
                     **_area_fields(mate_area), "reason": reason, "value": value},
    }


def summary_line(p: dict) -> str:
    """One console line with the three measures, for sanity-checking the thresholds across a team."""
    s = p["style"]
    return (f"{p['animal']} ({s['rhythm']}, {s['range']}, {s['size']}: {round(p['rhythm_share'] * 100)}% on busiest "
            f"days, {round(p['range_share'] * 100)}% in one repo, {p['files_per_commit']:g} "
            f"{'file' if p['files_per_commit'] == 1 else 'files'} per commit)")
