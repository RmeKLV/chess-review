"""Games you add yourself: PGN files dropped into the `import` folder.

Useful for games against chess.com's bots (chess.com doesn't publish those) and games from other sites.
"""
from __future__ import annotations

import hashlib
import io
import sys
from datetime import datetime
from pathlib import Path

import chess.pgn

from .fetch import GameRecord

EXTENSIONS = (".pgn", ".txt")


def _game_id(game: chess.pgn.Game, pgn_text: str) -> str:
    link = game.headers.get("Link", "")
    if "chess.com/game/" in link:
        parts = link.split("?")[0].rstrip("/").split("/")
        if len(parts) >= 2 and parts[-1].isdigit():
            # Live games keep chess.com's own id, so a game that is also downloaded isn't counted twice.
            return parts[-1] if parts[-2] in ("live", "daily") else f"{parts[-2]}-{parts[-1]}"
    return "pgn-" + hashlib.sha1(pgn_text.encode("utf-8")).hexdigest()[:12]


def _end_time(h: chess.pgn.Headers) -> int:
    date = h.get("EndDate") or h.get("UTCDate") or h.get("Date") or ""
    clock = h.get("EndTime") or h.get("UTCTime") or "12:00:00"
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d"):
        try:
            return int(datetime.strptime(f"{date} {clock}" if "%H" in fmt else date, fmt).timestamp())
        except ValueError:
            continue
    return 0


def _result_for(result: str, color: str) -> str:
    if result == "1/2-1/2":
        return "agreed"
    if result not in ("1-0", "0-1"):
        return "unfinished"
    return "win" if (result == "1-0") == (color == "white") else "lost"


def _rating(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def import_games(folder: Path, username: str) -> list[GameRecord]:
    """Read every game in folder/*.pgn and *.txt that `username` played in."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    user = username.lower()
    recs: list[GameRecord] = []
    for path in sorted(p for p in folder.iterdir() if p.suffix.lower() in EXTENSIONS):
        stream = io.StringIO(path.read_text(encoding="utf-8", errors="replace"))
        index = 0
        while True:
            game = chess.pgn.read_game(stream)
            if game is None:
                break
            index += 1
            h = game.headers
            if game.errors or not any(True for _ in game.mainline_moves()):
                continue
            white, black = h.get("White", "?"), h.get("Black", "?")
            if white.lower() == user:
                color = "white"
            elif black.lower() == user:
                color = "black"
            else:
                print(f"Skipping a game in {path.name}: {username} didn't play in it ({white} vs {black}).", file=sys.stderr)
                continue
            text = str(game)
            opponent = black if color == "white" else white
            is_bot = "bot" in h.get("Event", "").lower() or opponent.upper().endswith("-BOT")
            recs.append(GameRecord(
                id=_game_id(game, text),
                pgn=text,
                user_color=color,
                time_class="vs bot" if is_bot else "imported",
                end_time=_end_time(h) + index,  # keeps games from the same day in file order
                white=white,
                black=black,
                result=_result_for(h.get("Result", "*"), color),
                white_rating=_rating(h.get("WhiteElo")),
                black_rating=_rating(h.get("BlackElo")),
            ))
    return recs
