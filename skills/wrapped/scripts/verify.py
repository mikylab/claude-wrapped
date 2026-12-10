"""Re-check every number on the Wrapped page against facts.json and answers.json.

Two checks:
  1. Each claim embedded in the page still resolves to the same text from the current facts/answers.
  2. Every number visible on a card is covered by one of that card's claims, as many times as it is shown, and
     no number is visible outside the cards (catches hand-edited numbers).

Usage:
  python verify.py --page wrapped.html --facts facts.json [--answers answers.json]
Exit code 0 = all good, 1 = problems found.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from claims import FORMATTERS, MISSING, allowed_default, resolve  # noqa: E402

NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


ORDINAL_RE = re.compile(r"\d{1,2}[ap]?")   # a rank, a track number or an hour tick ("12a"), nothing bigger


class _Cards(HTMLParser):
    """Collect visible text per <section data-card=...>, and the claims JSON.

    A <span data-ordinal> holds a position (rank 1, track 7, the 6a tick), not a fact, so its number needs no claim;
    but only a short plain position counts. Anything else in it is checked like the rest of the card.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards: dict[str, list[str]] = {}
        self.claims_json = ""
        self._card = None
        self._depth = 0
        self._in_claims = False
        self._skip = 0
        self._ordinal = 0          # span depth inside a data-ordinal span; 0 when outside one
        self._ordinal_text: list[str] = []
        self.outside: list[str] = []   # visible text in the body but in no card: no claim can back a number there
        self._body = False

    def _end_ordinal(self):
        text = "".join(self._ordinal_text).strip()
        if text and not ORDINAL_RE.fullmatch(text) and self._card:
            self.cards[self._card].append(" " + text + " ")    # not a plain position: check it as card text
        self._ordinal, self._ordinal_text = 0, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "body":
            self._body = True
        if tag == "span" and self._ordinal:
            self._ordinal += 1
        elif tag == "span" and "data-ordinal" in a and self._card:
            self._ordinal, self._ordinal_text = 1, []
        if tag == "script":
            self._in_claims = a.get("id") == "wrapped-claims"
            self._skip += 1
        elif tag == "style":
            self._skip += 1
        elif tag == "section" and "data-card" in a:
            if self._ordinal:
                self._end_ordinal()
            self._card, self._depth = a["data-card"], 1
            self.cards[self._card] = []
        elif self._card and tag == "section":
            self._depth += 1

    def handle_endtag(self, tag):
        if tag == "span" and self._ordinal:
            self._ordinal -= 1
            if not self._ordinal:
                self._end_ordinal()
        if tag in ("script", "style"):
            self._skip -= 1
            self._in_claims = False
        elif tag == "section" and self._card:
            self._depth -= 1
            if self._depth == 0:
                if self._ordinal:            # an ordinal left open never hides the rest of the page
                    self._end_ordinal()
                self._card = None

    def close(self):
        super().close()
        if self._ordinal:
            self._end_ordinal()

    def handle_data(self, data):
        if self._in_claims:
            self.claims_json += data
        elif self._card and not self._skip and self._ordinal:
            self._ordinal_text.append(data)
        elif self._card and not self._skip:
            self.cards[self._card].append(data)
        elif not self._skip and self._body:
            self.outside.append(data)


def numbers(text: str) -> list[str]:
    return [n.replace(",", "") for n in NUM_RE.findall(text)]


def on_card(shown: str, text: str) -> bool:
    """`shown` is in `text` as a whole: a claimed "1" is not found inside "312", nor "2.1" inside "12.15"."""
    before = r"(?<![\d.,])" if shown[:1].isdigit() else ""
    after = r"(?![\d]|[.,]\d)" if shown[-1:].isdigit() else ""
    return re.search(before + re.escape(shown) + after, text) is not None


def verify(page: str, facts: dict, answers: dict, outside: bool = True) -> dict:
    """outside=False only for the Year in Review, whose prose (the person's own words) sits outside its numbers
    card; it has its own check for those (build_review.unconfirmed_numbers). A page can't turn this off itself."""
    p = _Cards()
    p.feed(page)
    p.close()
    problems: list[str] = []
    if not p.claims_json.strip():
        return {"ok": False, "claims": 0, "cards": len(p.cards), "problems": ["page has no embedded claims"]}
    claims = json.loads(p.claims_json)
    data = {"facts": facts, "answers": answers}

    # a multiset: a card may show a number as many times as it claims it, so "312 commits across 312 repos" fails
    # when only one 312 is backed
    covered: dict[str, collections.Counter] = {}
    for c in claims if isinstance(claims, list) else [claims]:
        if not (isinstance(c, dict) and c.get("source") in data and c.get("fmt") in FORMATTERS
                and all(isinstance(c.get(k), str) for k in ("card", "path", "shown"))):
            problems.append(f"a claim the builder could not have written: {json.dumps(c)}")
            continue
        default = None                       # resolve() gives None for a missing path
        if "default" in c:
            # the default is the builder's (claims.DEFAULTS), never the page's: a page cannot back its own number
            default = allowed_default(c["source"], c["path"])
            if default is MISSING or type(default) is not type(c["default"]) or default != c["default"]:
                problems.append(f'[{c["card"]}] {c["source"]}:{c["path"]} carries a default ({c["default"]!r}) '
                                f'the builder never uses there')
                continue
        value = resolve(data[c["source"]], c["path"], default)
        if value is None:
            problems.append(f'[{c["card"]}] {c["source"]}:{c["path"]} is missing, but the page shows "{c["shown"]}"')
            continue
        try:
            now = FORMATTERS[c["fmt"]](value)
        except (TypeError, ValueError, KeyError, IndexError) as exc:
            problems.append(f'[{c["card"]}] {c["source"]}:{c["path"]} cannot be shown as {c["fmt"]}: {exc}')
            continue
        if now != c["shown"]:
            problems.append(f'[{c["card"]}] {c["source"]}:{c["path"]} is now "{now}", but the page shows "{c["shown"]}"')
        covered.setdefault(c["card"], collections.Counter()).update(numbers(c["shown"]))
        # the parser has already decoded entities once; decoding again would turn "Data&registry" into "Data®istry"
        text = " ".join(" ".join(p.cards.get(c["card"], [])).split())
        if c["shown"] and not on_card(" ".join(c["shown"].split()), text):
            problems.append(f'[{c["card"]}] claimed "{c["shown"]}" ({c["path"]}) is not on the card')

    for card, chunks in p.cards.items():
        extra = collections.Counter(numbers(" ".join(chunks))) - covered.get(card, collections.Counter())
        for n in extra:
            problems.append(f'[{card}] the number "{n}" on the card is not backed by any claim')
    for n in dict.fromkeys(numbers(" ".join(p.outside)) if outside else []):
        problems.append(f'the number "{n}" is outside every card, where nothing can back it')

    return {"ok": not problems, "claims": len(claims), "cards": len(p.cards), "problems": problems}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--page", default="wrapped.html")
    ap.add_argument("--facts", default="facts.json")
    ap.add_argument("--answers", default="answers.json")
    a = ap.parse_args(argv)
    facts = json.loads(Path(a.facts).read_text(encoding="utf-8"))
    answers = json.loads(Path(a.answers).read_text(encoding="utf-8-sig")) if Path(a.answers).is_file() else {}
    result = verify(Path(a.page).read_text(encoding="utf-8"), facts, answers)
    for line in result["problems"]:
        print("PROBLEM", line)
    print(f'{"OK" if result["ok"] else "FAILED"}: {result["claims"]} claims on {result["cards"]} cards checked, '
          f'{len(result["problems"])} problems')
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
