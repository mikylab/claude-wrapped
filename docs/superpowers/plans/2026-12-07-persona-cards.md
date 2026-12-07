# Persona and Teammate Cards (0.3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the text persona card with a holo trading card showing an animal chosen by working style, and
add an "ideal teammate" card, both verified, exported as PNGs (portrait and square) and in the video.

**Architecture:** The collector adds three totals; a new pure module `persona.py` turns facts into a persona
choice that `merge_facts.py` stores at `facts["persona"]`; a new module `art.py` draws animal + gear as inline
SVG; `build_wrapped.py` renders the two cards from those, through `Claims` as always. Film mode gains a square
layout for the extra exports.

**Tech Stack:** Python 3.11+ stdlib, inline SVG/CSS, headless Chrome/Edge (optional, card images only).

**Spec:** `docs/superpowers/specs/2026-12-07-persona-cards-design.md` (mockup in `docs/superpowers/specs/assets/`)

Paths below are relative to `skills/wrapped/` unless they start with `tests/`, `examples/` or `docs/`.

## Global Constraints

- Scripts are stdlib-only. The page stays one self-contained HTML file; art is inline SVG, no image files.
- Every number on both cards goes through `Claims.show()`; `verify.py` passes.
- The cards never name a repo, teammate, branch, skill or tool; safe under `strict`.
- No artwork imitating an existing product's characters (Spotify, Anthropic/Claude marks, coding-pet mascots).
- Thresholds: bursty at rhythm share ≥ 0.50; focused at range share ≥ 0.60 or one repo; small at median files per
  commit ≤ 2; Hatchling below 10 active days. Named constants in `persona.py`.
- Teammate area: Tests if `test_commit_share` < 0.25, else Docs if `docs_commit_share` < 0.10, else the complement
  table; skip a rule whose result equals your own area.
- Persona colours come from the sky, not `brand.theme`.
- `SCHEMA_VERSION = 3`. Plugin version `0.3.0`. `claude plugin validate . --strict` passes.
- Development uses only `examples/make_fixtures.py` data.

## Review Focus

- One repo, or every commit on a single day: range = 1.0 (focused), rhythm well-defined, no division by zero.
- Ties in `by_day` counts when picking the busiest fifth: same result every run (sort by count desc, then date).
- Commits whose files are all removed by `exclude_paths` (0 files): counted as 0 in the median (small), no crash.
- A schema-2 `facts.json` (no `persona` key): both cards skipped with a reason, page still verifies.
- `repo_names = "alias"`: neither `facts["persona"]` nor the two cards contain any repo label.

---

### Task 1: New totals (schema 3)

**Files:**
- Modify: `scripts/collect_git.py` (`collect` ~line 319-330 per-commit record; `summarize` ~418-456)
- Modify: `scripts/merge_facts.py:17` (`SCHEMA_VERSION = 3`)
- Test: `tests/test_collectors.py`

**Interfaces:**
- Produces: per-commit `m["n_files"]: int`, `m["touches_docs"]: bool`; `git.totals.median_files_per_commit: float`
  (`statistics.median`, rounded to 1 decimal), `git.totals.commits_touching_docs: int`,
  `git.totals.docs_commit_share: float` (4 decimals, like `test_commit_share`).

- [ ] **Step 1: Write failing tests** `test_median_files_per_commit`, `test_docs_touching_counts` asserting the
  fixture's values (work them out by hand from `make_fixtures.py` and write them in), and
  `test_all_files_excluded_counts_as_zero_files` (a commit whose only file matches `exclude_paths` → `n_files == 0`).
- [ ] **Step 2: Run** `python -m unittest tests.test_collectors -v`. Expected: the three new tests FAIL.
- [ ] **Step 3: Implement** in `collect_git.py`: `n_files = len(files)` and `touches_docs = areas.get("Docs", 0) > 0`
  beside `touches_tests`; the three totals in `summarize`. Bump `SCHEMA_VERSION`.
- [ ] **Step 4: Run the full suite** `python -m unittest discover -s tests`. Expected: all pass (update any test
  pinning `schema_version == 2`).
- [ ] **Step 5: Commit** `Collect files per commit and docs-touching commits (schema 3)`.

### Task 2: Persona choice

**Files:**
- Create: `scripts/persona.py`
- Modify: `scripts/merge_facts.py` (`merge`: add `"persona": persona.choose(git)`),
  `scripts/run.py` (print one `persona:` line)
- Test: `tests/test_persona.py` (new)

**Interfaces:**
- Consumes: Task 1 totals; existing `git.totals.by_day`, `by_hour`, `clock`, `areas`, `active_days`,
  `test_commit_share`, `claude_assisted_commits`, `commits`; `git.repos[*].mine.commits`.
