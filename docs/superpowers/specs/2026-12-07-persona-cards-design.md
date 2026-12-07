# /wrapped 0.3: persona and teammate cards

Date: 2026-12-07. Status: approved by Mikyla on 2026-12-07.

## Intent

0.2 is out as a beta. The next round makes the **reveal** more fun and gives people something they want to
**share with teammates in a Teams channel**. Each person shares their own Wrapped; nothing is pooled across
people.

The centrepiece is a **code personality**: an original animal on a holo trading card, built only from the
person's verified facts, plus a second card showing their **ideal teammate**, the persona that fills their gaps.
Both are quick to read in a chat feed and at profile-picture size, and fun to compare ("you're a beaver too?").

The current look was called "very orange, but not very creative". These two cards set a new, more playful
visual direction; restyling the other cards is not part of this round.

## Goals

- A **persona card** that replaces today's text-only `persona` card, near the end of the story.
- A **teammate card** right after it.
- Both cards exported as PNGs like every other card (1080×1920), plus a **square 1080×1080** version of each
  for posting in Teams or using as a profile picture.
- Both cards included in the video's default card list.
- Every number on both cards checked by `verify.py`, as on every other card.

## Non-goals

- Restyling the other 18 cards or the themes (a later round can follow the new direction).
- Combining several people's facts, team leaderboards, or posting to Teams automatically.
- A separate `/wrapped badge` command (may come later as a thin re-export, approach 3 below).
- New data sources.

## Anti-goals (a failure even if it works)

- A persona or teammate claim that is not backed by `facts.json` (e.g. "your tests are thin" when they aren't).
- Anything on the cards that names a repo, teammate, branch, skill or tool: they must be safe to post under the
  `strict` preset.
- Artwork that imitates an existing product's characters or style (Spotify, Anthropic/Claude marks, any
  existing coding-pet or game mascot), or a judging tone: the teammate card is a playful nudge, not a grade.
- The core `/wrapped` gaining a dependency: artwork is inline SVG written by the builder, no image files,
  no libraries.

## Constraints

- Stdlib-only Python; the page stays a single self-contained HTML file.
- Cards are pure functions of `facts.json` through `Claims`; any derived value (the teammate type, the stat
  shares) is computed in the collectors or `merge_facts.py` so it has a `facts.json` path.
- The cards must render in film mode and in `export_cards.py` so card images and the video keep working.
- Same privacy settings as other cards. Under `strict` (no Claude usage), the Claude stat bar is dropped, not
  shown as zero.
- Builds on the 0.2.1 fixes (branch `fix/0.2.1`).

## Approaches

1. **Two new cards in the existing story** (chosen by Mikyla). The reveal lives in the story, the verifier and
   card exporter already cover cards, and the video picks them up. Cost: today's text persona card is replaced.
2. **A separate `/wrapped badge` command** that renders just the images. Quick to post, but duplicates the
   verification and export, and the badge isn't part of the reveal.
3. **Both.** Cards in the story, plus a command that re-exports them. A thin extra on top of 1, deferred.

## Design

### The persona type

A persona is **animal × gear**, plus a **sky**.

