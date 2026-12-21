"""Games you add yourself (add-game.bat): pasted PGN text or PGN files, kept in data/imported.

Useful for games against chess.com's bots (chess.com doesn't publish those) and games from other sites.
"""
from __future__ import annotations

import hashlib
import io
import re
import shutil
import sys
import tempfile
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


def _safe_id(raw: str, pgn_text: str) -> str:
    """Game ids become file names: only letters, digits and '-' are allowed."""
    safe = re.sub(r"[^A-Za-z0-9-]", "", raw)
    return safe or "pgn-" + hashlib.sha1(pgn_text.encode("utf-8")).hexdigest()[:12]


def _end_time(h: chess.pgn.Headers) -> int:
    date = h.get("EndDate") or h.get("UTCDate") or h.get("Date") or ""
    clock = h.get("EndTime") or h.get("UTCTime") or "12:00:00"
    # The time may name its zone: "16:21:53 GMT+0000" (converted), or "16:21:53 PDT" (the name is left out).
    m = re.match(r"(\d{1,2}:\d{2}:\d{2})(?:\s*(?:GMT|UTC)([+-]\d{4})?\b)?", clock)
    offset = (m.group(2) or "+0000") if m and re.search("GMT|UTC", clock) else ""
    tries = [(f"{date} {m.group(1)} {offset}".strip(), "%Y.%m.%d %H:%M:%S" + (" %z" if offset else ""))] if m else []
    for text, fmt in tries + [(date, "%Y.%m.%d")]:
        try:
            return int(datetime.strptime(text, fmt).timestamp())
        except (ValueError, OSError, OverflowError):  # OSError: Windows can't convert dates before 1970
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
                id=_safe_id(_game_id(game, text), text),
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


# --- Adding games: pasted text or files (used by add-game.bat) ---

RESULT_AT_END = re.compile(r"(1-0|0-1|1/2-1/2|\*)\s*$")


def read_pasted_pgn(ask=input) -> str:
    """Read pasted PGN text line by line. Stops after the game's result (e.g. '1-0'),
    after two empty lines in a row, or when the input ends."""
    lines: list[str] = []
    blanks = 0
    while True:
        try:
            line = ask("")
        except EOFError:
            break
        lines.append(line)
        if not line.strip():
            blanks += 1
            if blanks >= 2 and any(l.strip() for l in lines):
                break
            continue
        blanks = 0
        if not line.lstrip().startswith("[") and RESULT_AT_END.search(line):
            break
    return "\n".join(lines).strip() + "\n"


def game_ids(text: str, username: str) -> list[str]:
    """The ids of the games of `username` in this PGN text."""
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "g.pgn").write_text(text, encoding="utf-8")
        return [r.id for r in import_games(Path(tmp), username)]


def _count_games(text: str, username: str) -> int:
    return len(game_ids(text, username))


def _free_name(dest: Path, name: str) -> Path:
    path, n = dest / name, 2
    while path.exists():
        path = dest / f"{Path(name).stem}-{n}{Path(name).suffix}"
        n += 1
    return path


def add_pasted(text: str, dest: Path, username: str) -> int:
    """Save pasted games that `username` played in. Returns how many games were added."""
    n = _count_games(text, username)
    if n:
        dest = Path(dest)
        dest.mkdir(parents=True, exist_ok=True)
        _free_name(dest, f"added-{datetime.now():%Y-%m-%d-%H%M%S}.pgn").write_text(text, encoding="utf-8")
    return n


def add_files(paths, dest: Path, username: str) -> int:
    """Copy game files (e.g. dragged onto add-game.bat) that contain games of `username`."""
    dest = Path(dest)
    total = 0
    for p in map(Path, paths):
        if not p.is_file():
            print(f"Not found: {p}", file=sys.stderr)
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        n = _count_games(text, username)
        if not n:
            print(f"No games of {username} found in {p.name}; skipped.", file=sys.stderr)
            continue
        dest.mkdir(parents=True, exist_ok=True)
        _free_name(dest, p.name if p.suffix.lower() in EXTENSIONS else p.name + ".pgn").write_text(text, encoding="utf-8")
        total += n
    return total


def migrate_import_folder(old: Path, dest: Path) -> None:
    """Older versions used a visible `import` folder; move its games to data/imported."""
    old = Path(old)
    if not old.is_dir():
        return
    for p in old.iterdir():
        if p.is_file() and p.suffix.lower() in EXTENSIONS and p.name.lower() != "readme.txt":
            Path(dest).mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), str(_free_name(Path(dest), p.name)))
    readme = old / "README.txt"
    if readme.exists():
        readme.unlink()
    try:
        old.rmdir()
    except OSError:
        pass  # something else is still in there: leave it alone
