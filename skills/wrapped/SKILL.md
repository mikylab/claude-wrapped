---
name: wrapped
description: Use when someone wants a recap of their year of work (a tap-through "wrapped" story page and video, and/or a formal Year in Review PDF) built from their git commits and Claude Code usage, or types /wrapped.
argument-hint: "[configure [name value] | check | video | help]"
allowed-tools:
  - Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/autoconfig.py" *)
  - Bash(python "${CLAUDE_SKILL_DIR}/scripts/autoconfig.py" *)
  - Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/settings.py" *)
  - Bash(python "${CLAUDE_SKILL_DIR}/scripts/settings.py" *)
  - Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/run.py" *)
  - Bash(python "${CLAUDE_SKILL_DIR}/scripts/run.py" *)
  - Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/build_review.py" *)
  - Bash(python "${CLAUDE_SKILL_DIR}/scripts/build_review.py" *)
  - Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/build_video.py" *)
  - Bash(python "${CLAUDE_SKILL_DIR}/scripts/build_video.py" *)
  - Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/collect_git.py" --dry-run *)
  - Bash(python "${CLAUDE_SKILL_DIR}/scripts/collect_git.py" --dry-run *)
  - Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/collect_claude.py" --dry-run *)
  - Bash(python "${CLAUDE_SKILL_DIR}/scripts/collect_claude.py" --dry-run *)
---

The person typed: `/wrapped $ARGUMENTS`

## Commands

| They type | What you do |
|---|---|
| `/wrapped` | **Make it.** Run steps 1 and 2 back to back with no question in between, then steps 3 and 4. |
| `/wrapped configure` | **Change settings.** Run step 1 only, show the summary, and walk through what they want to change (identities, repos, window, privacy preset, theme, cards). Don't build unless they ask. |
| `/wrapped configure <name> <value>` | **Change one setting now.** Run `python3 "${CLAUDE_SKILL_DIR}/scripts/settings.py" set <name> <value>` and show its output. No questions, no build. Names: `preset`, `theme`, `open`, `card-images`, `paper`, `video-seconds`, `music`. A bare `strict` or `standard` (e.g. `/wrapped configure strict`) means `preset <that>`: run `settings.py set strict`. `open` is the auto-open setting (`open on` / `open off`), not a preset. |
| `/wrapped check` | **Show what would be read.** If `<out>/wrapped.toml` is missing, run step 1 first. Then run `python3 "${CLAUDE_SKILL_DIR}/scripts/collect_git.py" --dry-run --config <out>/wrapped.toml` and `python3 "${CLAUDE_SKILL_DIR}/scripts/collect_claude.py" --dry-run --config <out>/wrapped.toml` (keep `--dry-run` first) and summarise. Read nothing else, build nothing. |
| `/wrapped video` | **Make the video.** If `<out>/facts.json` or `<out>/wrapped.html` is missing, run step 2 first. Then run step 6 and give the `.mp4` as a clickable Markdown link from its `link:` line. If it prints install steps for Playwright or ffmpeg, pass them on. |
| `/wrapped help` | **Show settings and commands.** Run `python3 "${CLAUDE_SKILL_DIR}/scripts/settings.py" show` and show its output as it is. No questions. |

Anything else after `/wrapped` is a plain-language request: do what it asks within these rules.

# /wrapped: your year, wrapped

You turn a person's year of work into a Wrapped story page with a PNG per card, and, when they ask, a formal Year in
Review (HTML and PDF) and a short video. Every number must come from `facts.json` or from the person's own words.

**It works out of the box.** Plain `/wrapped` detects everything and builds straight away, with no questions.
Only stop to ask when detection reports `problems`, or when the person's own rules forbid you from running a step.
Changing settings is what `/wrapped configure` is for.

Scripts live in `${CLAUDE_SKILL_DIR}/scripts`. Run them with `python3`, but **on Windows use `python`**: there
`python3` is often a Microsoft Store placeholder that opens the Store instead of running anything. The core needs
Python 3.11+ and git, nothing else; card images and the PDF use a Chrome, Edge or Chromium already installed, and
only the video needs more (Playwright and ffmpeg, step 6). Every setting is documented in
`${CLAUDE_SKILL_DIR}/config.example.toml`.

`allowed-tools` above lets `autoconfig.py`, `settings.py`, `run.py`, `build_review.py` and `build_video.py` run
without a permission prompt while `/wrapped` runs. The person's own deny rules, hooks and CLAUDE.md rules still
win over that; when one blocks a step, follow the "own rules win" ground rule below.

## Ground rules (never break these)

- **Read-only.** Never commit, push, open PRs, change branches or write inside the person's repos.
- **Never open** `.env` files, credentials, keys, `~/.claude/history.jsonl`, or transcript contents. Don't `cat`,
  `head` or `Read` any transcript or data file yourself: only the collectors touch them, and only their aggregate
  JSON comes back to you.
