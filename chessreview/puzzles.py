"""Puzzles: playing one, the puzzle rating, and picking the next one."""
from __future__ import annotations

import functools
import os
import random
import re
import threading
from pathlib import Path
from typing import Callable

import chess
import chess.engine

from . import core, puzzledb
from .analyse import _terminal_score
from .engines import KeptEngine
from .grading import MATE_SCORE, grade, score_to_cp
from .puzzledb import Puzzle
from .report import _date, _opponent

OWN_SHARE = 0.2        # share of puzzles from the user's own games, when one is due
WEAK_SHARE = 0.5       # of the rest: share aimed at a weak theme
OWN_RETRY_AFTER = 10   # a missed own-game puzzle comes back after this many other puzzles
OWN_NODES = 300_000  # engine work to judge an alternative move in an own-game puzzle (about a second in all)
FULL_RANGE = (400, 3000)
NO_DB = "Puzzles aren't installed. Reinstall Chess Review."
ALL_DONE = "You've solved every puzzle in this set."

TACTICAL_THEMES = {
    "fork", "pin", "skewer", "hangingPiece", "discoveredAttack", "doubleCheck", "mate", "mateIn1", "mateIn2",
    "mateIn3", "backRankMate", "deflection", "attraction", "sacrifice", "trappedPiece", "xRayAttack",
    "zugzwang", "intermezzo", "clearance", "interference", "capturingDefender", "defensiveMove", "quietMove",
    "promotion", "advancedPawn",
}
_NAMES = {"xRayAttack": "X-ray attack"}


# ---------- rating ----------
def expected(user: float, puzzle: float) -> float:
    return 1 / (1 + 10 ** ((puzzle - user) / 400))


def k_factor(count: int) -> int:
    """count: puzzles finished before this one. Moves fast at first so the rating finds the player's level."""
    return 60 if count < 15 else 40 if count < 30 else 20


def window(count: int) -> int:
    return 150 if count < 15 else 100


def update(user: float, puzzle: float, solved: bool, count: int) -> float:
    return user + k_factor(count) * ((1 if solved else 0) - expected(user, puzzle))


# ---------- playing a Lichess puzzle ----------
def legal_map(board: chess.Board) -> dict[str, list[str]]:
    """From-square -> target squares of every legal move (for the board's move dots)."""
    out: dict[str, list[str]] = {}
    for mv in board.legal_moves:
        targets = out.setdefault(chess.square_name(mv.from_square), [])
        to = chess.square_name(mv.to_square)
        if to not in targets:
            targets.append(to)
    return out


class Play:
    """One Lichess puzzle in progress. The first listed move is the opponent's; then the user's moves
    alternate with the opponent's replies. Any wrong move, the hint or the solution means a miss."""

    def __init__(self, p: Puzzle):
        self.puzzle = p
        self.board = chess.Board(p.fen)
        self.first_move = p.moves[0]
        self.board.push_uci(self.first_move)
        self.start_fen = self.board.fen()
        self.color = "white" if self.board.turn == chess.WHITE else "black"
        self.idx = 1  # index in p.moves of the user's next move
        self.failed = False
        self.done = False

    def legal(self) -> dict[str, list[str]]:
        return legal_map(self.board)

    def move(self, uci: str) -> dict:
        try:
            mv = chess.Move.from_uci(uci)
        except ValueError:
            mv = None
        if self.done or mv is None or mv not in self.board.legal_moves:
            return {"ok": False, "error": "That move isn't legal."}
        want = self.puzzle.moves[self.idx]
        after = self.board.copy()
        after.push(mv)
        if uci != want and not after.is_checkmate():
            self.failed = self.done = True
            return {"ok": True, "result": "wrong", "best": want, "fens": [after.fen()], "reply": None, "legal": {}}
        self.board = after
        fens = [after.fen()]
        self.idx += 1
        if self.idx >= len(self.puzzle.moves) or after.is_checkmate():
            self.done = True
            return {"ok": True, "result": "solved", "fens": fens, "reply": None, "legal": {}}
        reply = self.puzzle.moves[self.idx]
        self.board.push_uci(reply)
        self.idx += 1
        fens.append(self.board.fen())
        return {"ok": True, "result": "continue", "fens": fens, "reply": reply, "legal": self.legal()}

    def hint(self) -> str:
        self.failed = True
        return self.puzzle.moves[self.idx][:2]

    def solution(self) -> dict:
        self.failed = self.done = True
        b = self.board.copy()
        ucis = self.puzzle.moves[self.idx:]
        fens = []
        for u in ucis:
            b.push_uci(u)
            fens.append(b.fen())
        return {"ucis": ucis, "fens": fens}


