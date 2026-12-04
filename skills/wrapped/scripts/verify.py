"""Re-check every number on the Wrapped page against facts.json and answers.json.

Two checks:
  1. Each claim embedded in the page still resolves to the same text from the current facts/answers.
  2. Every number visible on a card is covered by one of that card's claims (catches hand-edited numbers).

Usage:
  python verify.py --page wrapped.html --facts facts.json [--answers answers.json]
Exit code 0 = all good, 1 = problems found.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from claims import FORMATTERS, MISSING, resolve  # noqa: E402

NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


class _Cards(HTMLParser):
    """Collect visible text per <section data-card=...>, and the claims JSON."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards: dict[str, list[str]] = {}
        self.claims_json = ""
        self._card = None
        self._depth = 0
        self._in_claims = False
        self._skip = 0
        self._ordinal = None  # tag name of a rank/track number being skipped

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "data-ordinal" in a:
            self._ordinal = tag
        if tag == "script":
            self._in_claims = a.get("id") == "wrapped-claims"
            self._skip += 1
        elif tag == "style":
            self._skip += 1
        elif tag == "section" and "data-card" in a:
            self._card, self._depth = a["data-card"], 1
            self.cards[self._card] = []
        elif self._card and tag == "section":
            self._depth += 1

    def handle_endtag(self, tag):
        if tag == self._ordinal:
            self._ordinal = None
        if tag in ("script", "style"):
            self._skip -= 1
            self._in_claims = False
        elif tag == "section" and self._card:
            self._depth -= 1
            if self._depth == 0:
                self._card = None

    def handle_data(self, data):
        if self._in_claims:
            self.claims_json += data
        elif self._card and not self._skip and not self._ordinal:
            self.cards[self._card].append(data)


def numbers(text: str) -> list[str]:
    return [n.replace(",", "") for n in NUM_RE.findall(text)]


def verify(page: str, facts: dict, answers: dict) -> dict:
    p = _Cards()
    p.feed(page)
    problems: list[str] = []
    if not p.claims_json.strip():
        return {"ok": False, "claims": 0, "cards": len(p.cards), "problems": ["page has no embedded claims"]}
    claims = json.loads(p.claims_json)
    data = {"facts": facts, "answers": answers}

    covered: dict[str, set[str]] = {}
    for c in claims:
        value = resolve(data[c["source"]], c["path"], c.get("default", MISSING) if "default" in c else None)
        if value is None:
            problems.append(f'[{c["card"]}] {c["source"]}:{c["path"]} is missing, but the page shows "{c["shown"]}"')
            continue
        now = FORMATTERS[c["fmt"]](value)
        if now != c["shown"]:
            problems.append(f'[{c["card"]}] {c["source"]}:{c["path"]} is now "{now}", but the page shows "{c["shown"]}"')
        covered.setdefault(c["card"], set()).update(numbers(c["shown"]))
        text = " ".join(html.unescape(" ".join(p.cards.get(c["card"], []))).split())
        if c["shown"] and " ".join(c["shown"].split()) not in text:
            problems.append(f'[{c["card"]}] claimed "{c["shown"]}" ({c["path"]}) is not on the card')

    for card, chunks in p.cards.items():
        for n in numbers(" ".join(chunks)):
            if n not in covered.get(card, set()):
                problems.append(f'[{card}] the number "{n}" on the card is not backed by any claim')

    return {"ok": not problems, "claims": len(claims), "cards": len(p.cards), "problems": problems}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--page", default="wrapped.html")
    ap.add_argument("--facts", default="facts.json")
    ap.add_argument("--answers", default="answers.json")
    a = ap.parse_args(argv)
    facts = json.loads(Path(a.facts).read_text(encoding="utf-8"))
    answers = json.loads(Path(a.answers).read_text(encoding="utf-8")) if Path(a.answers).is_file() else {}
    result = verify(Path(a.page).read_text(encoding="utf-8"), facts, answers)
    for line in result["problems"]:
        print("PROBLEM", line)
    print(f'{"OK" if result["ok"] else "FAILED"}: {result["claims"]} claims on {result["cards"]} cards checked, '
          f'{len(result["problems"])} problems')
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