- **The person's own rules win.** If their CLAUDE.md, a hook or a permission denial says you may not run something
  on their data, don't work around it. Give them the one command to run themselves (prefixed with `!`) and continue
  from the output files. If what is blocked is reading their Claude Code session files, the other choice is to
  leave Claude usage out: `privacy.claude_usage = false` in `wrapped.toml`, or `run.py --no-claude` for one run.
- **No individual records in outputs.** Aggregates and project descriptions only.
- **Never invent** metrics, quotes, outcomes or dates. A card with no data is skipped, not filled in.
- **Respect the privacy settings.** If `repo_names = "alias"` or `teammates = "hidden"`, don't reintroduce real names.

## Flow

### 1. Detect

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/autoconfig.py"
```

This writes `~/wrapped/<year>/wrapped.toml` (kept if it already exists) and prints a summary. It finds the person's
name and emails from `git config`, their repos from the folders they've used Claude Code in (folder names only, no
transcript is opened), and uses the current calendar year (the previous one in January and February).

**Plain `/wrapped`:** if `problems` is empty, say in one line what was detected (name, window, number of repos,
preset) and go straight to step 2. Don't ask for confirmation; they can run `/wrapped configure` afterwards.

**`/wrapped configure`:** show the summary as a short list, then ask what they'd like to change:

- name and the git identities that will count as "you"
- the date window
- the repos (names), and that anything can be dropped
- privacy preset `standard`: real repo names, teammates' names, Claude usage as metadata only
- what is never read: `.env`/credentials, transcript text, `history.jsonl`

Edit `wrapped.toml` for them (repos, identities, window, `privacy.preset`, `brand.theme`, `outputs.cards`) and show
the changed lines. Only ask follow-ups about what they raised. End by telling them to type `/wrapped` to build,
and that next time single settings can be changed in one go, e.g. `/wrapped configure strict` or
`/wrapped configure theme blueprint` (`/wrapped help` lists them all).

In either mode:

- If the summary lists `problems` (no identity or no repos found), ask only for the missing piece. When no git
  identity is configured, the summary includes `authors_seen`: offer "the ones marked looks_like_you" as the
  default and always include a "let me pick" option that lists every author so they can include or drop each one.
  Say where each identity came from (the repos' commit history). Write the chosen emails to `identity.emails`.
- Commits authored under Claude's own name (`claude_authored_commits`) are never added to the person's total and
  never shown as a collaborator. Mention the count; don't guess whose sessions made them.
- Suggest `privacy.preset = "strict"` once, in one line, if they mention sharing publicly.

### 2. Build

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/run.py"
```

One command: collects git and Claude Code facts, writes `facts.json`, builds `wrapped.html`, verifies every
number on it, and saves one 1080x1920 PNG per card to `<out>/cards/`, plus `persona-square.png` and
`teammate-square.png` (1080x1080). It prints counts only, and a `persona:` line with the animal and the three
measures that picked it (share on busiest days, share in one repo, files per commit), and a `nerd:` line with the
id of the fact on the cover and how many facts fired. The deck opens on the `{/wrapped}` cover (logo, persona,
weekly graph, key stats, top projects and tools, and the rarest nerd-out fact); the **Nerd stats** card, just
before the summary, lists the top five facts. A custom `outputs.cards` list doesn't gain `nerd` by itself: add
`"nerd"` before `"summary"` if they want it. When the page
verifies it prints a `link:` line (a `file:///` URL) and opens the page in the default browser (`outputs.open =
false`, or `--no-open` for one run, turns that off). Pass `--out-dir` if step 1 used a different folder,
`--no-card-images` to skip the PNGs. If it prints `FAILED` or `PROBLEM`, fix the cause and rerun; never hand over a
page that didn't verify.

Card images use a Chrome, Edge or Chromium already installed (`outputs.browser` or `WRAPPED_BROWSER` points at a
specific one). If none is found it prints one line saying so; that is not a failure, the page is fine. Never tell
them to install a browser for this.

### 3. Attribution check (required, never skip, keep it short)

From `facts.json`, show one compact table:

| Project | Your commits | Mostly | Others who committed |
|---|---|---|---|