# ---------- themes ----------
def label_theme(label: str | None) -> str | None:
    """The Lichess theme that trains what a review label says went wrong."""
    if not label:
        return None
    if label.startswith(("Left your", "Missed a free")):
        return "hangingPiece"
    m = re.match(r"Missed checkmate in (\d+)", label)
    if m:
        n = int(m.group(1))
        return f"mateIn{n}" if n <= 3 else "mate"
    if label.startswith("Walked into checkmate"):
        return "defensiveMove"
    return None


def theme_name(t: str) -> str:
    if t in _NAMES:
        return _NAMES[t]
    words = re.sub(r"([A-Z])", r" \1", t).replace("In", "in").lower().strip()
    words = re.sub(r"in(\d)", r"in \1", words)
    return words[:1].upper() + words[1:]


# ---------- own-game puzzles ----------
def own_puzzles(analyses: list[dict]) -> list[dict]:
    """Every mistake or blunder the user made in their reviewed games, as a find-the-better-move puzzle."""
    out = []
    for a in analyses:
        for m in a.get("moves", []):
            if m.get("is_user") and m.get("grade") in ("mistake", "blunder") and m.get("best_uci"):
                out.append({"id": f"g:{a['id']}:{m['ply']}", "fen": m["fen_before"], "best_uci": m["best_uci"],
                            "played_san": m["san"], "opponent": _opponent(a), "date": _date(a)[:10],
                            "url": f"/reports/game_{a['id']}.html#ply={m['ply'] - 1}"})
    return out


def check_own(fen: str, uci: str, best_uci: str, engine_path: Path | None, analyse=None) -> tuple[bool, str | None]:
    """Is `uci` a good answer to an own-game puzzle whose engine move is `best_uci`? Returns (accepted, note)."""
    if uci == best_uci:
        return True, None
    board = chess.Board(fen)
    me = board.turn
    best_san = board.san(chess.Move.from_uci(best_uci))

    def run(score_of):
        after = []
        for u in (best_uci, uci):
            b = board.copy()
            b.push_uci(u)
            after.append(_terminal_score(b) or score_of(b))
        return after

    if analyse is not None:
        scores = run(analyse)
    elif engine_path is not None and Path(engine_path).exists():
        from .engines import open_engine
        with open_engine(Path(engine_path), os.cpu_count() or 1, hash_mb=64) as engine:
            scores = run(lambda b: engine.analyse(b, chess.engine.Limit(nodes=OWN_NODES))["score"])
    else:
        return False, None
    best, played = scores

    def mates(score) -> bool:  # a forced mate, or checkmate on the board
        return (score.pov(me).mate() or 0) > 0 or score_to_cp(score, me) >= MATE_SCORE

    if mates(best):
        ok = mates(played)
    else:
        ok = grade(score_to_cp(best, me), score_to_cp(played, me)) is None
    return (True, f"Also good. The engine preferred {best_san}.") if ok else (False, None)


