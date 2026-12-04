# /wrapped

Your year of work, wrapped. A Claude Code plugin that turns your git history and Claude Code usage into:

1. **A Wrapped story page.** A tap-through, phone-shaped HTML deck: total commits, top projects, top "genres",
   busiest month, top collaborator, your year with Claude, and more.
2. **A short vertical video.** 1080×1920, ~30 s, with an original synthesized score.
3. **A formal Year in Review.** An editable Markdown source plus a branded PDF, for a manager, a committee or your team.

Type `/wrapped` in Claude Code. It detects your name, repos and year, collects aggregate facts, builds the page,
then **asks you to confirm attribution**. Every number comes from your data or your own words.

| Command | What it does |
|---|---|
| `/wrapped` | Detects everything and builds your Wrapped, no questions |
| `/wrapped configure` | Change identities, repos, dates, privacy preset, theme or cards |
| `/wrapped check` | Shows exactly what would be read, without reading it |

> **Status:** the collectors, settings, Wrapped story page and number verifier work end to end. The Year in Review
> PDF and the video are in progress.

## Themes

Set `brand.theme` in your settings, or override any single colour with a hex value. Text colours are chosen
automatically so they stay readable.

| Theme | Look |
|---|---|
| `ember` (default) | warm orange, violet, cream and near-black |
| `forest` | deep green and gold |
| `terminal` | phosphor green and magenta on near-black |
| `neon` | hot pink and electric blue |

All artwork is original flat colour and type. /wrapped is an independent project and is not affiliated with
Spotify or Anthropic.

## Install

```bash
claude plugin marketplace add mikylab/claude-code-wrapped
claude plugin install wrapped@mikylab
```

or inside Claude Code: `/plugin install wrapped --marketplace mikylab/claude-code-wrapped`. Then type `/wrapped`
(`/wrapped:wrapped` also works if another command already uses the name).

Requirements: Python 3.11+ and git. For the PDF and video (optional): `pip install playwright && playwright install
chromium`, plus [ffmpeg](https://ffmpeg.org/download.html).

## Privacy & settings

/wrapped is built to be safe to run on work machines.

**Hard limits (no setting can change these)**
- Never opens `.env` files, credentials, keys or token files.
- Reads Claude Code transcripts for **metadata only**: timestamps, session IDs, folder name, model, token counts and
  tool *names*. Prompt text, replies, tool inputs and tool results are never copied. `history.jsonl` is never opened.
  For `settings.json`, only key names are read, never values.
- Your repos are read-only: no commits, pushes or branch changes.
- A built-in redaction pass removes emails, 9-digit IDs, SSN-shaped numbers and token-shaped strings from any text
  it keeps. You can add your own patterns.

**Presets** (any single setting can override its preset):

| Setting | `strict` | `standard` (default) | `open` |
|---|---|---|---|
| Claude usage stats | off | metadata only | metadata only |
| Repo names | aliases ("Project A") | real | real |
| Teammate names | hidden | full | full |
| Commit subjects in facts | dropped | redacted | redacted |
| README/CHANGELOG/ADR summaries | off | on | on |
| Loose-ends appendix | off | on | on |

Picking the "social" audience suggests `strict`. Settings live in `~/.claude/wrapped/config.toml` (your defaults)
and `<output>/wrapped.toml` (one run). See
[`skills/wrapped/config.example.toml`](skills/wrapped/config.example.toml) for every option.

**See before you trust:** `--dry-run` on either collector lists which repos, files and fields would be read, without
reading them. Every `facts.json` includes a `privacy_manifest` that records the settings used, what was skipped and
how many redactions ran.

## Run the collectors by hand

```bash
S=skills/wrapped/scripts
python $S/collect_git.py    --config wrapped.toml --dry-run
python $S/collect_git.py    --config wrapped.toml --out facts.git.json
python $S/collect_claude.py --config wrapped.toml --out facts.claude.json
python $S/merge_facts.py    --config wrapped.toml --out facts.json
```

## Try it on fictional data

```bash
python examples/make_fixtures.py /tmp/wrapped-demo      # an invented person, repos and ~/.claude
python skills/wrapped/scripts/collect_git.py --config /tmp/wrapped-demo/wrapped.toml --out /tmp/wrapped-demo/facts.git.json
```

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
