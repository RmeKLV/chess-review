"""Is there a newer Chess Review? One request to GitHub's public "latest release" address."""
from __future__ import annotations

import json
from urllib.request import Request, urlopen

from .fetch import USER_AGENT

RELEASES_PAGE = "https://github.com/RmeKLV/chess-review/releases/latest"
LATEST_API = "https://api.github.com/repos/RmeKLV/chess-review/releases/latest"


def _get_json(url: str) -> dict:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    with urlopen(req, timeout=10) as resp:
        return json.load(resp)


def parse_version(v) -> tuple[int, ...] | None:
    """"v1.2.0" or "1.2.0" -> (1, 2, 0); anything else -> None."""
    if not isinstance(v, str):
        return None
    parts = v.strip().lstrip("vV").split(".")
    if not 1 <= len(parts) <= 4 or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def newer_version(current: str, http_get=_get_json) -> str | None:
    """The latest released version if it is newer than `current`, else None (also when offline)."""
    try:
        data = http_get(LATEST_API)
    except Exception:  # offline, GitHub down, rate-limited, bad answer: just no notice
        return None
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    latest, mine = parse_version(data.get("tag_name")), parse_version(current)
    if latest is None or mine is None or latest <= mine:
        return None
    return ".".join(map(str, latest))
