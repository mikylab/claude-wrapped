"""Save each card of the Wrapped page as a 1080x1920 PNG, using a browser already on the machine.

Usage:
  python export_cards.py --out-dir ~/wrapped/2026 [--cards intro,summary]
Writes <out>/cards/NN-key.png, plus persona-square.png and teammate-square.png (1080x1080, for posting in a team
channel). The numbers on the images are the page's own, so run verify.py (or run.py) first.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import browser as browsermod  # noqa: E402
import config as cfgmod  # noqa: E402

WIDTH, HEIGHT = 1080, 1920
SQUARE = 1080
SQUARE_CARDS = ("persona", "teammate")


def card_keys(page: str) -> list[str]:
    """The cards that were built into this page, in order."""
    return re.findall(r'<section class="[^"]*" data-card="([a-z_]+)"', page)


def jobs(page: Path, out_dir: Path, keys: list[str] | None = None) -> list[tuple[Path, str, tuple[int, int]]]:
    """(image, film-mode URL, size) for each image to take: every built card (or those in `keys`) at story size,
    plus a square image of the persona and teammate cards, the ones made for posting in a team channel."""
    page = Path(page).resolve()
    built = card_keys(page.read_text(encoding="utf-8"))
    out = [(out_dir / f"{n:02d}-{key}.png", f"{page.as_uri()}?film=1&cards={key}&t=60", (WIDTH, HEIGHT))
           for n, key in enumerate(built, 1) if keys is None or key in keys]
    out += [(out_dir / f"{key}-square.png", f"{page.as_uri()}?film=1&square=1&cards={key}&t=60", (SQUARE, SQUARE))
            for key in built if key in SQUARE_CARDS and (keys is None or key in keys)]
    return out


def export(page: Path, out_dir: Path, browser: str, keys: list[str] | None = None) -> list[Path]:
    """Screenshot the page's film mode once per image. Returns the images written, story cards first."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if keys is None:       # cards cut since the last run should not linger
        for old in [*out_dir.glob("[0-9][0-9]-*.png"), *out_dir.glob("*-square.png")]:
            browsermod.remove_old(old)

    def shoot(job) -> Path | None:
        png, url, want = job
        if not browsermod.screenshot(browser, url, png, *want):
            return None
        try:
            size = browsermod.png_size(png)
        except (ValueError, OSError):        # a cut-short or unreadable image is a failed image, not a crash
            return None
        return png if size == want else None

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return [p for p in pool.map(shoot, jobs(page, out_dir, keys)) if p]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--cards", default="", help="comma-separated card keys; default is every card on the page")
    a = ap.parse_args(argv)
    cfgmod.safe_console()
    out = Path(cfgmod.expand(a.out_dir))
    page = out / "wrapped.html"
    if not page.is_file():
        print(f"no wrapped.html in {out.as_posix()}: run run.py first")
        return 1
    try:
        cfg = cfgmod.load(out / "wrapped.toml")
    except (cfgmod.ConfigError, tomllib.TOMLDecodeError, OSError) as exc:
        print(f"cards:    settings: {exc}")
        return 1
    found = browsermod.find_browser(cfg)
    if not found:
        print("no Chrome, Edge or Chromium found, so no card images (set outputs.browser to point at one)")
        return 1
    wanted = [k.strip() for k in a.cards.split(",") if k.strip()]
    on_page = card_keys(page.read_text(encoding="utf-8"))
    unknown = [k for k in wanted if k not in on_page]
    if unknown:
        print(f"cards:    not on this page: {', '.join(unknown)}. The cards on it are: {', '.join(on_page)}")
        return 1
    try:
        made = export(page, out / "cards", found, wanted or None)
    except OSError as exc:   # includes browser.OutputLocked: a card image open in another program
        print(f"cards:    {(str(exc).strip().splitlines() or [type(exc).__name__])[0]}")
        return 1
    print(f"cards:    {len(made)} images in {(out / 'cards').as_posix()}")
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