Ask one question: **"Does this look right?"** Others' commits are never merged into the person's. If they correct
something (a missing identity, a repo that isn't theirs), fix `wrapped.toml` and rerun step 2. If a repo shows
many commits by "others" under a name that looks like the person, point it out: it is probably a second identity.

### 4. Hand over, then offer extras

Give the page as a clickable Markdown link built from the `link:` line, e.g. `[Open your Wrapped](file:///…/wrapped.html)`
(say it has already opened in their browser, unless `outputs.open` is off, `--no-open` was passed, or it printed an
`open:` line saying it couldn't; adding `#5` to the link opens on card 5).
Give the folder path too, mention the card images in `<out>/cards/` if they were made, and list any skipped cards with what would fill them.
If the square images were made, say `persona-square.png` and `teammate-square.png` are the ones to post in a
Teams channel or chat: they show numbers only, never a repo name or their principle. Then offer, in one short
list, the optional extras. Don't ask for them up front. Leave out the Year in Review if `outputs.review = false`
and the video if `outputs.video = false`:

- **A formal Year in Review** (step 5): a Markdown source, an HTML page and a PDF.
- **A short video** (step 6).
- **Three cards in their own words** (never write these yourself; suggest candidates from `facts.json` such as ADR
  titles, and let them choose). Save to `<out>/answers.json`, rerun step 2:
  ```json
  {
    "glow_up": {"label": "what improved", "before": "40 min", "after": "6 min"},
    "biggest_hit": {"title": "the headline launch", "detail": "one sentence on what it did"},
    "principle": "a standing principle from their own decisions, in their words"
  }
  ```
- **Look:** `brand.theme` = `editor` (the default, "Editor night"), `foil`, `blueprint` or `graphite`, or single colour
  overrides (`primary` is the highlight, `accent` the logo braces and frame, `ink` the card background, `paper` the
  text). The old names `ember`, `terminal`, `neon` and `forest` still load.
- **Cards:** cut or reorder with `outputs.cards`.
- **Role and team** on the cover, a different date window, more repos.
- **Save defaults** for next year to `~/.claude/wrapped/config.toml`.

Never edit numbers in `wrapped.html` by hand: change the settings or answers and rerun.

### 5. Year in Review (only if asked)

Needs step 2 to have run. Ask for audience (manager, committee, team), teammates' full names and milestones git
can't see.

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/build_review.py" --out-dir <out> --init
```

`--init` writes the section headings to `<out>/review.md` (and keeps any `review.md` that already exists). Fill it
in with the person: Year in Summary; Delivered This Year; one section per major project (what it is, key
contributions, Impact, Status); optional R&D Highlights (question → what was tested → what was found); Professional
Growth. First person, plain language, no inflated claims. Use only numbers from `facts.json` or their own words, and
mark anything unconfirmed with ⚠ and list it at the end. Then build it:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/build_review.py" --out-dir <out>
```

This writes `review.html` and `review.pdf` (paper size from `review.paper`: `Letter` or `A4`), checks the numbers
page against `facts.json`, and lists any number in the prose that is in neither `facts.json` nor `answers.json`:
confirm each with the person or mark it unconfirmed (put ⚠ on its line, or move it under `## Unconfirmed`;
marked numbers are not listed again), then rebuild. That check lists only numbers that appear nowhere in the
facts, so small numbers (hours, days, versions) may pass unflagged: read the numbers yourself too.
The PDF uses an installed Chrome, Edge or
Chromium; with none found it says so in one line and `review.html` is still written (Print, then Save as PDF).
Never write the prose for them unprompted, and never edit `review.html` by hand.

### 6. Video (only if asked)

Only if they ask, and only if `outputs.video` is not `false`. It needs step 2 to have run, and the page must still
verify against `facts.json`; if it doesn't, nothing is rendered and the script says to rerun step 2.

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/build_video.py" --out-dir <out>
```

Writes `<out>/wrapped.mp4`: 1080x1920, `video.seconds` long (default 30), with an original synthesized score
(`video.music = false` for silent), from the cards in `video.cards` (any skipped on the page drop out). If no tempo
fits `video.seconds` exactly it uses the nearest length that does and says so. It prints a `link:` line (a `file:///` URL):
give it as a clickable Markdown link, e.g. `[Watch your Wrapped](file:///…/wrapped.mp4)`. It also opens the video
unless `outputs.open = false` (`--no-open` skips that once). It needs Playwright and ffmpeg, which nothing
else does. If either is missing the script prints the install steps: pass those on, and don't treat it as a
failure of the rest. They are `python3 -m pip install playwright` (`python` on Windows; plus `python -m playwright install chromium` only when
there is no Chrome or Edge), and ffmpeg via `winget install Gyan.FFmpeg` (Windows), `brew install ffmpeg` (macOS)
or `sudo apt install ffmpeg` (Linux, or the system's package manager). `WRAPPED_FFMPEG` can point at a specific
ffmpeg.

### 7. Before you finish

State what the page does not cover: what is in uncommitted or unpushed work, beyond the counts on the Open
branches card (`loose_ends` in `facts.json`), repos not included, work done outside git. If step 2 printed a
`claude:` line, pass it on in one sentence: Claude Code deletes sessions after `cleanupPeriodDays` (30 days by
default), so the Claude cards start on that date, and adding `"cleanupPeriodDays": 400` to
`~/.claude/settings.json` keeps a full year for next time. Offer to make that change; don't make it unasked. Show the `privacy_manifest` in one or two lines (preset, repos skipped (by reason only when aliases are on),
redactions applied).
