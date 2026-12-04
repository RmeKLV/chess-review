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
from .grading import MATE_SCORE, grade, score_to_cp
from .labels import label_move

GRAPH_CLAMP = 1000


class Stopped(Exception):
    """The user stopped the analysis; the current game is not finished."""
PV_LEN = 20  # stored engine line; the review shows a shorter part of it (lines.SHOW_LEN)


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

    scores: list[chess.engine.PovScore] = []
    pvs: list[list[chess.Move]] = []
    if played:
        with open_engine(engine_path, os.cpu_count() or 1) as engine:
            for b in boards:
                if stop and stop():
                    raise Stopped()
                term = _terminal_score(b)
                if term is not None:
                    scores.append(term)
                    pvs.append([])
                else:
                    try:
                        info = engine.analyse(b, chess.engine.Limit(nodes=nodes))
                    except chess.engine.EngineTerminatedError:
                        if stop and stop():  # Stop pressed: the engine was shut down mid-search
                            raise Stopped() from None
                        raise
                    scores.append(info["score"])
                    pvs.append(info.get("pv", []))
                if progress:
                    progress(len(scores), len(boards))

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

    start_eval = score_to_cp(scores[0], chess.WHITE) if scores else 0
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