# ---------- the trainer ----------
def _locked(method):
    """The page may call the trainer from several threads at once (e.g. Next while a move is being checked):
    one call at a time, so a slow answer can never land on the next puzzle."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


class Trainer:
    """Endless puzzles near the user's puzzle rating. Progress is kept in data/puzzles.json."""

    def __init__(self, root: Path, seed_rating: Callable[[], int | None], engine_path: Callable[[], Path | None],
                 analyses: Callable[[], list[dict]], rng: random.Random | None = None):
        self._root = Path(root)
        self._seed = seed_rating
        self._engine_path = engine_path
        self._analyses = analyses
        self._rng = rng or random.Random()
        self._own_share = OWN_SHARE
        self._kept = KeptEngine(os.cpu_count() or 1)  # stays open between own-game move checks
        self._check = self._check_own
        self._progress = self._load()
        self._cur: dict | None = None  # {"kind": "lichess", "play": Play} or {"kind": "game", "own": {...}}
        self.session = {"solved": 0, "missed": 0}
        self._lock = threading.RLock()

    # --- storage ---
    def _file(self) -> Path:
        return self._root / "data" / "puzzles.json"

    def _check_own(self, fen: str, uci: str, best_uci: str) -> tuple[bool, str | None]:
        path = self._engine_path()
        if path is None or not Path(path).exists():
            return check_own(fen, uci, best_uci, None)
        limit = chess.engine.Limit(nodes=OWN_NODES)
        return check_own(fen, uci, best_uci, None, analyse=lambda b: self._kept.analyse(path, b, limit)["score"])

    def _load(self) -> dict:
        """The saved progress. Anything damaged or of the wrong kind is dropped, keeping the rest."""
        d = core.read_json(self._file())
        d = d if isinstance(d, dict) else {}

        def num(v, lo, hi):
            return isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi

        def count(v):
            return int(v) if num(v, 0, 10**9) else 0

        def obj(v):
            return v if isinstance(v, dict) else {}

        rating = d.get("rating")
        return {
            "rating": float(rating) if num(rating, 100, 4000) else None,
            "count": count(d.get("count")),   # finished Lichess puzzles (sets the rating's speed)
            "total": count(d.get("total")),   # finished puzzles of any kind (spaces out own-game retries)
            "done": {str(k): bool(v) for k, v in obj(d.get("done")).items()},
            "themes": {str(k): [int(v[0]), int(v[1])] for k, v in obj(d.get("themes")).items()
                       if isinstance(v, list) and len(v) == 2 and num(v[0], 0, 10**9) and num(v[1], 0, 10**9)},
            "own": {str(k): {"solved": bool(v.get("solved")), "due_at": count(v.get("due_at"))}
                    for k, v in obj(d.get("own")).items() if isinstance(v, dict)},
        }

    def _save(self) -> None:
        core.write_json(self._file(), self._progress)

    def full_db(self) -> Path:
        return self._root / "data" / "puzzles_full.db"

    def db(self) -> Path:
        return self.full_db() if puzzledb.count(self.full_db()) > 0 else puzzledb.BUNDLED

    def rating(self) -> float:
        if self._progress["rating"] is None:
            self._progress["rating"] = float((self._seed() or 1200) + 200)
        return self._progress["rating"]

    @_locked
    def stats(self) -> dict:
        full = puzzledb.count(self.full_db())
        return {"ok": True, "rating": round(self.rating()), "set": "full" if full else "slice",
                "puzzles": full or puzzledb.count(puzzledb.BUNDLED), "full": bool(full)}

    @_locked
    def reset(self) -> None:
        self._progress = {"rating": None, "count": 0, "total": 0, "done": {}, "themes": {}, "own": {}}
        self._cur = None
        self.session = {"solved": 0, "missed": 0}
        self._save()

    # --- picking ---
    def weak_themes(self) -> dict[str, float]:
        weights: dict[str, float] = {}
        for a in self._analyses():
            for m in a.get("moves", []):
                t = label_theme(m.get("label")) if m.get("is_user") else None
                if t:
                    weights[t] = weights.get(t, 0) + 1
        for t, (solved, tried) in self._progress["themes"].items():
            if t in TACTICAL_THEMES and tried >= 5 and solved < tried:
                weights[t] = weights.get(t, 0) + (1 - solved / tried) * tried
        return weights

    def _due_own(self) -> list[dict]:
        state, total = self._progress["own"], self._progress["total"]
        due = [p for p in own_puzzles(self._analyses())
               if not state.get(p["id"], {}).get("solved") and state.get(p["id"], {}).get("due_at", 0) <= total]
        return sorted(due, key=lambda p: state.get(p["id"], {}).get("due_at", 0))

    def _pick_lichess(self, db: Path) -> Puzzle | None:
        r = round(self.rating())
        w = window(self._progress["count"])
        done = set(self._progress["done"])
        theme = None
        weights = self.weak_themes()
        if weights and self._rng.random() < WEAK_SHARE:
            theme = self._rng.choices(list(weights), weights=list(weights.values()))[0]
        while True:
            for t in ([theme, None] if theme else [None]):
                p = puzzledb.pick(db, r - w, r + w, done, t, self._rng)
                if p:
                    return p
            theme = None  # the weak theme is only wanted near the rating; further out, anything goes
            if r - w <= FULL_RANGE[0] and r + w >= FULL_RANGE[1]:
                return puzzledb.pick(db, 0, 10_000, done, None, self._rng, exhaustive=True)
            w += 100

    @_locked
    def next(self) -> dict:
        if self._cur and not self._cur.get("finished"):
            self._finish(False)  # skipping a puzzle counts as a miss
        db = self.db()
        if puzzledb.count(db) == 0:
            return {"ok": False, "error": NO_DB}
        rating = round(self.rating())
        due = self._due_own()
        if due and self._rng.random() < self._own_share:
            own = due[0]
            board = chess.Board(own["fen"])
            self._cur = {"kind": "game", "own": own, "board": board}
            path = self._engine_path()
            if path is not None and Path(path).exists():
                self._kept.warm(path)  # ready by the time a move is played
        else:
            p = self._pick_lichess(db)
            if p is None:
                return {"ok": False, "error": ALL_DONE}
            self._cur = {"kind": "lichess", "play": Play(p)}
        return {"ok": True, "puzzle": self._describe(), "rating": rating, "session": dict(self.session)}

    @_locked
    def current(self) -> dict:
        """The puzzle still open (the page was left, e.g. to look at a game, and opened again), as it stands
        now. "puzzle" is None if there is none."""
        if not self._cur or self._cur.get("finished"):
            return {"ok": True, "puzzle": None}
        return {"ok": True, "puzzle": self._describe(), "rating": round(self.rating()), "session": dict(self.session)}

    def _describe(self) -> dict:
        """The open puzzle for the page. current: the position now, if moves were played already (last: the
        latest one), else None."""
        if self._cur["kind"] == "game":
            own, board = self._cur["own"], self._cur["board"]
            return {"id": own["id"], "source": "game", "fen": own["fen"], "start_fen": own["fen"], "first_move": None,
                    "color": "white" if board.turn == chess.WHITE else "black", "legal": legal_map(board),
                    "current": None, "last": None,
                    "prompt": f"In your game vs {own['opponent']} ({own['date']}) you played "
                              f"{own['played_san']} here. Find a better move.",
                    "game": {k: own[k] for k in ("opponent", "date", "url", "played_san")}}
        play = self._cur["play"]
        moved = play.idx > 1
        return {"id": play.puzzle.id, "source": "lichess", "fen": play.puzzle.fen, "start_fen": play.start_fen,
                "first_move": play.first_move, "color": play.color, "legal": play.legal(),
                "current": play.board.fen() if moved else None,
                "last": play.puzzle.moves[play.idx - 1] if moved else None,
                "prompt": f"{play.color.capitalize()} to move. Find the best move.", "game": None}

    # --- playing ---
    def _finish(self, solved: bool) -> dict:
        cur = self._cur
        cur["finished"] = True
        pr = self._progress
        pr["total"] += 1
        self.session["solved" if solved else "missed"] += 1
        change, themes = 0, []
        if cur["kind"] == "lichess":
            p = cur["play"].puzzle
            before = self.rating()
            pr["rating"] = update(before, p.rating, solved, pr["count"])
            change = round(pr["rating"]) - round(before)
            pr["count"] += 1
            pr["done"][p.id] = solved
            for t in p.themes:
                if t in TACTICAL_THEMES:
                    s, n = pr["themes"].get(t, [0, 0])
                    pr["themes"][t] = [s + (1 if solved else 0), n + 1]
            themes = [theme_name(t) for t in p.themes if t in TACTICAL_THEMES]
        else:
            pr["own"][cur["own"]["id"]] = {"solved": solved, "due_at": pr["total"] + (0 if solved else OWN_RETRY_AFTER)}
        self._save()
        return {"rating": round(self.rating()), "change": change, "themes": themes, "session": dict(self.session)}

    @_locked
    def move(self, uci: str) -> dict:
        cur = self._cur
        if not cur or cur.get("finished"):
            return {"ok": False, "error": "Press Next for a new puzzle."}
        if cur["kind"] == "lichess":
            play = cur["play"]
            before = play.board.copy()
            r = play.move(uci)
            if r.get("result") == "wrong":
                r["best_san"] = before.san(chess.Move.from_uci(r["best"]))
            if r.get("ok") and r["result"] != "continue":
                r.update(self._finish(r["result"] == "solved" and not play.failed))
            return r
        board, own = cur["board"], cur["own"]
        try:
            mv = chess.Move.from_uci(uci)
        except ValueError:
            mv = None
        if mv is None or mv not in board.legal_moves:
            return {"ok": False, "error": "That move isn't legal."}
        ok, note = self._check(own["fen"], uci, own["best_uci"])
        after = board.copy()
        after.push(mv)
        r = {"ok": True, "result": "solved" if ok else "wrong", "fens": [after.fen()], "reply": None, "legal": {},
             "note": note}
        if not ok:
            r["best"] = own["best_uci"]
            r["best_san"] = board.san(chess.Move.from_uci(own["best_uci"]))
        r.update(self._finish(ok and not cur.get("failed")))
        return r

    @_locked
    def hint(self) -> dict:
        cur = self._cur
        if not cur or cur.get("finished"):
            return {"ok": False, "error": "Press Next for a new puzzle."}
        if cur["kind"] == "lichess":
            return {"ok": True, "square": cur["play"].hint()}
        cur["failed"] = True
        return {"ok": True, "square": cur["own"]["best_uci"][:2]}

    @_locked
    def solution(self) -> dict:
        cur = self._cur
        if not cur:
            return {"ok": False, "error": "Press Next for a new puzzle."}
        if cur["kind"] == "lichess":
            r = {"ok": True, **cur["play"].solution()}
        else:
            b = cur["board"].copy()
            b.push_uci(cur["own"]["best_uci"])
            r = {"ok": True, "ucis": [cur["own"]["best_uci"]], "fens": [b.fen()]}
        if not cur.get("finished"):
            r.update(self._finish(False))
        return r
