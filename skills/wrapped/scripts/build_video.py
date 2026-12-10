"""Build the Wrapped video: a 1080x1920 MP4 of the highlight cards, set to an original score.

Usage:
  python build_video.py --out-dir ~/wrapped/2026 [--no-open]     # -> <out>/wrapped.mp4

When the video is written it prints a `link:` line (a file:/// URL) and opens it, unless outputs.open = false in
wrapped.toml or --no-open is given.

The video is made from the page run.py built, so it shows only what the verified page shows: the page is
re-checked against facts.json first, and nothing is rendered if that fails. Each frame is the page's film mode
at an exact time, screenshotted by Playwright and encoded by ffmpeg (H.264, yuv420p, AAC, +faststart).

Settings (wrapped.toml [video]): seconds (exact), cards (the highlights; cards that were skipped drop out and the
rest share the time), music (false = silent), seed (the same seed gives the same score).

Needs Playwright (python -m pip install playwright) and ffmpeg. They are used only by this script; everything else in
/wrapped is stdlib only. Playwright drives an installed Chrome or Edge first, then its own Chromium.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfgmod  # noqa: E402
import score  # noqa: E402
import verify  # noqa: E402
from export_cards import card_keys  # noqa: E402

WIDTH, HEIGHT, FPS = 1080, 1920, 30
RANGE, WIDE = (90, 120), (80, 130)       # bpm: the range a tempo is picked from, and the fallback
MIDDLE = 105                             # when several tempos fit, the one nearest this wins


class PlanError(ValueError):
    """A setting that makes the video impossible; the message is one line for the person."""


class RenderError(RuntimeError):
    pass


# ---------- timing ----------

def tempo_for(per_card: float) -> tuple[float, int] | None:
    """(bpm, beats) so each card lasts exactly a whole number of beats, bpm in 90-120, else 80-130, else None."""
    for lo, hi in (RANGE, WIDE):
        first = max(1, math.ceil(per_card * lo / 60 - 1e-9))
        last = math.floor(per_card * hi / 60 + 1e-9)
        fits = [(60 * n / per_card, n) for n in range(first, last + 1)]
        if fits:
            bpm, n = min(fits, key=lambda f: (abs(f[0] - MIDDLE), f[0]))
            return (round(bpm) if abs(bpm - round(bpm)) < 1e-9 else bpm), n
    return None


def _card_at(frame: int, fps: int, per: float, count: int) -> int:
    """The card shown at this frame; the same sum film mode does in wrapped.js."""
    return min(count - 1, math.floor(frame / fps / per + 1e-9))


def plan(cards: list[str], seconds: float, fps: int = FPS) -> dict:
    """Timing for the video: seconds per card, tempo, beats per card, frame count and the frames cards change on.

    Every card gets the same time and lasts a whole number of beats. If no tempo in 80-130 bpm fits, the length is
    moved to the nearest one that does (and "note" says so). Raises PlanError when there is nothing to show or a
    card would get less than one beat.
    """
    if not cards:
        raise PlanError("no cards to show in the video")
    k = len(cards)
    per = seconds / k
    shortest = 60 / WIDE[1]
    if per < shortest - 1e-9:
        least = math.ceil(k * shortest * 10) / 10
        raise PlanError(f"video.seconds = {seconds:g} gives each of the {k} cards {per:.2f} s, less than one beat; "
                        f"set video.seconds to at least {least:g}")
    note = ""
    found = tempo_for(per)
    if found:
        bpm, beats = found
    else:
        options = []
        for n in range(1, math.ceil(per * WIDE[1] / 60) + 2):
            b = min(WIDE[1], max(WIDE[0], 60 * n / per))
            options.append((abs(60 * n / b - per), -n, b, n))
        _, _, bpm, beats = min(options)
        new_per = 60 * beats / bpm
        note = (f"{per:.2f} s a card fits no tempo from {WIDE[0]} to {WIDE[1]} bpm, so the video is "
                f"{new_per * k:.2f} s instead of {seconds:g} s")
        per, seconds = new_per, new_per * k
    if isinstance(per, float) and per.is_integer():
        per = int(per)
    frames = round(seconds * fps)
    index = [_card_at(f, fps, per, k) for f in range(frames)]
    cuts = [f for f in range(1, frames) if index[f] != index[f - 1]]
    return {"per": per, "bpm": bpm, "beats": beats, "frames": frames, "cuts": cuts, "seconds": seconds,
            "cards": list(cards), "fps": fps, "note": note}


# ---------- tools ----------

def have_playwright() -> bool:
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return False
    return True


def find_ffmpeg() -> str | None:
    """WRAPPED_FFMPEG, then ffmpeg on PATH, then where winget puts it on Windows."""
    env = os.environ.get("WRAPPED_FFMPEG")
    if env and (os.path.isfile(env) or shutil.which(env)):
        return env if os.path.isfile(env) else shutil.which(env)
    if shutil.which("ffmpeg"):
        return shutil.which("ffmpeg")
    local = os.environ.get("LOCALAPPDATA")
    if sys.platform == "win32" and local:
        winget = Path(local) / "Microsoft" / "WinGet"
        if (winget / "Links" / "ffmpeg.exe").is_file():
            return str(winget / "Links" / "ffmpeg.exe")
        found = sorted(glob.glob(str(winget / "Packages" / "*FFmpeg*" / "*" / "bin" / "ffmpeg.exe")))
        if found:
            return found[-1]
    return None


def install_help(playwright: bool, ffmpeg: bool) -> list[str]:
    missing = [name for name, ok in (("Playwright", playwright), ("ffmpeg", ffmpeg)) if not ok]
    lines = [f"video:    needs {' and '.join(missing)}, not installed here. Install, then run this again:"]
    if not playwright:
        # this Python's own pip: a bare `pip` may belong to another Python than the one running /wrapped
        exe = f'"{sys.executable}"' if " " in sys.executable else sys.executable
        lines.append(f"  {exe} -m pip install playwright")
        lines.append("  (pip says externally-managed-environment? make a virtual environment first:"
                     " python3 -m venv ~/.venvs/wrapped)")
        lines.append(f"  (no Chrome or Edge installed? also run: {exe} -m playwright install chromium)")
    if not ffmpeg:
        lines.append({"win32": "  winget install Gyan.FFmpeg", "darwin": "  brew install ffmpeg"}.get(
            sys.platform, "  sudo apt install ffmpeg    (or your system's package manager)"))
    return lines


def verify_page(page: str, facts: dict, answers: dict) -> dict:
    return verify.verify(page, facts, answers)


# ---------- rendering ----------

def _launch(pw):
    from playwright.sync_api import Error as PlaywrightError
    for channel in ("chrome", "msedge", None):
        try:
            return pw.chromium.launch(channel=channel) if channel else pw.chromium.launch()
        except PlaywrightError:
            continue
    raise RenderError("Playwright could not start a browser: install Chrome or Edge, "
                      "or run: python -m playwright install chromium")


def render(page_path: Path, p: dict, audio: Path, mp4: Path, ffmpeg: str) -> None:
    """Screenshot film mode at every frame and pipe the frames, with the audio, into ffmpeg."""
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    url = f"{Path(page_path).resolve().as_uri()}?film=1&cards={','.join(p['cards'])}&per={p['per']!r}"
    part = mp4.with_name(mp4.name + ".part")
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "image2pipe", "-framerate", str(p["fps"]), "-c:v", "png", "-i", "-",
           "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(p["fps"]),
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-f", "mp4", str(part)]
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err)
        try:
            with sync_playwright() as pw:
                browser = _launch(pw)
                try:
                    tab = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
                    tab.goto(url)
                    tab.wait_for_function("window.__filmReady === true", timeout=30000)
                    tab.evaluate("document.fonts.ready.then(() => true)")
                    for f in range(p["frames"]):
                        shown = tab.evaluate("t => window.__film(t)", f / p["fps"])
                        want = p["cards"][_card_at(f, p["fps"], p["per"], len(p["cards"]))]
                        if shown != want:
                            raise RenderError(f"frame {f} shows the {shown} card, expected {want}")
                        proc.stdin.write(tab.screenshot(type="png"))
                finally:
                    browser.close()
            proc.stdin.close()
            code = proc.wait()
        except PlaywrightError as exc:
            proc.kill()
            proc.wait()
            part.unlink(missing_ok=True)
            raise RenderError("the browser failed: " + (str(exc).strip().splitlines() or ["unknown error"])[0]) \
                from None
        except OSError as exc:              # ffmpeg stopped taking frames (BrokenPipeError is an OSError)
            proc.kill()
            proc.wait()
            part.unlink(missing_ok=True)
            err.seek(0)
            detail = err.read().decode("utf-8", "replace").strip().splitlines()
            raise RenderError("ffmpeg failed: " + (detail[-1] if detail else str(exc))) from None
        except BaseException:
            proc.kill()
            proc.wait()
            part.unlink(missing_ok=True)
            raise
        if code != 0:
            err.seek(0)
            detail = err.read().decode("utf-8", "replace").strip().splitlines()
            part.unlink(missing_ok=True)
            raise RenderError("ffmpeg failed: " + (detail[-1] if detail else f"exit code {code}"))
    publish(part, mp4)


def publish(part: Path, mp4: Path) -> None:
    """Move the finished .part file into place. A video open in a player (Windows) is a one-line error."""
    try:
        os.replace(part, mp4)
    except PermissionError:
        Path(part).unlink(missing_ok=True)
        raise RenderError(f"close {Path(mp4).name} and rerun (it is open in another program, so it can't be "
                          "replaced)") from None


# ---------- command line ----------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--no-open", action="store_true", help="don't open the video when it's built")
    a = ap.parse_args(argv)
    cfgmod.safe_console()
    out = Path(cfgmod.expand(a.out_dir))
    try:
        cfg = cfgmod.load(out / "wrapped.toml")
    except (cfgmod.ConfigError, tomllib.TOMLDecodeError, OSError) as exc:
        print(f"video:    settings: {exc}")
        return 1
    if not cfg["outputs"]["video"]:
        print("video:    switched off (outputs.video = false in wrapped.toml), nothing built")
        return 0
    page_path = out / "wrapped.html"
    if not page_path.is_file() or not (out / "facts.json").is_file():
        print(f"video:    no wrapped.html and facts.json in {out.as_posix()}: run run.py first")
        return 1
    try:
        page = page_path.read_text(encoding="utf-8")
        facts = json.loads((out / "facts.json").read_text(encoding="utf-8"))
        answers = (json.loads((out / "answers.json").read_text(encoding="utf-8-sig"))
                   if (out / "answers.json").is_file() else {})
    except (json.JSONDecodeError, OSError, UnicodeDecodeError) as exc:
        print(f"video:    could not read the page, facts.json or answers.json in {out.as_posix()}: {exc}")
        return 1
    result = verify_page(page, facts, answers)
    if not result["ok"]:
        for line in result["problems"]:
            print("PROBLEM", line)
        print("video:    FAILED, the page does not pass verification against facts.json; nothing rendered. "
              "Run run.py again to rebuild it.")
        return 1

    built = card_keys(page)
    wanted = cfg["video"]["cards"]
    cards = [k for k in wanted if k in built]
    if not cards:
        such = f"; name some that are, such as {', '.join(built[:3])}" if built else ""
        print(f"video:    none of the cards in video.cards ({', '.join(wanted) or 'empty'}) are on the page, they were "
              f"all skipped{such}")
        return 1
    try:
        p = plan(cards, cfg["video"]["seconds"])
    except PlanError as exc:
        print(f"video:    {exc}")
        return 1

    ffmpeg = find_ffmpeg()
    playwright = have_playwright()
    if not (playwright and ffmpeg):
        print("\n".join(install_help(playwright, bool(ffmpeg))))
        return 1

    if p["note"]:
        print(f"video:    {p['note']}")
    left_out = [k for k in wanted if k not in built]
    if left_out:
        print(f"video:    {len(left_out)} of the video cards were skipped on the page and drop out: "
              f"{', '.join(left_out)}")
    print(f"video:    rendering {p['frames']} frames ({len(cards)} cards, {p['per']:g} s each, "
          f"{p['bpm']:.4g} bpm), this can take a minute or two")
    mp4 = out / "wrapped.mp4"
    with tempfile.TemporaryDirectory(prefix="wrapped-video-", ignore_cleanup_errors=True) as tmp:
        audio = Path(tmp) / "score.wav"
        length = p["frames"] / p["fps"]
        audio.write_bytes(score.render(length, p["bpm"], int(cfg["video"]["seed"]))
                          if cfg["video"]["music"] else score.silence(length))
        try:
            render(page_path, p, audio, mp4, ffmpeg)
        except RenderError as exc:
            plain = "could not start" in str(exc) or str(exc).startswith("close ")
            print(f"video:    {exc}" if plain else f"video:    could not render: {exc}")
            return 1
    print(f"video:    {mp4.as_posix()} ({length:g} s, {'music' if cfg['video']['music'] else 'silent'})")
    link = mp4.resolve().as_uri()
    print(f"link:     {link}")
    if cfg["outputs"]["open"] and not a.no_open:
        import webbrowser
        if not webbrowser.open(link):
            print("open:     couldn't open a player here; use the link above")
    return 0


if __name__ == "__main__":
    sys.exit(main())
