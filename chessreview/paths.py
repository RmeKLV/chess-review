"""Where the app keeps its files."""
from __future__ import annotations

import sys
from pathlib import Path


def app_root() -> Path:
    """The folder with config.json, data/, reports/ and engine/.

    Packaged app (PyInstaller): the folder of ChessReview.exe. From source: the project folder.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
