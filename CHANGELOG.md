# Changelog

## Unreleased

- The README opens on a GIF of the sample cards.
- **Claude Code keeps 30 days of history by default** (`cleanupPeriodDays`), so the Claude cards can cover less
  than the year. The README says so up front, and `run.py` prints a `claude:` line when your Claude history starts
  more than a month after the window, with the setting that keeps a full year next time. `facts.json` gains
  `claude.first_day`. In that case the Claude cards (You and Claude, top tools, models, tokens) say "Since Mar 3"
  in their fine print, and the models card is titled "Your models" instead of "Your year by model".

## 0.5.0

- **Privacy.** Repo summaries never follow a symlinked README or decision record (a link to `.env` got past the
  name check). With repo aliases on, the `claude_projects` patterns are counted in the privacy manifest, not
  copied (a pattern can name a client). Redaction also catches GitHub fine-grained tokens (`github_pat_…`), other
  GitHub, Slack (`xoxe-`, `xoxs-`) and GitLab (`glpat-`) tokens, and AWS access key IDs.
- **Wording.** Nothing says "this year" any more (in January and February the window is last year's): the Total
  commits card names the year ("in 2026") or the window ("from Jul 1 to Jun 30"), and the versions and models
  facts leave the time out. The clock card and the persona tag both say "Nine-to-five".
- **Keyboard and touch.** Shift+Space steps back. Changing `#5` in the address bar moves to that card. Dragging
  to select text on a card no longer jumps to the next one.
- **Accessibility.** Faded small text (rank numbers, month initials, rarity tags) reaches 4.5:1 contrast on every
  palette. The progress bar's buttons are 24px tall.
- **Install.** The video's install steps use `python -m pip` for the Python that runs `/wrapped`, with a note for
  "externally managed" Pythons. The README says to use `python` on Windows (where `python3` may open the
  Microsoft Store), and the fictional-data demo now builds the whole page.
- `export_cards.py --cards` names a card that isn't on the page, and an unwritable `cards/` folder is one line,
  not a traceback.
- The version notes moved from the README to this file.

## 0.4.1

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

## 0.4

- **A new first page.** The cover shows the `{/wrapped}` logo, your code personality, a graph of your commits week by
  week, three key stats, your top 5 projects and tools, and one nerd-out fact. It is built to look the same in a
  feed or a chat, and to be clearly yours.
- **Nerd-out facts.** Small, true, playful facts about your year ("31 commits on Friday afternoons after 4 pm.
  Brave."), each with a rarity. The rarest one that is true for you goes on the cover. A new **Nerd stats** card
  lists your top five. See [Nerd-out facts](README.md#nerd-out-facts).
- **A new look.** Every card now has a dark "Editor night" panel inside a coloured frame, with one highlight per
  card. Three more palettes change only the colours. See [Palettes](README.md#palettes).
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
  Your own colour overrides still work (see [Palettes](README.md#palettes)).

## 0.3

- **Your code personality.** The persona card is now a holo trading card: an animal picked by how you work, wearing
  gear for what you work on, coloured by when you work, with a 24-hour strip and five stat bars. See
  [Your code personality](README.md#your-code-personality).
- **Your ideal teammate.** A new card right after it: the persona that fills your gaps, and why, with a number.
- **Square images for posting.** `cards/persona-square.png` and `cards/teammate-square.png` (1080×1080) are made
  for a Teams channel or chat.
- The principle you give (`principle` in `answers.json`) moves to the summary card, so the card you post shows
  only numbers.
- `facts.json` is now schema 3: new totals `median_files_per_commit`, `commits_touching_docs`, `docs_commit_share`,
  and a `persona` section. With an older `facts.json` the two persona cards are skipped; rerun to add them.

## 0.2.2

- Runs on Python 3.11 again (0.2 and 0.2.1 needed 3.12 or later, though they asked for 3.11).
- `timezone = "UTC"` works on Windows without installing `tzdata`.

## 0.2.1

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

## 0.2

- Seven new cards: clock, streak, instruments, models, tokens, setup and unreleased.
- One 1080×1920 PNG per card, saved to `cards/`.
- The Year in Review: `review.md` you write, built into an HTML page and a PDF.
- The video, made with `/wrapped video`.
- The page opens in your browser after a build, and a `link:` line points to it.
- Quick commands: `/wrapped configure <name> <value>`, `/wrapped help` and `/wrapped video`.
- Two privacy presets, `strict` and `standard`. A settings file that says `open` loads as `standard`.
- A plugin icon.
- The plugin's own scripts run without a permission prompt (see [Permissions and your own rules](README.md#permissions-and-your-own-rules)).