- **Animal = your working style.** Most of the team works roughly 8 to 5, so time of day would make nearly
  everyone the same animal. Working style varies even on the same schedule, and needs only git, so it works under
  `strict` too. Three yes/no measures (eight animals, so a team doesn't cluster), all from data the collector
  already reads:
  - **Rhythm**, from `git.totals.by_day`: the share of your commits that land on your busiest fifth of active
    days (rounded up). An even spread gives about 20%. **Bursty** at 50% or more, else **steady**.
  - **Range**, from `git.repos[*].mine.commits`: the share of your commits in your top repo. **Focused** at 60%
    or more (and always with one repo), else **roaming**.
  - **Commit size**: the median number of files changed per commit of yours (new fact, from the `--name-only`
    lists the collector already parses). **Small** at 2 or fewer, else **big**.

  | | Focused, small | Focused, big | Roaming, small | Roaming, big |
  |---|---|---|---|---|
  | **Steady** | Ant ("Methodical"): tiny loads, one colony, every day | Beaver ("Steady"): logs onto one dam | Bee ("Busy"): a little pollen from every flower | Elephant ("Unstoppable"): big loads, long routes, every day |
  | **Bursty** | Woodpecker ("Rapid-fire"): bursts on one tree | Bear ("Feast-or-famine"): long quiet, then a feast | Hummingbird ("Darting"): bursts, flower to flower | Octopus ("Many-armed"): an arm in everything at once |

  - **Hatchling ("Fresh")**: fewer than 10 active days in the window. A ninth animal instead of a skipped card,
    so new teammates get one too.

  Style words in brackets are *my call*; the builder may polish the copy. The thresholds (50%, 60%, 2 files)
  are also *my call* without team data. They live as named constants so they can be tuned, and `run.py` prints a
  `persona:` line with your three measures (aggregates only) so the team can sanity-check the split. (Not
  `/wrapped check`: that dry run reads nothing, so it can't compute them.)

- **Sky = when you work**, from the existing `git.totals.clock.top` day-part (the same fact the clock card uses,
  so the two always agree). It is secondary: it sets the card's colours, the 24-hour strip, and a small tag.

  | Day-part | Tag | Sky |
  |---|---|---|
  | early (5-9) | Early bird | dawn: soft pink |
  | day (9-17) | 9-to-5 | day: pale sky blue |
  | evening (17-21) | Evening shift | evening: plum |
  | night (21-5) | Night owl | night: deep indigo |

- **Gear = what you work on**, from `git.totals.areas.0.area`, keeping today's `PERSONA_NOUN` names:

  | Area | Name | Gear |
  |---|---|---|
  | Python | Pipeline Builder | hard hat |
  | Tests | Safety Netter | butterfly net |
  | Docs | Explainer | round glasses |
  | CI & Config | Systems Tuner | wrench |
  | SQL & Data | Query Composer | magnifying glass *(my call)* |
  | Web & UI | Interface Maker | paintbrush *(my call)* |
  | Notebooks | Explorer | compass *(my call)* |
  | R | Modeler | pencil behind the ear *(my call)* |
  | Dashboards | Chart Maker | clipboard with a bar chart *(my call)* |
  | Other | Generalist | pocket multi-tool *(my call)* |

  So the title reads **style word + area name**, e.g. **Steady Pipeline Builder** (a beaver in a hard hat), with
  the time tag ("9-to-5") in the card's top line. Both halves of the title are visible in the picture. The
  mockup's animals (owl, robin, bee, fox) were drawn for an earlier time-based rule; the bee stays, and the
  other eight (ant, beaver, elephant, woodpecker, bear, hummingbird, octopus, hatchling) are drawn new in the
  same style.

### The persona card

Holo trading-card layout, as in the approved mockup: `assets/2026-12-07-persona-mockup.html` (open it in a
browser) and its screenshot `assets/2026-12-07-persona-mockup.png`. The mockup's SVG functions (shared eyes,
per-animal shapes, gear drawn at anchor points) are the reference for the art's construction and style:

- A foil border (a conic gradient of mint, lilac, pink and butter) around a panel in the sky colour.
- Top line: the time tag (e.g. "9-to-5") and the year.
- The title in the condensed display face (Bricolage Grotesque-style condensed heavy; uses the page's existing
  display font stack).
- The animal with its gear, flat-colour SVG, all animals built from the same few shapes so they read as one family.
- **The 24-hour strip**: one bar per hour from `git.totals.by_hour`, with 12 am / 6 am / noon / 6 pm marks. The
  highlighted, labelled hour ("9 pm peak") is the **busiest hour inside the persona's day-part**, not the overall
  `peak_hour`, so a Night Owl card never says "2 pm peak" *(my call)*. That hour is a new fact,
  `persona.peak_hour`, so the verifier covers the label. This replaces the "halo" idea, which was rejected as
  unclear.
- **Five stat bars**, each a verified number, so they compare fairly between teammates. The first three are the
  measures that picked your animal:
  1. "Busiest days": the rhythm share (e.g. "62% of commits on your busiest fifth of days")
  2. "Main repo": the range share (e.g. "71% in one repo"; never the repo's name)
  3. "Files per commit": the median (bar = files ÷ 6, capped)
  4. share of commits **touching** tests (`git.totals.test_commit_share`), or touching docs when the top area is
     Tests (new `git.totals.docs_commit_share`, below) *(my call; keeps the bar meaningful for a Safety Netter)*
  5. "With Claude": share of commits co-written with Claude (`claude_assisted_commits ÷ commits`); dropped when
     Claude usage is off.

  Each bar shows its number as text too, so the verifier checks it.

- Skipped, with a reason, only when there are no areas or no clock facts (same rule as today's persona card).
  A Hatchling card shows the bars it has data for.
- The person's quoted `principle` (from `answers.json`), shown on today's persona card, moves to the `summary`
  card *(my call)*: the persona card is made for posting, and a principle is their own words, which they may not
  want in a team channel.

### The teammate card

The persona that fills your gaps, smaller and simpler: animal, gear, title, and one line saying why, using a
verified number.

- **Teammate animal**: the opposite on all three measures (steady ↔ bursty, focused ↔ roaming, small ↔ big),
  so an Ant's teammate is an Octopus and a Bee's is a Bear. A Hatchling's teammate is an Elephant, the
  seasoned guide *(my call)*.
- **Teammate sky**: the day-part with the **fewest commits per hour** (the same measure `clock.top` uses)
  *(my call)*; ties go to the one furthest from yours on the clock, then list order. It only colours the card.
- **Teammate area**: Tests if `test_commit_share` is below 25%; otherwise Docs if `docs_commit_share` is below 10%;
  otherwise a fixed complement of your top area *(my call, table below)*. If the result equals your own area,
  take the next rule.

  | Your area | Complement |
  |---|---|
  | Python, R, Notebooks, SQL & Data | Tests |
  | Web & UI, Dashboards | CI & Config |
  | Tests | Docs |
  | Docs, CI & Config, Other | Python |

- The "why" line, e.g. "Roams every repo, and loves tests. Yours touched tests 14% of the time." Only numbers
  from `facts.json`. Tone: playful, never "you're bad at".
- New facts, so both cards and the verifier read the same choice:
  - `persona = {"animal", "style", "rhythm_share", "range_share", "files_per_commit", "gear", "part", "area",
    "peak_hour", "teammate": {"animal", "part", "area", "reason", "value"}}`, computed in `merge_facts.py`.
  - `git.totals.median_files_per_commit`, computed in `collect_git.py` over your own commits in the window.
  - `git.totals.commits_touching_docs` and `git.totals.docs_commit_share`, computed in `collect_git.py` exactly
    like the existing test counts (a commit touching any file `classify` puts in Docs). This is a new total
    from the same file lists, not a new data source. `SCHEMA_VERSION` becomes 3; with an older `facts.json` the
    docs rule is skipped, never guessed.

### Story, images and video

- Card keys: `persona` (replaces the existing one, same key so `outputs.cards` settings keep working) and new
  `teammate`, inserted right after `persona` in the default order.
- `export_cards.py` writes the two cards at 1080×1920 like the rest, plus `cards/persona-square.png` and
  `cards/teammate-square.png` at 1080×1080 (film mode with a square viewport; the card lays out for both).
- `video.cards` default gains `teammate` after `persona`.
- SKILL.md step 4 mentions the square images as the ones to post in Teams.

### Art and colour

- Inline SVG generated in `build_wrapped.py`, one function per animal and per gear item, composed. Gear is
  positioned per animal by anchor points (head top, eyes, side) so any gear fits any animal.
- Colours belong to the sky, not to `brand.theme`, so a persona looks the same across themes and teammates'
  cards are comparable. *(My call.)*
- Accessibility: the SVG has a `<title>` ("An owl in a hard hat"); the strip has a text alternative giving the
  peak hour; text contrast at least 4.5:1 on each sky.

## Left to the builder

- The exact drawing of each animal and gear item, within the approved mockup's style.
- Layout details of the square variant.
- Card copy beyond the title and the "why" line, in the existing voice.

## Needs Mikyla

- A look at all 9 animals × 10 gear items as rendered images before merging.
- After the first real runs, the team's three measures (from `/wrapped check`, aggregates only) to tune the
  thresholds if people cluster in a few animals.

## Revisions

- 2026-12-07: animal changed from time of day to working style (rhythm × range), because most of the team
  works 8 to 5 and would all be bees. Time of day became the sky and a tag.
- 2026-12-07: a third measure, commit size, takes it from 4 to 8 animals, plus a Hatchling for anyone with fewer
  than 10 active days, so a team spreads across more animals.
- 2026-12-07 (art review): the squirrel ("Scurrying") replaces the hummingbird; the bear is a polar bear. A hidden
  **cat** ("Unbothered") replaces whatever animal you'd have been when you are impossible to sort: within 0.05
  of the rhythm and range cut-offs and within 0.5 files of the size cut-off. A Hatchling stays a Hatchling. The
  cat's teammate is the opposite of the animal underneath. The cat isn't advertised anywhere.
- 2026-12-07 (Mikyla's review of the built cards): **code first.** Your top area (gear and title) is your top
  code area; Docs or Tests win only when over half your commits are mostly them, because doc edits ride along
  with code changes. The teammate's complement skips any area that's already 15% or more of your commits and
  takes the code area you touch least instead. The persona card says **why**: each bar is labelled with the trait
  it earned (Steady/Bursty, Focused/Roaming, Small/Big) plus a short caption, and one line under the title reads
  e.g. "Steady pace, one main repo, small commits." (the cat's reads "On the line on all three: impossible to
  sort."). The teammate's why line moves inside its card, which is now full size.
- 2026-12-07 (Mikyla's second review: "49% on busiest days, what does that even mean?"): **plain words.** The
  bars become one sentence per trait with your number and the cut-off, e.g. "**Steady.** Your busiest fifth of
  days held 33% of your commits. Bursty starts at 50%." The cut-offs travel in the facts (`persona.cutoffs`) so
  they're verified like every other number. The tests-touched and Claude-assisted stats leave the persona card.
  The teammate is **named by what they bring** ("The Tester", "The Documenter", else "The" + the area's noun)
  instead of a style word + noun that could echo yours, and reads "You: … / Them: …".
