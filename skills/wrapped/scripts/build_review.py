"""Build the Year in Review: review.md (the person's own words) -> review.html and, with a browser, review.pdf.

The prose is theirs and is never rewritten. A "By the numbers" page is added after it, generated from facts.json
through the same Claims/verify path as the Wrapped cards. Numbers in the prose that match nothing in facts.json or
answers.json are listed on the console as "unconfirmed" so the person can check them; that is a prompt, not an error.

Usage:
  python build_review.py --out-dir ~/wrapped/2026 --init    # write a starter review.md (never overwrites)
  python build_review.py --out-dir ~/wrapped/2026           # review.md -> review.html (+ review.pdf)
The PDF is printed by a Chrome, Edge or Chromium already installed (see browser.py). Stdlib only.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import browser as browsermod  # noqa: E402
import config as cfgmod  # noqa: E402
import verify  # noqa: E402
from build_wrapped import BODY_STACK, DISPLAY_STACK, css_fonts, palette, plural, window_label  # noqa: E402
from claims import Claims  # noqa: E402

e = html.escape
PAPER = {"Letter": ("Letter", "11in"), "A4": ("A4", "297mm")}
# "//host" and anything with a backslash ("/\host") would leave the document for another host, so they stay text
SAFE_LINK = re.compile(r"^(?!.*\\)(?!//)(https?://|mailto:|#|\.{0,2}/|[\w.-]+(/|$))", re.I)

# ---------- Markdown: the subset a review uses. Everything is escaped; raw HTML comes out as text. ----------

RULE_RE = re.compile(r"^ {0,3}([-*_])( *\1){2,} *$")
HEAD_RE = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")   # closing #s only after a space: "C#" keeps its #
ITEM_RE = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")


def inline(text: str) -> str:
    """Bold, italic, inline code and links inside one block of text."""
    spans: list[str] = []

    def keep(markup: str) -> str:
        spans.append(markup)
        return f"\x00{len(spans) - 1}\x00"

    text = text.replace("\x00", "")
    text = re.sub(r"`([^`]+)`", lambda m: keep(f"<code>{e(m.group(1))}</code>"), text)

    def link(m: re.Match) -> str:
        label, url = m.group(1), m.group(2).strip()
        if not SAFE_LINK.match(url):
            return m.group(0)                      # an unsafe or odd target stays as plain text
        return keep(f'<a href="{e(url)}">') + label + keep("</a>")

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)
    text = e(text, quote=False)
    text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", text)
    text = re.sub(r"(?<!\w)_(?=[^\s_])(.+?)(?<=[^\s_])_(?!\w)", r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], text)


def _cells(line: str) -> list[str]:
    line = line.strip()
    line = line[1:] if line.startswith("|") else line
    line = line[:-1] if line.endswith("|") else line
    return [c.strip() for c in line.split("|")]


def _table(rows: list[str]) -> str:
    head, sep, body = _cells(rows[0]), _cells(rows[1]), [_cells(r) for r in rows[2:]]
    aligns = []
    for s in sep:
        a = "center" if s.startswith(":") and s.endswith(":") else "right" if s.endswith(":") else ""
        aligns.append(f' style="text-align:{a}"' if a else "")
    aligns += [""] * len(head)

    def row(cells: list[str], tag: str) -> str:
        cells = (cells + [""] * len(head))[:len(head)]
        return "<tr>" + "".join(f"<{tag}{aligns[i]}>{inline(c)}</{tag}>" for i, c in enumerate(cells)) + "</tr>"

    return (f"<table><thead>{row(head, 'th')}</thead>"
            f"<tbody>{''.join(row(r, 'td') for r in body)}</tbody></table>")


def _list(items: list[tuple[int, bool, str, int]]) -> str:
    """items: (indent, ordered, text, number). Deeper indents nest inside the item before them. An ordered list
    starts at its first item's number."""
    out, i = [], 0
    base, ordered, start = items[0][0], items[0][1], items[0][3]
    while i < len(items):
        text = inline(items[i][2])
        j = i + 1
        while j < len(items) and items[j][0] > base:
            j += 1
        nested = _list(items[i + 1:j]) if j > i + 1 else ""
        out.append(f"<li>{text}{nested}</li>")
        i = j
    if not ordered:
        return f"<ul>{''.join(out)}</ul>"
    attr = f' start="{start}"' if start != 1 else ""
    return f"<ol{attr}>{''.join(out)}</ol>"


