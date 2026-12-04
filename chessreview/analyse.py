"""Analyse one game with Stockfish: evaluation, grade and label for every move."""
from __future__ import annotations

import io
import os
from pathlib import Path

import chess
import chess.engine
import chess.pgn

from .engines import open_engine
from .fetch import GameRecord
from .grading import MATE_SCORE, grade, score_to_cp, winning_chances
from .labels import label_move

GRAPH_CLAMP = 1000


class Stopped(Exception):
    """The user stopped the analysis; the current game is not finished."""
PV_LEN = 20  # stored engine line; the review shows a shorter part of it (lines.SHOW_LEN)

# Two passes: a quick look at every position (1/8 of the work), then a full search of the positions
# around every move that may have lost something. On 12 test games this matched full searches of every
# position equally well (grades the same as a 4x deeper analysis: 95.4% vs 95.1%, same misses) in
# about 70% of the time.
FIRST_PASS = 8          # pass 1 uses nodes // FIRST_PASS
RECHECK_DROP = 0.05     # winning-chance change that sends a move to pass 2 (an inaccuracy is 0.1)
EXPECTED_RECHECK = 0.5  # share of positions pass 2 usually redoes, for the first progress guess
WORK_PER_POSITION = 0.7   # measured time of both passes, per position, vs one full search each


def recheck(boards: list[chess.Board], scores: list) -> set[int]:
    """Positions to search again at full strength: both sides of every move whose quick evaluation
    moved by RECHECK_DROP or more (a possible mistake, or a quick search that misjudged one side)."""
    redo = set()
    for i in range(len(boards) - 1):
        me = boards[i].turn
        change = winning_chances(score_to_cp(scores[i], me)) - winning_chances(score_to_cp(scores[i + 1], me))
        if abs(change) >= RECHECK_DROP:
            redo.update((i, i + 1))
    return {i for i in redo if _terminal_score(boards[i]) is None}


def _terminal_score(board: chess.Board) -> chess.engine.PovScore | None:
    if board.is_checkmate():
        return chess.engine.PovScore(chess.engine.Cp(-MATE_SCORE), board.turn)
    if board.is_game_over(claim_draw=False):
        return chess.engine.PovScore(chess.engine.Cp(0), board.turn)
    return None


def _mate_for(score: chess.engine.PovScore, color: chess.Color) -> int | None:
    m = score.pov(color).mate()
    return m if m is not None and m > 0 else None


def _pv_san(board: chess.Board, pv: list[chess.Move]) -> list[str]:
    b = board.copy()
    out = []
    for mv in pv[:PV_LEN]:
        if mv not in b.legal_moves:
            break
        out.append(b.san(mv))
        b.push(mv)
    return out


def analyse_game(rec: GameRecord, engine_path: Path, nodes: int = 40_000_000, progress=None,
                 stop=None) -> dict:
    """Analyse every position with a fixed amount of work (`nodes` positions searched per move)."""
    game = chess.pgn.read_game(io.StringIO(rec.pgn))
    board = game.board() if game else chess.Board()
    start_fen = board.fen()
    played = list(game.mainline_moves()) if game else []

    # Evaluate every position once: position i is before move i; the last is after the final move.
    boards = [board.copy()]
    for mv in played:
        board.push(mv)
        boards.append(board.copy())

    n = len(boards)
    scores: list = [None] * n
    pvs: list = [[] for _ in range(n)]
    if played:
        first = max(1, nodes // FIRST_PASS)
        # Progress in eighths of a full search, so the time left stays honest; pass 2's size is a guess
        # until pass 1 is done.
        work = {"done": 0, "total": n + FIRST_PASS * round(n * EXPECTED_RECHECK)}

        def search(engine, idxs, limit, cost):
            for i in idxs:
                if stop and stop():
                    raise Stopped()
                term = _terminal_score(boards[i])
                if term is not None:
                    scores[i], pvs[i] = term, []
                else:
                    try:
                        info = engine.analyse(boards[i], chess.engine.Limit(nodes=limit))
                    except Exception:  # EngineTerminatedError, or CancelledError if killed mid-reply
                        if stop and stop():  # Stop pressed: the engine was shut down mid-search
                            raise Stopped() from None
                        raise
                    scores[i], pvs[i] = info["score"], info.get("pv", [])
                work["done"] += cost
                if progress:
                    progress(min(99, 100 * work["done"] // work["total"]), 100)

        with open_engine(engine_path, os.cpu_count() or 1) as engine:
            # Pass 1: every position, quickly. Backwards, so each search finds the next one's results
            # in the engine's memory.
            search(engine, range(n - 1, -1, -1), first, 1)
            # Pass 2: full strength wherever a move might have lost something.
            redo = recheck(boards, scores)
            work["total"] = work["done"] + FIRST_PASS * len(redo)
            search(engine, sorted(redo, reverse=True), nodes, FIRST_PASS)
        if progress:
            progress(100, 100)

    user = chess.WHITE if rec.user_color == "white" else chess.BLACK
    moves = []
    for i, mv in enumerate(played):
        b = boards[i]
        me = b.turn
        best = pvs[i][0] if pvs[i] else mv
        g = None
        if mv != best:
            g = grade(score_to_cp(scores[i], me), score_to_cp(scores[i + 1], me))
        label = None
        if g:
            opp_mate_after = _mate_for(scores[i + 1], not me)
            if _mate_for(scores[i], not me):
                opp_mate_after = None  # was already being mated: not "walked into" it
            reply = pvs[i + 1][0] if pvs[i + 1] else None
            label = label_move(b, mv, best, reply, _mate_for(scores[i], me), opp_mate_after)
        after_white = max(-GRAPH_CLAMP, min(GRAPH_CLAMP, score_to_cp(scores[i + 1], chess.WHITE)))
        moves.append({
            "ply": i + 1,
            "san": b.san(mv),
            "uci": mv.uci(),
            "color": "white" if me == chess.WHITE else "black",
            "fen_before": b.fen(),
            "eval_after_white_cp": after_white,
            "best_san": b.san(best),
            "best_uci": best.uci(),
            "pv_san": _pv_san(b, pvs[i]),
            "grade": g,
            "label": label,
            "is_user": me == user,
            "missed_chance": False,
        })
    for i in range(1, len(moves)):
        prev, cur = moves[i - 1], moves[i]
        if cur["is_user"] and prev["grade"] == "blunder" and cur["grade"] in ("mistake", "blunder"):
            cur["missed_chance"] = True

    start_eval = score_to_cp(scores[0], chess.WHITE) if played else 0
    return {
        "id": rec.id,
        "white": rec.white,
        "black": rec.black,
        "user_color": rec.user_color,
        "result": rec.result,
        "time_class": rec.time_class,
        "end_time": rec.end_time,
        "start_fen": start_fen,
        "final_fen": boards[-1].fen(),
        "start_eval_white_cp": max(-GRAPH_CLAMP, min(GRAPH_CLAMP, start_eval)),
        "nodes": nodes,
        "moves": moves,
    }