- Produces: `persona.choose(git: dict) -> dict | None` returning
  `{"animal", "style", "rhythm_share", "range_share", "files_per_commit", "gear", "part", "area", "peak_hour",
  "teammate": {"animal", "part", "area", "reason", "value"}}`, or `None` when there are no areas or no clock.
  Constants `BURSTY = 0.50`, `FOCUSED = 0.60`, `SMALL_FILES = 2`, `MIN_DAYS = 10`; tables `ANIMALS` keyed by
  `(rhythm, range, size)` → `(animal, style word)` per the spec, `GEAR` area → gear, `COMPLEMENT` area → area.
  `reason` is one of `"tests"`, `"docs"`, `"complement"`, `"hatchling"`; `value` is the share it quotes (or None).
- `run.py` line: `persona:  ant (steady, focused, small: 31% on busiest days, 72% in one repo, 1.5 files per commit)`.

- [ ] **Step 1: Write failing tests** in `tests/test_persona.py`, each building a minimal `git` dict:
  - `test_each_of_the_eight_animals` (one case per cell of the spec's table, e.g. steady/focused/small → `"ant"`)
  - `test_thresholds_are_inclusive` (rhythm exactly 0.50 → bursty; range exactly 0.60 → focused; 2.0 files → small)
  - `test_hatchling_below_ten_active_days` (9 days → `"hatchling"`, teammate `"elephant"`)
  - `test_teammate_is_opposite_on_all_three` (ant → octopus, bee → bear)
  - `test_teammate_area_rules` (tests 0.14 → Tests, reason "tests", value 0.14; tests 0.30 + docs 0.05 → Docs,
    reason "docs"; tests 0.30 + docs 0.20 + area Python → Tests, reason "complement", value None; area Tests with
    docs 0.05 → Docs, never Tests)
  - `test_peak_hour_is_inside_the_persona_part` (overall peak at 14, part night → peak_hour in 21..4)
  - `test_teammate_part_fewest_commits_per_hour_with_ties`
  - `test_busiest_fifth_ties_are_deterministic` (equal counts on all days)
  - `test_one_repo_is_focused`, `test_no_areas_returns_none`
  - `test_alias_has_no_repo_labels` (no `label` string from `git.repos` appears in `json.dumps(choose(...))`)
- [ ] **Step 2: Run** `python -m unittest tests.test_persona -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement `persona.py`.** Rhythm: sort `by_day` values descending (ties by date), take the first
  `ceil(active_days / 5)`, divide their sum by commits. Range: max of `repos[*].mine.commits` ÷ commits.
  Peak hour: the hour with most commits among the hours of `clock.parts[clock.top]` (night wraps 21..4).
  Teammate part: lowest `commits / hours` among `clock.parts`; ties → furthest from yours (part index distance
  mod 4), then list order.
- [ ] **Step 4: Wire it**: `merge_facts.merge` stores `facts["persona"]`; `run.py` prints the `persona:` line
  when it is not None. Run the full suite; expected all pass.
- [ ] **Step 5: Commit** `Choose a persona and ideal teammate from working style`.

### Task 3: Art

**Files:**
- Create: `scripts/art.py`, `examples/persona_gallery.py`
- Test: `tests/test_art.py` (new)

**Interfaces:**
- Produces: `art.ANIMALS: tuple[str, ...]` (`ant, beaver, bee, elephant, woodpecker, bear, hummingbird, octopus,
  hatchling`), `art.GEARS: tuple[str, ...]` (`hardhat, net, glasses, wrench, magnifier, paintbrush, compass, pencil,
  clipboard, multitool`), `art.figure(animal: str, gear: str, title: str) -> str` returning one `<svg
  viewBox="0 0 200 190" role="img">` with a `<title>` holding `title` (escaped). Each animal defines anchor points
  `{"head_top", "eyes", "hand"}` that gear functions use. `SKY = {"early": {...}, "day": ..., "evening": ...,
  "night": ...}` with keys `sky, ink, soft, hl` (values from the mockup).
- `python examples/persona_gallery.py <out.html>` writes all 9 × 10 figures on one page for review.

- [ ] **Step 1: Write failing tests**: `test_every_combination_is_valid_svg` (all 90 parse with
  `xml.etree.ElementTree`, root tag ends with `svg`), `test_title_is_escaped` (title `"<b>&"` appears escaped),
  `test_no_external_references` (no `href`, `url(`, `<image` in any output), `test_unknown_animal_raises_valueerror`,
  `test_sky_text_contrast` (`build_wrapped.contrast(ink, sky) >= 4.5` for every sky).
- [ ] **Step 2: Run** `python -m unittest tests.test_art -v`. Expected: FAIL.
- [ ] **Step 3: Implement `art.py`** in the mockup's construction (shared `eyes()` helper, flat shapes, gear at
  anchors). Start from `docs/superpowers/specs/assets/2026-12-07-persona-mockup.html`; the bee and the four
  mockup gears carry over.
- [ ] **Step 4: Run tests** (expected PASS), then write the gallery with `examples/persona_gallery.py` to the
  scratchpad, screenshot it with headless Edge/Chrome, and look at every figure: legible at 160 px wide, gear
  sits right on every animal.
- [ ] **Step 5: Stop for Mikyla.** Show the gallery image; she approves the art before Task 4. Then commit
  `Draw the nine persona animals and ten pieces of gear`.

### Task 4: The two cards

**Files:**
- Modify: `scripts/build_wrapped.py` (`card_persona` ~509, new `card_teammate`, `card_summary` ~531, `CARDS`
  ~560, the `PERSONA_*` tables at ~35-41 removed), `scripts/config.py:61-74` (defaults), `templates/wrapped.css`
  (`.holo` card styles), `config.example.toml` (card lists)
- Test: `tests/test_wrapped.py` (replace the persona tests at ~94-111 and ~272-303)

**Interfaces:**
- Consumes: `facts["persona"]` (Task 2), `art.figure`, `art.SKY` (Task 3).
- Produces: card keys `persona` and `teammate`; default `outputs.cards` gets `teammate` right after `persona`;
  default `video.cards` gets `teammate` after `persona`. Cards carry `data-card="persona"` / `"teammate"`.

- [ ] **Step 1: Write failing tests**:
  - `test_persona_card_shows_animal_title_and_verified_bars` (fixture → title contains the style word and area
    name; five bars present when Claude usage is on; `verify` OK)
  - `test_persona_drops_claude_bar_under_strict` (four bars, no "With Claude")
  - `test_teammate_card_reason_uses_a_verified_number` (the quoted share appears and is a claim)
  - `test_tampered_persona_share_fails_verification`
  - `test_schema_2_facts_skip_both_cards_with_a_reason` (delete `facts["persona"]`; both in skipped; verify OK)
  - `test_principle_moved_to_summary` (quote absent from persona, present on summary)
  - `test_no_repo_label_on_either_card_under_alias`
  - `test_hours_strip_labels_the_persona_peak_hour`
- [ ] **Step 2: Run** `python -m unittest tests.test_wrapped -v`. Expected: new tests FAIL.
- [ ] **Step 3: Implement** the cards per the spec's layout (foil border, sky panel, time tag + year, title,
  figure, 24-hour strip, bars with their numbers as text). Bar widths are display only; every printed number is
  a `K.show(...)`. Move the principle quote into `card_summary` keeping `warn_if_long`. Add CSS under `.holo`.
- [ ] **Step 4: Run the full suite**; expected all pass. Build the fixture page and look at both cards in a browser.
- [ ] **Step 5: Commit** `Persona and teammate cards: holo trading cards from working style`.

### Task 5: Square exports

**Files:**
- Modify: `templates/wrapped.js` (film mode reads `square=1`), `templates/wrapped.css` (`.film.square` layout),
  `scripts/export_cards.py` (`export`)
- Test: `tests/test_outputs.py`

**Interfaces:**
- Produces: `wrapped.html?film=1&square=1&cards=persona` renders a 1080×1080 layout; `export()` also writes
  `cards/persona-square.png` and `cards/teammate-square.png` (1080×1080) for those cards when built; they are
  removed with the other old images on a full export.

- [ ] **Step 1: Write failing tests**: `test_square_images_are_1080_square` (skip without a browser),
  `test_square_only_for_persona_and_teammate` (no other `*-square.png`), `test_page_supports_square_film_mode`
  (the emitted JS handles `square`).
- [ ] **Step 2: Run**; expected FAIL.
- [ ] **Step 3: Implement**: a second job list with `SQUARE = 1080` for the two keys; `png_size` check against
  `(1080, 1080)`.
- [ ] **Step 4: Run the full suite**; expected pass. Look at both square PNGs.
- [ ] **Step 5: Commit** `Square persona and teammate images for posting`.

### Task 6: Docs, sample and version

**Files:** `README.md`, `SKILL.md` (step 4: the square images are the ones to post in Teams), `.claude-plugin/plugin.json`
(`0.3.0`), `examples/sample_wrapped.html` and `examples/sample_card.png` (regenerated from fixtures).

- [ ] **Step 1:** Update README "The cards" and "What's new in 0.3"; SKILL.md step 4 and the `persona:` line in step 2.
- [ ] **Step 2:** Regenerate the samples from the fixtures; bump the version.
- [ ] **Step 3: Verify**: `python -m unittest discover -s tests` all pass; `claude plugin validate . --strict` passes;
  every file under 256 KiB (non-image).
- [ ] **Step 4: Commit** `Docs and samples for 0.3: persona and teammate cards`.
