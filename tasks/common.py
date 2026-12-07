"""Helpers shared by every POC robot."""

import json
import os
from pathlib import Path

from robocorp import browser

ROOT = Path(__file__).resolve().parent.parent


def output_dir(name: str) -> Path:
    """Where a robot saves its files.

    ROBOT_ARTIFACTS is set by run.py, RCC and Control Room (files there are
    kept as run artifacts). Without it, files go to output/<name>.
    """
    base = os.environ.get("ROBOT_ARTIFACTS")
    path = Path(base) if base else ROOT / "output" / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings() -> dict:
    """Settings from config.json in the project folder (email mode, recipients)."""
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def setup_browser(slowmo: int = 0) -> None:
    """Visible browser by default (good for demos); set POC_HEADLESS=1 to hide it."""
    browser.configure(
        browser_engine="chromium",
        headless=os.environ.get("POC_HEADLESS", "0") == "1",
        screenshot="only-on-failure",
        slowmo=int(os.environ.get("POC_SLOWMO", slowmo)),
    )
