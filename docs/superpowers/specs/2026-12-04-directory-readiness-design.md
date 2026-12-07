# /wrapped 0.2: icon, Year in Review PDF, video and new cards

Date: 2026-12-04. Status: approved by Mikyla on 2026-12-07.

## Intent

The plugin is to be submitted to Anthropic's plugin directory (claude.ai/directory/manage, "Plugin bundle").
The README already promises three outputs, but only the story page exists. This round ships the missing pieces
(an icon, the Year in Review PDF, the video) and adds a set of fun cards from data the collectors already hold,
so the listing is honest and the first run is delightful.

## Goals

- A directory-ready icon, declared in `plugin.json`.
- `review.md` → branded PDF, with no installs for most people.
- A ~30 s 1080×1920 MP4 with an original synthesized score, as an opt-in extra.
- Eight additions to the story page (seven cards plus per-card images).
- README, `SKILL.md` and `config.example.toml` describe what actually ships. Version 0.2.0.

## Non-goals

- Submitting to the directory (Mikyla does that; it needs their claude.ai account).
- New data sources (GitHub API, issue trackers, calendars).
- Comparisons with other people ("top 1%"): there is no comparison data.

## Anti-goals (a failure even if it works)

- Any number on a card, in the PDF's numbers page or in the video that is not backed by `facts.json` or the
  person's own words.
- Any new read that weakens the hard limits (transcript text, `history.jsonl`, `.env`, settings values).
- The core `/wrapped` run needing anything beyond Python 3.11+ and git.
- Artwork, wording or music that imitates Spotify's or uses Anthropic/Claude marks.

## Constraints

- Scripts are stdlib-only. Playwright and ffmpeg are imported/called only inside `build_video.py`.
- Directory rules: `icon` is a `plugin.json` field holding a path inside the plugin; SVG and PNG are accepted;
  every file under 5 MiB and every non-image file under 256 KiB; README of 40+ words; LICENSE present.
  Icon dimensions are not documented.
- `claude plugin validate . --strict` must still pass (the `icon` field is accepted from Claude Code 2.1.281;
  this machine has 2.1.337).
- CI runs on Windows, macOS and Linux with no browser or ffmpeg guaranteed: tests that need them skip cleanly.
- Development and testing use only the fictional fixtures from `examples/make_fixtures.py`. Nothing is run on
  real repos or a real `~/.claude`.
- Every number on a card goes through `Claims.show()` and `verify.py` must pass, as today.

## Approaches

Considered for how the PDF and video get rendered:

- **A. Split (chosen by Mikyla).** The PDF prints through a Chrome, Edge or Chromium already on the machine
  (`--headless --print-to-pdf`). Only the video needs Playwright + ffmpeg. The PDF works for nearly everyone
  with no installs; the video stays opt-in.
- **B. Playwright + ffmpeg for both**, as the README said. One code path, but a ~300 MB install just for a PDF.
- **C. No installs at all**, video recorded in the browser from a button. Produces a WebM, needs a manual
  step, and is not reproducible.

## Design

### 1. Icon

- `assets/icon.svg` (source, hand-written) and `assets/icon.png` (512×512, rendered from the SVG with headless
  Chrome). `plugin.json` gets `"icon": "./assets/icon.png"`. *(My call: PNG is the declared file because it
  renders identically everywhere; 512 px because the docs give no size.)*
- Look *(my call, to be shown to Mikyla as an image before it is committed)*: a rounded square in the ember
  near-black, the story page's progress ticks along the top, and three stacked flat bands (orange, violet,
  cream) of growing width, echoing the "top genres" card. No letters, no logos, legible at 32 px.
- *Amended 2026-12-07:* the chosen design is a cream gift tag with a terminal prompt (`>_`) on an orange field,
  replacing the bands design above.

### 2. Year in Review PDF

- New `scripts/build_review.py`:
  `python build_review.py --out-dir <out>` reads `<out>/review.md`, `facts.json` and `wrapped.toml`, writes
  `review.html` and, when a browser is found, `review.pdf`.
- `--init` writes a starter `review.md` when none exists: the section headings already listed in `SKILL.md`
  step 5, with empty bodies. It never overwrites an existing file. The prose is still written in the skill
  conversation, in the person's words, with ⚠ on anything unconfirmed.
