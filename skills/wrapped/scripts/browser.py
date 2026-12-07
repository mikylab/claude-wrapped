"""Find a Chrome, Edge or Chromium that is already installed, and use it headless. Stdlib only.

Used for the Year in Review PDF and the per-card images. Nothing is downloaded and no page is fetched from the
network: the browser only ever opens a local file that /wrapped itself wrote.
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

PATH_NAMES = ["chrome", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge",
              "microsoft-edge", "microsoft-edge-stable"]
WINDOWS_APPS = ["Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe",
                "Chromium/Application/chrome.exe"]
MAC_APPS = ["Google Chrome.app/Contents/MacOS/Google Chrome", "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "Chromium.app/Contents/MacOS/Chromium"]
LINUX_PATHS = ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/snap/bin/chromium",
               "/usr/bin/microsoft-edge"]


def standard_paths(platform: str, env) -> list[str]:
    if platform == "win32":
        roots = [env.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        return [f"{r.rstrip('/')}/{app}" for app in WINDOWS_APPS for r in roots if r]
    if platform == "darwin":
        roots = ["/Applications"] + ([env["HOME"].rstrip("/") + "/Applications"] if env.get("HOME") else [])
        return [f"{r}/{app}" for app in MAC_APPS for r in roots]
    return list(LINUX_PATHS)


def find_browser(cfg: dict | None = None, env=None, platform: str | None = None, exists=None, which=None) -> str | None:
    """Order: the outputs.browser setting, WRAPPED_BROWSER, standard install paths, then names on PATH."""
    env = os.environ if env is None else env
    platform = platform or sys.platform
    exists = exists or os.path.isfile
    which = which or shutil.which
    for candidate in (((cfg or {}).get("outputs") or {}).get("browser"), env.get("WRAPPED_BROWSER")):
        if candidate:
            candidate = os.path.expanduser(str(candidate))
            if exists(candidate):
                return candidate
            if which(candidate):
                return which(candidate)
    for candidate in standard_paths(platform, env):
        if exists(candidate):
            return candidate
    for name in PATH_NAMES:
        if which(name):
            return which(name)
    return None


class OutputLocked(PermissionError):
    """An earlier output file could not be replaced, usually because it is open in another program (Windows)."""

    def __init__(self, path):
        self.path = Path(path)
        super().__init__(f"close {self.path.name} and rerun (it is open in another program, so it can't be replaced)")


def remove_old(path) -> None:
    """Delete an earlier output before writing it again; a locked file becomes OutputLocked, not a traceback."""
    try:
        Path(path).unlink(missing_ok=True)
    except PermissionError:
        raise OutputLocked(path) from None


def headless_flags(profile: str) -> list[str]:
    # a throwaway profile, so this never touches (or waits on) the person's own browser session; a mock keychain and
    # a basic password store, so it never asks the OS keyring (a macOS prompt, a Linux keyring unlock) for anything
    flags = ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
             "--disable-extensions", "--hide-scrollbars", "--use-mock-keychain", "--password-store=basic",
             f"--user-data-dir={profile}"]
    if hasattr(os, "geteuid") and os.geteuid() == 0:    # Chrome will not start sandboxed as root (containers)
        flags.append("--no-sandbox")
    return flags


def _headless(browser: str, args: list[str], timeout: float) -> bool:
    with tempfile.TemporaryDirectory(prefix="wrapped-browser-", ignore_cleanup_errors=True) as profile:
        cmd = [browser, *headless_flags(profile), *args]
        try:
            # no pipes: a browser's child processes can hold a pipe open past the timeout and hang the wait (Windows)
            subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            return False
    return True


def _made(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def print_pdf(browser: str, html: Path, pdf: Path, timeout: float = 90) -> bool:
    """Print a local HTML file to PDF. Page size, margins and page numbers come from the file's own CSS."""
    pdf = Path(pdf).resolve()
    remove_old(pdf)
    ok = _headless(browser, ["--no-pdf-header-footer", f"--print-to-pdf={pdf}", Path(html).resolve().as_uri()],
                   timeout)
    return ok and _made(pdf)


def screenshot(browser: str, url: str, png: Path, width: int, height: int, timeout: float = 90,
               transparent: bool = False) -> bool:
    png = Path(png).resolve()
    remove_old(png)
    args = [f"--screenshot={png}", f"--window-size={width},{height}", "--force-device-scale-factor=1"]
    if transparent:
        args.append("--default-background-color=00000000")
    ok = _headless(browser, [*args, url], timeout)
    return ok and _made(png)


def png_size(path: Path) -> tuple[int, int]:
    """Width and height from a PNG header. ValueError for anything that is not a whole PNG header."""
    with open(path, "rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a PNG")
    return struct.unpack(">II", head[16:24])