def _item(m: re.Match) -> tuple[int, bool, str, int]:
    marker = m.group(2)
    ordered = marker[0].isdigit()
    return len(m.group(1)), ordered, m.group(3), int(marker[:-1]) if ordered else 1


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def md_to_html(text: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(4).split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif fence := FENCE_RE.match(line):
            # fenced code: shown exactly as written, escaped; it closes on a fence of the same kind, at least as long
            mark, code = fence.group(1), []
            i += 1
            while i < len(lines) and not re.match(rf"^ {{0,3}}{re.escape(mark[0])}{{{len(mark)},}}\s*$", lines[i]):
                code.append(lines[i])
                i += 1
            i += 1                                                  # the closing fence (or the end of the file)
            out.append(f"<pre><code>{e(chr(10).join(code), quote=False)}</code></pre>")
        elif RULE_RE.match(line):
            out.append("<hr>")
            i += 1
        elif m := HEAD_RE.match(line):
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
            i += 1
        elif line.lstrip().startswith(">"):
            quoted = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quoted.append(re.sub(r"^\s*> ?", "", lines[i]))
                i += 1
            out.append(f"<blockquote>{md_to_html(chr(10).join(quoted))}</blockquote>")
        elif "|" in line and i + 1 < len(lines) and "-" in lines[i + 1] and TABLE_SEP_RE.match(lines[i + 1]):
            rows = [line, lines[i + 1]]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(lines[i])
                i += 1
            out.append(_table(rows))
        elif m := ITEM_RE.match(line):
            first, kind = _indent(line), _item(m)[1]

            def same_list(item_line: str) -> bool:
                """An item at the top level of a different kind (bullets after numbers) starts a new list."""
                n = ITEM_RE.match(item_line)
                return _indent(item_line) > first or _item(n)[1] == kind

            items: list[tuple[int, bool, str, int]] = []
            while i < len(lines):
                cur = lines[i]
                m = ITEM_RE.match(cur)
                if m and not FENCE_RE.match(cur):
                    if items and not same_list(cur):
                        break
                    items.append(_item(m))
                    i += 1
                elif cur.strip() and cur.startswith(" ") and not FENCE_RE.match(cur):  # a wrapped line of the last item
                    items[-1] = (*items[-1][:2], items[-1][2] + " " + cur.strip(), items[-1][3])
                    i += 1
                elif not cur.strip():
                    # a blank line ends the list unless the list goes on after it: another item of it, or a line
                    # indented under the last item
                    j = i
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    nxt = lines[j] if j < len(lines) else ""
                    if nxt and not FENCE_RE.match(nxt) and (
                            (ITEM_RE.match(nxt) and same_list(nxt))
                            or (not ITEM_RE.match(nxt) and _indent(nxt) >= first + 2)):
                        i = j
                    else:
                        break
                else:
                    break
            out.append(_list([(max(ind, first), o, t, n) for ind, o, t, n in items]))
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not (
                    RULE_RE.match(lines[i]) or HEAD_RE.match(lines[i]) or ITEM_RE.match(lines[i])
                    or FENCE_RE.match(lines[i]) or lines[i].lstrip().startswith(">")):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


# ---------- the person's prose: which numbers are not backed by anything ----------

def _known_numbers(*sources) -> set[str]:
    known: set[str] = set()

    def walk(v):
        if isinstance(v, bool) or v is None:
            return
        if isinstance(v, (int, float)):
            known.add(_canon(repr(v)))
            if isinstance(v, float) and 0 <= v <= 1:
                known.add(str(round(v * 100)))          # shares are written as percentages
        elif isinstance(v, str):
            known.update(_canon(n) for n in verify.NUM_RE.findall(v))
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(k)
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    for s in sources:
        walk(s)
    return known


def _canon(n: str) -> str:
    n = n.replace(",", "")
    return n.rstrip("0").rstrip(".") if "." in n else n


def unconfirmed_numbers(md: str, facts: dict, answers: dict) -> list[str]:
    """Numbers written in the prose that appear nowhere in facts.json or answers.json, in reading order.

    Already marked ones are left out: a line with ⚠ and everything under an "Unconfirmed" heading."""
    text = re.sub(r"(?ms)^ {0,3}(`{3,}|~{3,}).*?(^ {0,3}\1[ \t]*$|\Z)", " ", md)  # fenced code, ``` or ~~~
    kept, marked = [], False
    for line in text.splitlines():
        heading = re.match(r"\s{0,3}#{1,6}\s+(.*)", line)
        if heading:
            marked = heading.group(1).strip().lower().startswith("unconfirmed")
        elif not marked and "⚠" not in line:
            kept.append(line)
    text = "\n".join(kept)
    text = re.sub(r"`[^`]*`", " ", text)
    text = re.sub(r"\]\([^)]*\)", "]", text)                               # link targets
    text = re.sub(r"(?m)^\s*\d{1,9}[.)]\s", "", text)                       # ordered-list markers
    known = _known_numbers(facts, answers)
    out: list[str] = []
    for n in verify.NUM_RE.findall(text):
        if _canon(n) not in known and n not in out:
            out.append(n)
    return out


# ---------- starter review.md ----------

def starter(facts: dict) -> str:
    projects = [r["label"] for r in facts.get("git", {}).get("repos", []) if r.get("mine", {}).get("commits")][:5]
    parts = ["## Year in Summary", "## Delivered This Year"]
    for label in projects or ["Project name"]:
        parts += [f"## {label}", "### What it is", "### Key contributions", "### Impact", "### Status"]
    parts += ["## R&D Highlights", "## Professional Growth", "## Unconfirmed"]
    return "\n\n".join(parts) + "\n"


# ---------- the numbers page ----------

def numbers_section(K: Claims) -> str:
    """By the numbers: every figure goes through Claims.show(), exactly like a Wrapped card."""
    K.card = "review_numbers"
    if not K.has("git.totals.commits"):
        return ""
    stats = [
        (K.show("git.totals.commits"), plural(K.get("git.totals.commits"), "commit")),
        (K.show("git.repo_count"), plural(K.get("git.repo_count"), "repo")),
        (K.show("git.totals.active_days"), "active " + plural(K.get("git.totals.active_days"), "day")),
        (K.show("git.totals.longest_streak_days"),
         plural(K.get("git.totals.longest_streak_days"), "day") + " in a row, longest streak"),
        (K.show("git.totals.test_commit_share", "pct"), "of commits touched tests"),
    ]
    if K.has("claude.sessions"):
        stats.append((K.show("claude.sessions"), "Claude Code " + plural(K.get("claude.sessions"), "session")))
        if K.has("git.totals.claude_assisted_commits"):
            stats.append((K.show("git.totals.claude_assisted_commits"),
                          plural(K.get("git.totals.claude_assisted_commits"), "commit") + " co-written with Claude"))
    grid = "".join(f'<div class="stat"><b>{v}</b><span>{e(label)}</span></div>' for v, label in stats)
    rows = "".join(
        f'<tr><td>{e(K.show(f"git.repos.{i}.label", "text"))}</td>'
        f'<td style="text-align:right">{K.show(f"git.repos.{i}.mine.commits")}</td></tr>'
        for i, r in enumerate(K.get("git.repos", default=[])) if r["mine"]["commits"])
    return f'''<section class="numbers" data-card="review_numbers">
<h2>By the numbers</h2>
<div class="stats">{grid}</div>
<table><thead><tr><th>Project</th><th style="text-align:right">Your commits</th></tr></thead><tbody>{rows}</tbody></table>
<p class="fine">Counted from git and Claude Code metadata for {window_label(K)}.
Only commits you authored are counted; every figure on this page is checked against the collected facts.</p>
</section>'''


CSS = '''
@page { size: %(paper)s; margin: 22mm 20mm 24mm;
  @bottom-center { content: counter(page); font: 9pt %(body)s; color: #6b6b6b; } }
@page :first { margin: 0; @bottom-center { content: none; } }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; font: 11pt/1.5 %(body)s; color: #1b1b1b; background: #fff; }
.cover { height: %(height)s; background: %(ink)s; color: %(paper_colour)s; padding: 24mm 20mm; display: flex;
  flex-direction: column; break-after: page; }
.cover .ticks { display: flex; gap: 2mm; }
.cover .ticks i { flex: 1; height: 1.4mm; border-radius: 1mm; background: %(paper_colour)s; opacity: .3; }
.cover .ticks i:first-child { opacity: 1; }
.cover .kicker { margin: 30mm 0 0; font-size: 15pt; font-weight: 650; }
.cover h1 { margin: 4mm 0 0; font: 800 54pt/.9 %(display)s; font-stretch: 75%%; text-transform: uppercase;
  color: %(pop)s; overflow-wrap: anywhere; }
.cover .who { margin: 8mm 0 0; font-size: 13pt; }
.cover .bands { margin-top: auto; display: grid; gap: 0; }
.cover .bands i { display: block; height: 9mm; }
.cover .when { margin: 8mm 0 0; font: 10pt ui-monospace, "Cascadia Code", Menlo, Consolas, monospace; opacity: .85; }
main { max-width: 170mm; margin: 0 auto; }
h2, h3, h4 { font-family: %(display)s; font-stretch: 75%%; line-height: 1.1; break-after: avoid; }
h1 { font: 800 24pt/1.1 %(display)s; margin: 0 0 4mm; }
h2 { font-size: 20pt; font-weight: 800; text-transform: uppercase; color: %(heading)s; margin: 11mm 0 3mm;
  padding-bottom: 1.5mm; border-bottom: .8mm solid %(primary)s; }
h3 { font-size: 13.5pt; font-weight: 750; margin: 6mm 0 1.5mm; }
h4, h5, h6 { font-size: 11pt; margin: 4mm 0 1mm; }
p { margin: 0 0 3mm; }
ul, ol { margin: 0 0 3mm; padding-left: 6mm; }
li { margin-bottom: 1mm; }
code { font: 9.5pt ui-monospace, "Cascadia Code", Menlo, Consolas, monospace; background: #f1efec; padding: 0 1mm;
  border-radius: 1mm; }
pre { margin: 0 0 3mm; padding: 2mm 3mm; background: #f1efec; border-radius: 1mm; white-space: pre-wrap;
  overflow-wrap: anywhere; break-inside: avoid; }
pre code { padding: 0; background: none; }
a { color: inherit; text-decoration-color: %(primary)s; }
blockquote { margin: 0 0 3mm; padding: 1mm 0 1mm 4mm; border-left: 1.2mm solid %(primary)s; color: #3a3a3a; }
blockquote p:last-child { margin-bottom: 0; }
hr { border: 0; border-top: .4mm solid %(primary)s; margin: 6mm 0; }
table { border-collapse: collapse; width: 100%%; margin: 0 0 4mm; font-size: 10pt; break-inside: avoid; }
th { text-align: left; border-bottom: .5mm solid #1b1b1b; padding: 1.5mm 2mm; }
td { border-bottom: .2mm solid #cfcac4; padding: 1.5mm 2mm; }
.numbers { break-before: page; }
.numbers h2 { margin-top: 0; }
.stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 7mm 6mm; margin: 6mm 0 9mm; }
.stat b { display: block; font: 800 30pt/1 %(display)s; font-stretch: 75%%; color: %(heading)s;
  font-variant-numeric: tabular-nums; }
.stat span { font-size: 9.5pt; }
.fine { font: 8.5pt/1.45 ui-monospace, "Cascadia Code", Menlo, Consolas, monospace; color: #555; }
@media screen { body { background: #e9e6e1; } main { background: #fff; padding: 18mm 20mm; margin: 8mm auto; }
  .cover { max-width: 210mm; margin: 8mm auto 0; } }
'''


def build(cfg: dict, facts: dict, answers: dict, md: str) -> str:
    """The whole review as one self-contained HTML page that verify.verify() accepts."""
    K = Claims(facts, answers)
    K.card = "cover"                      # the cover sits outside any checked section; its claims are dropped below
    pal = palette(cfgmod.brand_roles(cfg))
    b = pal["base"]
    roles = pal["roles"]
    paper, height = PAPER[cfg["review"]["paper"]]
    person = facts.get("person", {})
    name = str(person.get("name") or "").strip()
    role = ", ".join(str(x).strip() for x in (person.get("role"), person.get("team")) if x and str(x).strip())
    when = window_label(K)
    K.items.clear()
    numbers = numbers_section(K)
    # headings are dark-on-white text, so use the brand colour only where it is dark enough to read
    from build_wrapped import contrast
    heading = b["primary"] if contrast("#FFFFFF", b["primary"]) >= 4.5 else \
        b["accent"] if contrast("#FFFFFF", b["accent"]) >= 4.5 else b["ink"]
    font = css_fonts(cfg["brand"]["font"])     # sanitised: a font name cannot close the rule or the <style>
    css = CSS % {"paper": paper, "height": height, "body": f'{font + ", " if font else ""}{BODY_STACK}',
                 "display": DISPLAY_STACK, "ink": roles["panel"], "paper_colour": roles["text"], "pop": roles["highlight"],
                 "primary": b["primary"], "heading": heading}
    bands = "".join(f'<i style="background:{c};width:{w}%"></i>'
                    for c, w in ((b["primary"], 46), (b["accent"], 70), (b["paper"], 100)))
    title = f"{name} Year in Review" if name else "Year in Review"
    # "<" escaped so no claim text can close the script tag; built here because Python 3.11 allows no backslash
    # inside an f-string's braces
    claims_json = json.dumps(K.items).replace("<", "\\u003c")
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<style>{css}</style>
</head>
<body>
<header class="cover">
<div class="ticks" aria-hidden="true">{"<i></i>" * 12}</div>
<p class="kicker">Year in Review</p>
<h1>{"<br>".join(e(w) for w in name.split()) or "Year in Review"}</h1>
{f'<p class="who">{e(role)}</p>' if role else ""}
<div class="bands" aria-hidden="true">{bands}</div>
<p class="when">{e(when)}</p>
</header>
<main>
{md_to_html(md)}
{numbers}
</main>
<script type="application/json" id="wrapped-claims">{claims_json}</script>
</body>
</html>
'''


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--init", action="store_true", help="write a starter review.md if there isn't one")
    a = ap.parse_args(argv)
    cfgmod.safe_console()
    out = Path(cfgmod.expand(a.out_dir))
    try:
        cfg = cfgmod.load(out / "wrapped.toml")
    except (cfgmod.ConfigError, tomllib.TOMLDecodeError, OSError) as exc:
        print(f"review:   settings: {exc}")
        return 1
    if not cfg["outputs"]["review"]:
        print("review:   switched off (outputs.review = false in wrapped.toml), nothing built")
        return 0
    if not (out / "facts.json").is_file():
        print(f"review:   no facts.json in {out.as_posix()}: run run.py first")
        return 1
    try:
        facts = json.loads((out / "facts.json").read_text(encoding="utf-8"))
        answers = (json.loads((out / "answers.json").read_text(encoding="utf-8-sig"))
                   if (out / "answers.json").is_file() else {})
    except (json.JSONDecodeError, OSError, UnicodeDecodeError) as exc:
        print(f"review:   could not read facts.json or answers.json in {out.as_posix()}: {exc}")
        return 1
    source = out / "review.md"
    if a.init:
        if source.exists():
            print(f"review:   kept your existing {source.as_posix()}")
        else:
            source.write_text(starter(facts), encoding="utf-8", newline="\n")
            print(f"review:   wrote the section headings to {source.as_posix()}; the words are yours to add")
        return 0
    if not source.is_file():
        print(f"review:   no review.md in {out.as_posix()}: run with --init for the headings, then write it")
        return 1
    try:
        # utf-8-sig: Notepad and PowerShell 5.1 start the file with a byte order mark, which would hide the first heading
        md = source.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        print(f"review:   {source.as_posix()} is not saved as UTF-8. Save it as UTF-8 (in Notepad: Save as, "
              f"Encoding: UTF-8), then run again")
        return 1
    page = build(cfg, facts, answers, md)
    result = verify.verify(page, facts, answers, outside=False) if 'data-card="review_numbers"' in page else \
        {"ok": True, "claims": 0, "problems": []}
    for line in result["problems"]:
        print("PROBLEM", line)
    if not result["ok"]:
        print("review:   FAILED, the numbers page does not match facts.json; nothing written")
        return 1
    (out / "review.html").write_text(page, encoding="utf-8", newline="\n")
    print(f"review:   {(out / 'review.html').as_posix()} ({result['claims']} numbers checked, OK)")
    loose = unconfirmed_numbers(md, facts, answers)
    if loose:
        print(f"review:   {len(loose)} unconfirmed {plural(len(loose), 'number')} in your prose, in neither facts.json "
              f"nor answers.json: {', '.join(loose)}. Confirm each one, or mark it unconfirmed (a line with ⚠, or "
              f"under ## Unconfirmed). This check is partial: a number that happens to appear in the facts passes, "
              f"so read the numbers too.")
    found = browsermod.find_browser(cfg)
    try:
        printed = bool(found) and browsermod.print_pdf(found, out / "review.html", out / "review.pdf")
    except browsermod.OutputLocked as exc:
        print(f"pdf:      {exc}")
        return 1
    if printed:
        print(f"pdf:      {(out / 'review.pdf').as_posix()}")
    elif found:
        print("pdf:      the browser could not print it. Open review.html and use Print, then Save as PDF.")
    else:
        print("pdf:      no Chrome, Edge or Chromium found. Open review.html in any browser and use Print, "
              "then Save as PDF.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
