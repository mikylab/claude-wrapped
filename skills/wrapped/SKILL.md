---
name: wrapped
description: Use when someone wants a recap of their year of work (a Spotify Wrapped-style story page and video, and/or a formal Year in Review PDF) built from their git commits and Claude Code usage, or types /wrapped.
argument-hint: "[configure | check]"
---

The person typed: `/wrapped $ARGUMENTS`

## Commands

| They type | What you do |
|---|---|
| `/wrapped` | **Make it.** Run steps 1 and 2 back to back with no question in between, then steps 3 and 4. |
| `/wrapped configure` | **Change settings.** Run step 1 only, show the summary, and walk through what they want to change (identities, repos, window, privacy preset, theme, cards). Don't build unless they ask. |
| `/wrapped check` | **Show what would be read.** Run `collect_git.py --dry-run` and `collect_claude.py --dry-run` with `--config <out>/wrapped.toml` and summarise. Read nothing else, build nothing. |

Anything else after `/wrapped` is a plain-language request: do what it asks within these rules.

# /wrapped: your year, wrapped

You turn a person's year of work into a Wrapped story page (and, in later versions, a short video and a formal Year
in Review). Every number must come from `facts.json` or from the person's own words.

**It works out of the box.** Plain `/wrapped` detects everything and builds straight away, with no questions.
Only stop to ask when detection reports `problems`, or when the person's own rules forbid you from running a step.
Changing settings is what `/wrapped configure` is for.

Scripts live in `${CLAUDE_SKILL_DIR}/scripts`. Run them with `python3` (or `python` on Windows); they need Python
3.11+ and git, nothing else. Every setting is documented in `${CLAUDE_SKILL_DIR}/config.example.toml`.

## Ground rules (never break these)

- **Read-only.** Never commit, push, open PRs, change branches or write inside the person's repos.
- **Never open** `.env` files, credentials, keys, `~/.claude/history.jsonl`, or transcript contents. Don't `cat`,
  `head` or `Read` any transcript or data file yourself: only the collectors touch them, and only their aggregate
  JSON comes back to you.
- **The person's own rules win.** If their CLAUDE.md, a hook or a permission denial says you may not run something
  on their data, don't work around it. Give them the one command to run themselves (prefixed with `!`) and continue
  from the output files.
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
transcript is opened), and uses the current calendar year.

**Plain `/wrapped`:** if `problems` is empty, say in one line what was detected (name, window, number of repos,
preset) and go straight to step 2. Don't ask for confirmation; they can run `/wrapped configure` afterwards.

**`/wrapped configure`:** show the summary as a short list, then ask what they'd like to change:

- name and the git identities that will count as "you"
- the date window
- the repos (names), and that anything can be dropped
- privacy preset `standard`: real repo names, teammates' names, Claude usage as metadata only
- what is never read: `.env`/credentials, transcript text, `history.jsonl`

Edit `wrapped.toml` for them (repos, identities, window, `privacy.preset`, `brand.theme`, `outputs.cards`) and show
the changed lines. Only ask follow-ups about what they raised. End by telling them to type `/wrapped` to build.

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

One command: collects git and Claude Code facts, writes `facts.json`, builds `wrapped.html` and verifies every
number on it. It prints counts only. Pass `--out-dir` if step 1 used a different folder. If it prints `FAILED` or
`PROBLEM`, fix the cause and rerun; never hand over a page that didn't verify.

### 3. Attribution check (required, never skip, keep it short)

From `facts.json`, show one compact table:

| Project | Your commits | Mostly | Others who committed |
|---|---|---|---|

Ask one question: **"Does this look right?"** Others' commits are never merged into the person's. If they correct
something (a missing identity, a repo that isn't theirs), fix `wrapped.toml` and rerun step 2. If a repo shows
many commits by "others" under a name that looks like the person, point it out: it is probably a second identity.

### 4. Hand over, then offer extras

Give the path to `wrapped.html` (open in a browser; `wrapped.html#5` opens on card 5) and list any skipped cards
with what would fill them. Then offer, in one short list, the optional extras. Don't ask for them up front:

- **Three cards in their own words** (never write these yourself; suggest candidates from `facts.json` such as ADR
  titles, and let them choose). Save to `<out>/answers.json`, rerun step 2:
  ```json
  {
    "glow_up": {"label": "what improved", "before": "40 min", "after": "6 min"},
    "biggest_hit": {"title": "the headline launch", "detail": "one sentence on what it did"},
    "principle": "a standing principle from their own decisions, in their words"
  }
  ```
- **Look:** `brand.theme` = `ember`, `forest`, `terminal` or `neon`, or single colour overrides.
- **Cards:** cut or reorder with `outputs.cards`.
- **Role and team** on the intro card, a different date window, more repos.
- **Save defaults** for next year to `~/.claude/wrapped/config.toml`.

Never edit numbers in `wrapped.html` by hand: change the settings or answers and rerun.

### 5. Year in Review (only if asked)

The PDF builder is not shipped yet. If they want the formal review, ask for audience (manager, committee, team),
teammates' full names and milestones git can't see, then write `<out>/review.md`: Year in Summary; Delivered This
Year; one section per major project (what it is, key contributions, Impact, Status); optional R&D Highlights
(question → what was tested → what was found); Professional Growth. First person, plain language, no inflated
claims. Mark anything unconfirmed with ⚠ and list it at the end.

### 6. Video

Not shipped yet. Say it's coming in a later version.

### 7. Before you finish

State what the page does not cover: uncommitted or unpushed work (`loose_ends` in `facts.json`), repos not
included, work done outside git. Show the `privacy_manifest` in one or two lines (preset, repos skipped,
redactions applied).
