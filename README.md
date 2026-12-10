# /wrapped

<img src="assets/icon.png" width="96" alt="The /wrapped icon: {/} in violet and mint on a dark navy square">

**Status:** 0.4.1 is a beta, installed from GitHub (commands under [Install](#install)).

Your year of work, wrapped. A Claude Code plugin that turns your git history and Claude Code usage into:

1. **A Wrapped story page.** A tap-through, phone-shaped HTML deck of up to 22 cards, opening on a `{/wrapped}` cover, plus one 1080×1920 PNG per
   card to share, and square images of your code personality and ideal teammate. See the sample: [`examples/sample_wrapped.html`](examples/sample_wrapped.html), built from
   invented data.
2. **A formal Year in Review.** An editable Markdown source (`review.md`) plus a branded HTML page and PDF, for a
   manager, a committee or your team. You write the words; every number on it is checked against your facts.
3. **A short vertical video.** 1080×1920, 30 s by default, of the highlight cards, with an original synthesized
   score.

Type `/wrapped` in Claude Code. It detects your name, repos and year, collects aggregate facts, builds the page,
then **asks you to confirm attribution**. Every number comes from your data or your own words. The Year in Review
and the video are built only when you ask, so a plain `/wrapped` stays fast.

| Command | What it does |
|---|---|
| `/wrapped` | Detects everything and builds your Wrapped, no questions, then opens it |
| `/wrapped configure` | Change identities, repos, dates, privacy preset, theme or cards, in a short conversation |
| `/wrapped configure <name> <value>` | Changes one setting at once, without building, e.g. `/wrapped configure strict` or `theme blueprint`. Names: `preset`, `theme`, `open`, `card-images`, `paper`, `video-seconds`, `music` |
| `/wrapped check` | Shows exactly what would be read, without reading it |
| `/wrapped video` | Makes the video (needs Playwright and ffmpeg) |
| `/wrapped help` | Lists your settings and every command |

![A sample {/wrapped} cover, built from invented data: the logo and year, a Methodical Pipeline Builder persona with an ant in a hard hat, a graph of commits per week with the busiest week picked out, three key stats, top projects and tools, and a nerd-out fact](examples/sample_card.png)

## What's new in 0.4.1

Fixes from a review of 0.4:

- **Correct counts.** A squash-merged or rebase-merged branch that is still around (locally or as `origin/…`) no
  longer counts its commits a second time. On git older than 2.31 (Ubuntu 20.04, RHEL 8) every repo is read, not
  only the first. Claude Code days and streaks count every day a resumed session was used. Subagent transcripts
  now count, a reply's tokens use its final count, and prompts are only what you typed (not subagent briefs,
  compaction summaries or command output). `longest_session_minutes` (wall clock) is gone from `facts.json`;
  `longest_sitting` was already what the page shows.
- **The number check is stricter.** A number shown twice on a card needs two claims, a claimed number must be on
  the card as a whole number (a "1" no longer matches inside "312"), and a number outside every card fails.
- **No "0%" beside "1 commit".** A small share shows as "under 1%" and nearly all as "over 99%".
- **Windows-friendly files.** `wrapped.toml`, `answers.json` and `review.md` saved with a byte order mark (Notepad,
  PowerShell 5.1) load; a typo in `answers.json` or a `review.md` not saved as UTF-8 is one line, not a traceback.
- **Settings.** `emails = "me@x.com"` where a list belongs is an error that shows the fix, instead of a silent
  zero.
- **Year in Review.** A number marked ⚠ or under `## Unconfirmed` is not listed again; numbers in `~~~` code blocks
  are ignored.
- **Privacy.** A Claude Code session in your home folder, or with no working folder, is kept as "Other folders",
  so your user name or a whole path never becomes a project name.

## What's new in 0.4

- **A new first page.** The cover shows the `{/wrapped}` logo, your code personality, a graph of your commits week by
  week, three key stats, your top 5 projects and tools, and one nerd-out fact. It is built to look the same in a
  feed or a chat, and to be clearly yours.
- **Nerd-out facts.** Small, true, playful facts about your year ("31 commits on Friday afternoons after 4 pm.
  Brave."), each with a rarity. The rarest one that is true for you goes on the cover. A new **Nerd stats** card
  lists your top five. See [Nerd-out facts](#nerd-out-facts).
- **A new look.** Every card now has a dark "Editor night" panel inside a coloured frame, with one highlight per
  card. Three more palettes change only the colours. See [Palettes](#palettes).
- **Code-first card names.** Top genres is now Top languages, Tracklist is Commit log, Biggest hit is Biggest ship,
  Unreleased work is Open branches and Glow-up is Before and after. The settings keys and `answers.json` keys are
  unchanged.
- **A new icon**, the `{/}` mark.
- `facts.json` is now schema 4: weekly commit counts and the inputs for the facts, all aggregates. With an older
  `facts.json` the cover leaves out its graph and fact, and the Nerd stats card is skipped; rerun to add them.
- `run.py` prints a `nerd:` line with the cover fact and how many facts fired.
- **If you set `outputs.cards` (or `video.cards`) yourself,** the new Nerd stats card is not added for you. Add
  `"nerd"` to the list, before `"summary"`, e.g. `cards = ["intro", "total", "persona", "nerd", "summary"]`.
  The default order already has it.
- Old theme names still load: `ember`, `terminal` and `neon` use Editor night, and `forest` uses Graphite and mint.
  Your own colour overrides still work (see [Palettes](#palettes)).

## What's new in 0.3

- **Your code personality.** The persona card is now a holo trading card: an animal picked by how you work, wearing
  gear for what you work on, coloured by when you work, with a 24-hour strip and five stat bars. See
  [Your code personality](#your-code-personality).
- **Your ideal teammate.** A new card right after it: the persona that fills your gaps, and why, with a number.
- **Square images for posting.** `cards/persona-square.png` and `cards/teammate-square.png` (1080×1080) are made
  for a Teams channel or chat.
- The principle you give (`principle` in `answers.json`) moves to the summary card, so the card you post shows
  only numbers.
- `facts.json` is now schema 3: new totals `median_files_per_commit`, `commits_touching_docs`, `docs_commit_share`,
  and a `persona` section. With an older `facts.json` the two persona cards are skipped; rerun to add them.

## What's new in 0.2.2

- Runs on Python 3.11 again (0.2 and 0.2.1 needed 3.12 or later, though they asked for 3.11).
- `timezone = "UTC"` works on Windows without installing `tzdata`.

## What's new in 0.2.1

Fixes from a review of the 0.2 beta:

- **Correct counts.** Commits are no longer counted twice across clones and worktrees; stash and git-notes entries
  no longer count as your commits; a commit with an older one after it in history (after a rebase or
  cherry-pick) is no longer skipped; Claude Code token, turn and model totals count each reply once (they were
  inflated).
- **No tracebacks.** A repo git can't read is skipped with a reason; a missing git, a bad setting, a time zone
  your Python can't find, or an output file open in another program each print one line saying what to do.
- **Privacy.** Under repo aliases, real repo, branch, skill and agent names no longer reach `facts.json`; a
  Claude Code session that moves into a subfolder of an excluded repo stays excluded; `audience = "social"` now
  picks the strict preset as documented.
- **Smaller fixes.** Space on a focused button presses it; reduced motion is respected; long free text shrinks
  to fit; Year in Review Markdown handles numbered lists, `C#` in headings and fenced code; headless Chrome no
  longer waits on a keychain prompt; more than 26 repos alias as Project AA, AB and so on.

## What's new in 0.2

- Seven new cards: clock, streak, instruments, models, tokens, setup and unreleased.
- One 1080×1920 PNG per card, saved to `cards/`.
- The Year in Review: `review.md` you write, built into an HTML page and a PDF.
- The video, made with `/wrapped video`.
- The page opens in your browser after a build, and a `link:` line points to it.
- Quick commands: `/wrapped configure <name> <value>`, `/wrapped help` and `/wrapped video`.
- Two privacy presets, `strict` and `standard`. A settings file that says `open` loads as `standard`.
- A plugin icon.
- The plugin's own scripts run without a permission prompt (see [Permissions and your own rules](#permissions-and-your-own-rules)).

## The cards

In order, when there is data for them (a card with no data is skipped, never filled in): the **cover**, total
commits, top projects, top languages, busiest month, **clock** (when in the day and week you commit), **streak**
(longest run of days, and your longest Claude Code sitting), before and after, quality, your year with Claude, **top
tools** (the tools Claude Code reached for most, by name only), **models** (your year split by model), **tokens**
(Claude's output as novels or pages), **setup** (how many skills, agents and commands you have, counted, never
listed), collaborator, biggest ship, **open branches** (counts of unmerged branches, unpushed commits and
uncommitted files), commit log, **persona** (your code personality), **teammate** (your ideal teammate), **Nerd
stats** (your top five nerd-out facts) and a summary. Cut or reorder them with `outputs.cards`.

### Nerd-out facts

More than 30 small facts, each with a fixed rarity from common to legendary. Some are about the clock ("You committed
at exactly 1:37 pm. Leet o'clock."), some about the calendar (Pi Day, Halloween, every month of the year), some
about the work (your biggest single commit, a commit ID that starts with `c0ffee`) and some about Claude (your
tokens as novels, your longest sitting). A fact only shows when it is true for you. The rarest one goes on the
cover and the top five are on the Nerd stats card; if none fires, the card shows your commit count in binary.

Facts never name a repo, a teammate, a branch or a commit message. Every number in a fact is checked against your
`facts.json`, like the rest of the page. Claude facts only appear when Claude usage is on, so the `strict` preset
shows git facts only. The rarity is fixed per fact, not a comparison with anyone else.

### Your code personality

Three measures of how you work pick one of eight animals. They differ even between people who all work 9 to 5:

| Measure | What it is | Cut-off |
|---|---|---|
| Rhythm | share of your commits on your busiest fifth of active days | bursty at 50% or more, else steady |
| Range | share of your commits in your top repo | focused at 60% or more, else roaming |
| Size | median files changed per commit | small at 2 or fewer, else big |

| | focused, small | focused, big | roaming, small | roaming, big |
|---|---|---|---|---|
| **steady** | Methodical ant | Steady beaver | Busy bee | Unstoppable elephant |
| **bursty** | Rapid-fire woodpecker | Feast-or-famine polar bear | Scurrying squirrel | Many-armed octopus |

Fewer than 10 active days makes a Fresh hatchling. And one more is hidden. The card says why in plain words: a line under
the title sums it up ("Steady pace, one main repo, small commits."), and each trait gets one sentence with your
number and the cut-off ("**Focused.** 83% of your commits were in one repo. Focused starts at 60%.").

Your top code area picks the gear and the second word of the title, e.g. a hard hat for a Pipeline Builder
(Python). Docs and Tests count only when they're over half your commits, since doc edits ride along with code.
When you commit most per hour picks the colours: early bird, nine-to-five, evening shift or night owl.

Your **ideal teammate** is the opposite on all three measures, works the part of the day you use least, and brings
what you touch least: tests if under 25% of your commits touch tests, else docs if under 10% touch docs, else a
code area you rarely work in. The card names them by what they bring ("The Tester") and sets you side by side:
"You: small, steady changes in one repo. Them: big, bursty changes across many repos, and they love tests (yours:
17%)." Every number on both cards is verified. Neither card names a repo.

`run.py` prints a `persona:` line with the three measures, so a team can sanity-check the cut-offs against each
other's results.

## Palettes

Set `brand.theme` in your settings. A palette changes only colours: the layout, fonts and logo are the same in all
four, so a card is recognisable whichever you pick.

| Palette | Look |
|---|---|
| `editor` (default) | Editor night: a dark navy panel, a violet-to-mint-to-amber frame, amber highlight |
| `foil` | a pastel holographic frame on light blue, navy text, gold highlight |
| `blueprint` | white graph paper in an electric blue frame, coral highlight |
| `graphite` | graphite frame on pale green-grey, mint highlight |

Old names still load: `ember`, `terminal` and `neon` give Editor night, and `forest` gives Graphite and mint.

You can also override single colours with a hex value. They apply to the palette's colour roles: `primary` is the
highlight (the one thing a card points at), `accent` is the logo braces and a solid frame, `ink` is the card
background and `paper` is the text. Anything you leave out comes from the palette. If a colour of yours is hard to
read, it is kept and the build prints a warning.

All artwork is original flat colour and type. /wrapped is an independent project and is not affiliated with
Spotify or Anthropic.

## Install

```bash
claude plugin marketplace add mikylab/claude-wrapped
claude plugin install wrapped@mikylab
```

or inside Claude Code: `/plugin marketplace add mikylab/claude-wrapped`, then `/plugin install wrapped@mikylab`.
Then type `/wrapped` (`/wrapped:wrapped` also works if another command already uses the name).

**Requirements.** The core `/wrapped` (facts, story page, number check) needs only Python 3.11+ and git.

- **Card images and the Year in Review PDF** use a Chrome, Edge or Chromium already on your machine; nothing is
  downloaded. If none is found you get a one-line note and the page and `review.html` are still built (open
  `review.html` and use Print, then Save as PDF). To point at a specific browser, set `outputs.browser` or the
  `WRAPPED_BROWSER` environment variable.
- **The video** also needs Playwright and [ffmpeg](https://ffmpeg.org/download.html):
  `pip install playwright` (then `python -m playwright install chromium` only if you have no Chrome or Edge), and
  ffmpeg via `winget install Gyan.FFmpeg` (Windows), `brew install ffmpeg` (macOS) or `sudo apt install ffmpeg`
  (Linux, or your system's package manager). If either is missing, `/wrapped video` prints these steps and
  nothing else is affected. `WRAPPED_FFMPEG` can point at a specific ffmpeg.

## Permissions and your own rules

While `/wrapped` runs, its own scripts (detect, settings, build, Year in Review, video, and the collectors'
read-nothing `--dry-run` for `/wrapped check`) run without a permission prompt. Your own deny rules, hooks and
CLAUDE.md rules always win over this.

If your rules stop Claude from reading Claude Code session files, Claude won't work around them. It gives you the
one command to run yourself (it starts with `!`) and carries on from its output. Or leave Claude usage out: set
`privacy.claude_usage = false` in `wrapped.toml`, or use the `strict` preset.

## Privacy & settings

/wrapped is built to be safe to run on work machines.

**Hard limits (no setting can change these)**
- Never opens `.env` files, credentials, keys or token files.
- Reads Claude Code transcripts for **metadata only**: timestamps, session IDs, the working folder, model, token
  counts and tool *names*, plus message IDs used only to count each reply once and flags that tell a typed prompt
  from a subagent's brief. The working folder is only compared with your repo paths; only a repo or folder name
  is kept, and your home folder is kept as "Other folders". Prompt text, replies, tool inputs and tool results are never copied. `history.jsonl` is never opened.
  For `settings.json`, only key names are read, never values.
- Your repos are read-only: no commits, pushes or branch changes.
- A built-in redaction pass removes emails, 9-digit IDs, SSN-shaped numbers and token-shaped strings from any text
  it keeps. You can add your own patterns.

**Presets** (any single setting can override its preset):

| Setting | `strict` | `standard` (default) |
|---|---|---|
| Claude usage stats | off | metadata only |
| Repo names | aliases ("Project A") | real |
| Teammate names | hidden | full |
| Commit subjects in facts | dropped | redacted |
| README/CHANGELOG/ADR summaries | off | on |
| Loose-ends appendix | off | on |

Switch with `/wrapped configure strict` or `/wrapped configure standard`. (0.1 also had an `open` preset that was
identical to `standard`; a settings file that still says `open` loads as `standard`.)

`person.audience = "social"` picks `strict` when no preset is set. The settings file `/wrapped` writes leaves the
preset unset, so the audience decides until you pick a preset yourself. Settings live in `~/.claude/wrapped/config.toml` (your defaults)
and `<output>/wrapped.toml` (one run). See
[`skills/wrapped/config.example.toml`](skills/wrapped/config.example.toml) for every option.

**See before you trust:** `--dry-run` on either collector lists which repos, files and fields would be read, without
reading them. Every `facts.json` includes a `privacy_manifest` that records the settings used, what was skipped and
how many redactions ran. With repo aliases on, skipped repos are listed by reason only, never by name.

## Run the collectors by hand

```bash
S=skills/wrapped/scripts
python $S/collect_git.py    --config wrapped.toml --dry-run
python $S/collect_git.py    --config wrapped.toml --out facts.git.json
python $S/collect_claude.py --config wrapped.toml --out facts.claude.json
python $S/merge_facts.py    --config wrapped.toml --out facts.json
```

## Build the extras by hand

`run.py` is the one command for the page: it writes `facts.json` and `wrapped.html` in the output folder
(default `~/wrapped/<year>`), checks every number, and saves one PNG per card to `cards/` (skip with
`--no-card-images` or `outputs.card_images = false`). When the page verifies it prints a `link:` line and opens
it in your default browser (skip with `--no-open` or `outputs.open = false`). The rest are separate commands,
each taking the same `--out-dir`:

```bash
S=skills/wrapped/scripts
python $S/run.py            --out-dir ~/wrapped/2026       # page + card images; --no-claude skips Claude usage
python $S/export_cards.py   --out-dir ~/wrapped/2026       # card images again; --cards clock,streak for just some
python $S/build_review.py   --out-dir ~/wrapped/2026 --init  # writes review.md headings; you add the words
python $S/build_review.py   --out-dir ~/wrapped/2026       # review.md -> review.html + review.pdf
python $S/build_video.py    --out-dir ~/wrapped/2026       # wrapped.mp4 + a link: line; --no-open
python $S/settings.py       --out-dir ~/wrapped/2026 show  # settings and commands; set preset strict changes one
```

Paper size for the PDF is `review.paper` (`Letter` or `A4`). The video uses `video.seconds`, `video.music`,
`video.seed` and `video.cards`.

## Try it on fictional data

```bash
python examples/make_fixtures.py /tmp/wrapped-demo      # an invented person, repos and ~/.claude
python skills/wrapped/scripts/collect_git.py --config /tmp/wrapped-demo/wrapped.toml --out /tmp/wrapped-demo/facts.git.json
```

`examples/sample_wrapped.html` and `examples/sample_card.png` (the cover) were built this way, from invented data
only.

## Development

```bash
python -m unittest discover -s tests -v
claude plugin validate . --strict
```

The tests cover author filtering, multi-identity merging, date windows and time zones, keeping others' commits
separate (including the "teammate's feature credited to you" trap), presets, redaction, and a leak test that plants
secret strings in transcript content, `history.jsonl`, `settings.json` and `.env`, then asserts none of them reach
any output.

## License

MIT
