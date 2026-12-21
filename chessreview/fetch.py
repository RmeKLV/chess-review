"""Download a chess.com player's games through the public API and cache them as JSON."""
from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass, replace
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

USER_AGENT = "chess-review-tool"
API = "https://api.chess.com/pub/player/{u}/games/archives"
STATS = "https://api.chess.com/pub/player/{u}/stats"
LAST_ERROR: str | None = None  # why the last download failed (None = it worked)
# Everything a failed download can raise (HTTPException: the connection was cut mid-answer).
NETWORK_ERRORS = (URLError, HTTPError, HTTPException, TimeoutError, OSError, ValueError)
DRAWS = {"agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"}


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
    name = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]+", name):
        return False  # chess.com names have only these characters
    try:
        http_get(f"https://api.chess.com/pub/player/{name}")
        return True
    except HTTPError as e:
        return False if e.code in (404, 410) else None
    except NETWORK_ERRORS:
        return None


def user_rating(username: str, http_get=urlopen_json) -> int | None:
    """The player's highest current chess.com rating (rapid, blitz, bullet or daily), or None."""
    try:
        stats = http_get(STATS.format(u=username.lower()))
    except NETWORK_ERRORS:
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
            continue  # a damaged cache file: skipped
    return sorted(recs, key=lambda r: r.end_time)


def _seen_by(rec: GameRecord, username: str) -> GameRecord | None:
    """The saved game from this player's side; None if they didn't play in it. (The cache can hold games
    of more than one player, when the username was changed.)"""
    me, opponent = (rec.white, rec.black) if rec.user_color == "white" else (rec.black, rec.white)
    if me.lower() == username.lower():
        return rec
    if opponent.lower() != username.lower():
        return None
    result = rec.result if rec.result in DRAWS else "lost" if rec.result == "win" else "win"
    return replace(rec, user_color="black" if rec.user_color == "white" else "white", result=result)


MONTHS_FORMAT = 2


def _finished_months(months_file: Path) -> set[str]:
    """Months that don't need downloading again. A damaged list counts as empty, and so does one from
    version 1.4.0 or older: those could mark a month as finished while it was still going on."""
    try:
        data = json.loads(months_file.read_text(encoding="utf-8"))
        return set(data["finished"]) if data["format"] == MONTHS_FORMAT else set()
    except (OSError, ValueError, TypeError, KeyError):
        return set()


def fetch_games(username: str, cache_dir: Path, http_get=urlopen_json) -> list[GameRecord]:
    """Fetch new games into cache_dir and return this player's cached standard games, oldest first.

    A month is finished, and not fetched again, once it was fetched while two newer months existed;
    the two newest may still be growing.
    Network failures are reported as a warning; cached games are still returned.
    """
    global LAST_ERROR
    LAST_ERROR = None
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    months_file = cache_dir / "_months.json"
    done = _finished_months(months_file)
    before = set(done)
    try:
        archives = http_get(API.format(u=username.lower()))["archives"]
        recent = set(archives[-2:])
        for url in archives:
            if url in done:
                continue
            for g in http_get(url).get("games", []):
                rec = _record(g, username)
                if rec:
                    (cache_dir / f"{rec.id}.json").write_text(json.dumps(asdict(rec)), encoding="utf-8")
            if url not in recent:
                done.add(url)
    except (*NETWORK_ERRORS, KeyError) as e:
        LAST_ERROR = str(e)
        print(f"Warning: could not download games ({e}); using cached games.", file=sys.stderr)
    if done != before:  # also after a failure, so the next try continues from there
        months_file.write_text(json.dumps({"format": MONTHS_FORMAT, "finished": sorted(done)}), encoding="utf-8")
    return [r for r in (_seen_by(rec, username) for rec in load_cached(cache_dir)) if r]


def _quick_json(url: str) -> dict:
    return urlopen_json(url, timeout=5)


def puzzle_seed(username: str, http_get=_quick_json) -> int | None:
    """The rating to start puzzles from: chess.com rapid, else blitz, else the highest current rating.

    Asked only once, for the very first puzzle, with a short wait: offline, the saved rating is used.
    """
    try:
        stats = http_get(STATS.format(u=username.lower()))
    except NETWORK_ERRORS:
        return None
    ratings = {k: v["last"]["rating"] for k, v in stats.items()
               if k.startswith("chess_") and isinstance(v, dict) and "last" in v}
    for key in ("chess_rapid", "chess_blitz"):
        if key in ratings:
            return ratings[key]
    return max(ratings.values()) if ratings else None
