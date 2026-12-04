"""Download a chess.com player's games through the public API and cache them as JSON."""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

USER_AGENT = "chess-review-tool"
API = "https://api.chess.com/pub/player/{u}/games/archives"
STATS = "https://api.chess.com/pub/player/{u}/stats"
LAST_ERROR: str | None = None  # why the last download failed (None = it worked)


@dataclass
class GameRecord:
    id: str
    pgn: str
    user_color: str  # "white" | "black"
    time_class: str
    end_time: int
    white: str
    black: str
    result: str  # the user's result string from chess.com, e.g. "win", "checkmated"
    white_rating: int | None = None
    black_rating: int | None = None


def urlopen_json(url: str, timeout: float = 30) -> dict:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _record(g: dict, username: str) -> GameRecord | None:
    if g.get("rules", "chess") != "chess" or not g.get("pgn"):
        return None
    u = username.lower()
    if g["white"]["username"].lower() == u:
        color = "white"
    elif g["black"]["username"].lower() == u:
        color = "black"
    else:
        return None
    return GameRecord(
        id=g["url"].rstrip("/").split("/")[-1],
        pgn=g["pgn"],
        user_color=color,
        time_class=g.get("time_class", ""),
        end_time=int(g.get("end_time", 0)),
        white=g["white"]["username"],
        black=g["black"]["username"],
        result=g[color].get("result", ""),
        white_rating=g["white"].get("rating"),
        black_rating=g["black"].get("rating"),
    )


def player_exists(username: str, http_get=urlopen_json) -> bool | None:
    """True/False if chess.com knows this player; None if chess.com couldn't be reached."""
    try:
        http_get(f"https://api.chess.com/pub/player/{username.strip().lower()}")
        return True
    except HTTPError as e:
        return False if e.code in (404, 410) else None
    except (URLError, TimeoutError, OSError, ValueError):
        return None


def user_rating(username: str, http_get=urlopen_json) -> int | None:
    """The player's highest current chess.com rating (rapid, blitz, bullet or daily), or None."""
    try:
        stats = http_get(STATS.format(u=username.lower()))
    except (URLError, HTTPError, TimeoutError, OSError, ValueError):
        return None
    ratings = [v["last"]["rating"] for k, v in stats.items()
               if k.startswith("chess_") and isinstance(v, dict) and "last" in v]
    return max(ratings) if ratings else None


def load_cached(cache_dir: Path) -> list[GameRecord]:
    recs = []
    for p in cache_dir.glob("*.json"):
        if p.name.startswith("_"):
            continue
        try:
            recs.append(GameRecord(**json.loads(p.read_text(encoding="utf-8"))))
        except (ValueError, TypeError, UnicodeDecodeError):
            continue  # a damaged cache file: it's downloaded again next time
    return sorted(recs, key=lambda r: r.end_time)


def fetch_games(username: str, cache_dir: Path, http_get=urlopen_json) -> list[GameRecord]:
    """Fetch new games into cache_dir and return all cached standard games, oldest first.

    Months already fetched are skipped, except the two newest, which may still be growing.
    Network failures are reported as a warning; cached games are still returned.
    """
    global LAST_ERROR
    LAST_ERROR = None
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    months_file = cache_dir / "_months.json"
    done = set(json.loads(months_file.read_text())) if months_file.exists() else set()
    try:
        archives = http_get(API.format(u=username.lower()))["archives"]
        recent = set(archives[-2:])
        for url in archives:
            if url in done and url not in recent:
                continue
            for g in http_get(url).get("games", []):
                rec = _record(g, username)
                if rec:
                    (cache_dir / f"{rec.id}.json").write_text(json.dumps(asdict(rec)), encoding="utf-8")
            done.add(url)
        months_file.write_text(json.dumps(sorted(done)))
    except (URLError, HTTPError, TimeoutError, OSError, KeyError, ValueError) as e:
        LAST_ERROR = str(e)
        print(f"Warning: could not download games ({e}); using cached games.", file=sys.stderr)
    return load_cached(cache_dir)


def _quick_json(url: str) -> dict:
    return urlopen_json(url, timeout=5)


def puzzle_seed(username: str, http_get=_quick_json) -> int | None:
    """The rating to start puzzles from: chess.com rapid, else blitz, else the highest current rating.

    Asked only once, for the very first puzzle, with a short wait: offline, the saved rating is used.
    """
    try:
        stats = http_get(STATS.format(u=username.lower()))
    except (URLError, HTTPError, TimeoutError, OSError, ValueError):
        return None
    ratings = {k: v["last"]["rating"] for k, v in stats.items()
               if k.startswith("chess_") and isinstance(v, dict) and "last" in v}
    for key in ("chess_rapid", "chess_blitz"):
        if key in ratings:
            return ratings[key]
    return max(ratings.values()) if ratings else None