- Markdown is converted by a small stdlib converter supporting the subset the review uses: headings,
  paragraphs, bold/italic, inline code, links, ordered/unordered lists, tables, block quotes, rules.
  Everything is HTML-escaped; raw HTML in the source is shown as text.
- Layout: Letter by default, `review.paper = "A4"` to switch; cover block with name, role/team and window in
  the brand theme; body in dark-on-white for printing; page numbers; brand colours only for headings and rules.
- **By the numbers** page: generated from `facts.json` through `Claims`, appended after the prose, and checked
  by the verifier the same way as cards. *(My calls.)* Contents: commits, repos, active days, longest streak,
  commits per project, share of commits touching tests and, when Claude usage is on, sessions and commits
  co-written with Claude. No tokens, tools or loose ends: those are for the fun page. It follows the same
  privacy settings as the cards (`repo_names`, `teammates`). Names in the prose are the person's own writing
  and are left alone.
- Prose numbers: the builder lists every number in the prose that does not match a value in `facts.json` or
  `answers.json` as "unconfirmed numbers" in its console output. It is a prompt for the person to confirm,
  not a failure. *(My call: prose is the person's own words, so it cannot be a hard failure.)*
- Browser discovery, shared in a new `scripts/browser.py`: `outputs.browser` setting, then `WRAPPED_BROWSER`,
  then standard install paths per OS, then names on `PATH` (chrome, google-chrome, chromium, msedge).
  No browser: keep `review.html` and print one line telling the person to open it and use Print → Save as PDF.

### 3. Video

- New `scripts/build_video.py`: `python build_video.py --out-dir <out>` → `<out>/wrapped.mp4`.
  If Playwright or ffmpeg is missing it prints the exact install commands and exits non-zero without a traceback.
- Playwright drives the installed Chrome or Edge first (`channel`), falling back to its bundled Chromium, so
  most people only need `pip install playwright` plus ffmpeg. *(My call.)*
- **Film mode** in the page: `wrapped.html?film=1` hides the progress bar and buttons, fills a 1080×1920
  viewport with one card, and exposes `window.__film(t)` that puts the page in its exact state at time `t`
  (which card, how far through its entrance). Entrance animations are scrubbed, not played, so every frame is
  reproducible.
- Rendering is frame by frame at 30 fps: set `t`, screenshot, pipe to ffmpeg. H.264, yuv420p, AAC, `+faststart`.
  *(Rejected: Playwright's live screen recording, which drops frames and differs between runs.)*
- Cards in the video: `video.cards`, default the highlights (intro, total, projects, genres, busiest_month,
  clock, claude, instruments, persona, summary). Cards that were skipped drop out and the time is shared
  among the rest. *(My call: all 20 cards in 30 s would be 1.5 s each, too fast to read.)*
- Score: `scripts/score.py`, stdlib only (`wave`, `math`, `random`). An original chord loop, bass, arpeggio and
  soft kick; `video.seed` makes the WAV identical on every run. `video.music = false` gives a silent video.
- Timing *(my call)*: `video.seconds` is exact and every card gets the same time. Each card lasts a whole
  number of beats, and the tempo is whichever value in 90–120 bpm makes that true (10 cards in 30 s is 3 s
  each: 5 beats at 100 bpm). If no tempo in the range fits, the range widens to 80–130 before the length
  is touched. Card changes land on a beat, not necessarily on a bar line.
- The video is a release gate for 0.2.0: it is listed in the README only once it has been rendered from the
  fixtures on this machine and watched. If that cannot happen, the README labels it experimental.
  Amended 2026-12-07: the owner reviewed the video and chose to ship it without the experimental label.
- The video shows only what the verified page shows; `build_video.py` refuses to run if `verify` fails.

### 4. New cards

All are skipped, with a reason, when their data is missing or switched off. Any derived number is computed in
the collectors or `merge_facts.py` so it has a `facts.json` path. `SCHEMA_VERSION` becomes 2.

| Key | Card | Source | New facts needed |
|---|---|---|---|
| `clock` | Night owl / early bird label, weekday bars, weekend share | git `by_hour`, `by_weekday` | day-part shares, weekend share, top weekday |
| `streak` | Longest commit streak and longest Claude Code sitting | git streak; Claude sessions | active minutes of the longest session, with gaps over 30 min not counted |
| `instruments` | Top five tools as a ranked list | `claude.top_tools` | MCP tools grouped per server |
| `models` | Share of the year per model, as bands | `claude.models` | none |
| `tokens` | Output tokens in human terms (novels, or pages below one novel) | `claude.tokens` | the converted figure and the stated rate |
| `unreleased` | Unmerged branches, unpushed commits, uncommitted files | repo `loose_ends` | totals across repos |
| `setup` | Counts of skills, agents and commands; first → last Claude Code version | `claude.config`, versions | counts |

My calls on these:

- Clock label: commits are split into four day-parts, early (5 am to 9 am), day (9 am to 5 pm), evening (5 pm
  to 9 pm) and night (9 pm to 5 am). The label is the day-part with the most commits compared with an even
  spread across its hours, so a long working day does not always win: Early bird, Nine-to-fiver, Evening
  shift, Night owl. The fine print states the hours. The persona card's time word switches to the same fact,
  so the two cards can never disagree.
- The `streak` card shows the session with the most active minutes (gaps over 30 min not counted), because a
  resumed session can span days; the fine print says how it is measured.
- `tokens` states its conversion in the fine print (about 120,000 tokens per novel, 330 per page). The rate is
  a fact with a path so the verifier covers it.
- Privacy: `unreleased` and `setup` show counts only, never branch, skill or agent names. With
  `repo_names = "alias"`, MCP server names on `instruments` are shown as "MCP server 1", "MCP server 2".
- Model names are the model IDs tidied mechanically (prefix and date suffix removed); no name is invented.
- Default order: intro, total, projects, genres, busiest_month, clock, streak, glow_up, quality, claude,
  instruments, models, tokens, setup, collaborator, biggest_hit, unreleased, tracklist, persona, summary.

**Card images.** New `scripts/export_cards.py` writes `<out>/cards/NN-key.png` (1080×1920) by screenshotting
film mode with the discovered browser. `run.py` runs it when `outputs.card_images = true` (default) and a
browser exists; otherwise it says so in one line. *(My call: a script instead of an in-page "save" button,
because turning live HTML into an image inside the page is unreliable without a library.)*

### 5. Wiring and docs

- `run.py` stays the one command for the page (and card images). The PDF and video are separate commands that
  the skill runs only when asked, so a plain `/wrapped` stays fast. `outputs.review` and `outputs.video` stay
  (default `true`) and mean "offer this extra": set to `false`, the skill does not offer it and the builder
  exits with a one-line explanation. `run.py` never builds either.
- `SKILL.md` steps 5 and 6 are rewritten for the shipped builders; the "not shipped yet" lines go.
- README: status note removed, requirements corrected (PDF needs only an installed browser), icon shown,
  new cards listed. `config.example.toml`: new card keys, `[review] paper`, `video.cards`,
  `outputs.browser`, `outputs.card_images`.
- `examples/`: fixtures extended to feed the new cards; `sample_wrapped.html` regenerated; a sample card PNG
  for the README.
- Tests: Markdown converter, browser discovery, score determinism (same seed → same bytes), film timeline
  maths, each new card built and skipped, new derived facts, privacy behaviour of `instruments`, `unreleased`
  and `setup`. Browser- and ffmpeg-dependent tests skip when the tool is absent.

## Left to the builder

- Exact visual layout of each new card, within the existing CSS vocabulary (`.ranks`, `.bands`, `.months`,
  `.stats`).
- The music itself (key, tempo within 90–120 bpm, timbre).
- Internal structure of the Markdown converter and of film mode.
- Wording of card copy, in the existing voice.

## Needs Mikyla

- Approval to install Playwright (`pip install playwright`) and ffmpeg on this machine to build and test the
  video. Without it, the video code can be written and unit-tested but not rendered here.
- A look at the icon before it is committed.

## Amendments after approval

- 2026-12-07: `claude plugin validate . --strict` (2.1.337) now documents the icon: a square PNG or JPEG, 512 to
  2048 px, under 2 MB; SVG and WebP are not accepted, and the file becomes the listing icon only the first time
  the plugin is saved or submitted. The chosen 512 px PNG already fits. `assets/icon.svg` stays as the source.
- 2026-12-07: the same command fails on `main` today (no icon, no marketplace description). Both are fixed here.
