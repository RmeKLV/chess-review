"""Turn engine lines into something a person can follow: board positions plus a factual summary.

Every sentence here is counted from the moves themselves (captures, checkmate, material),
never guessed, so it can't teach something false.
"""
from __future__ import annotations

from collections import Counter

import chess

from .labels import PIECE_NAMES, VALUES

SHOW_LEN = 10  # half-moves shown; a line goes on past this while captures or checks continue
MANY_TRADES = 4  # with this many captures in a line, only the net material is given
NUMBERS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}


def _material(board: chess.Board, color: chess.Color) -> int:
    return sum(VALUES[p.piece_type] for p in board.piece_map().values() if p.color == color)


def _join(types: list[chess.PieceType]) -> str:
    """[PAWN, BISHOP, PAWN] -> "a bishop and two pawns" (most valuable first)."""
    counts = Counter(types)
    items = []
    for pt in sorted(counts, key=lambda pt: (-VALUES[pt], -pt)):
        n, name = counts[pt], PIECE_NAMES[pt]
        items.append(f"a {name}" if n == 1 else f"{NUMBERS.get(n, n)} {name}s")
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def describe_line(fen: str, sans: list[str], user_color: str, show: int = SHOW_LEN) -> dict:
    """Play `sans` from `fen`. Returns the moves (san/uci), the position after each, and a summary.

    Stops after `show` half-moves, unless the last one was a capture or a check: then it goes on
    (as far as `sans` reaches) so an exchange or attack is seen through to the end.
    """
    board = chess.Board(fen)
    user = chess.WHITE if user_color == "white" else chess.BLACK
    start_balance = _material(board, user) - _material(board, not user)
    out_sans, ucis, fens = [], [], []
    taken = {chess.WHITE: [], chess.BLACK: []}  # pieces captured BY each side
    last_was_capture = False
    for san in sans:
        if len(out_sans) >= show and not (last_was_capture or board.is_check()):
            break
        try:
            mv = board.parse_san(san)
        except ValueError:
            break
        last_was_capture = board.is_capture(mv)
        if last_was_capture:
            sq = mv.to_square
            if board.is_en_passant(mv):
                sq = chess.square(chess.square_file(mv.to_square), chess.square_rank(mv.from_square))
            taken[board.turn].append(board.piece_at(sq).piece_type)
        out_sans.append(board.san(mv))
        ucis.append(mv.uci())
        board.push(mv)
        fens.append(board.fen())

    if board.is_checkmate():
        summary = "This line ends in checkmate for you." if board.turn != user else "Your opponent checkmates you."
    elif not taken[user] and not taken[not user]:
        summary = "No material changes hands in these moves."
    else:
        parts = []
        if len(taken[user]) + len(taken[not user]) >= MANY_TRADES:
            parts.append("Several pieces are traded." if not last_was_capture else
                         "Several pieces are traded, and the trading is still going on at the end of this line.")
        else:
            if taken[user]:
                parts.append(f"You win {_join(taken[user])}.")
            if taken[not user]:
                parts.append(f"Your opponent wins {_join(taken[not user])}.")
        if not last_was_capture:  # a line that stops mid-exchange would give a wrong total
            net = (_material(board, user) - _material(board, not user)) - start_balance
            parts.append("Material after these moves: " + (f"+{net} for you." if net > 0 else
                         f"{net} for you." if net < 0 else "even."))
        summary = " ".join(parts)
    return {"sans": out_sans, "ucis": ucis, "fens": fens, "summary": summary}


def forced_mates(analysis: dict) -> list[bool]:
    """For the position before each move, and the final one: does the engine's line end in checkmate
    (or is it checkmate already)? Saved evaluations stop at 10 pawns, so they alone can't tell."""
    moves = analysis["moves"]
    out = [any(san.endswith("#") for san in m["pv_san"]) for m in moves]
    return out + [bool(moves) and moves[-1]["san"].endswith("#")]


def enrich(analysis: dict) -> dict:
    """Add `best_line` and `reply_line` to each of the user's graded moves (in place)."""
    moves = analysis["moves"]
    for i, m in enumerate(moves):
        if not (m["is_user"] and m["grade"]):
            continue
        m["best_line"] = describe_line(m["fen_before"], m["pv_san"], analysis["user_color"])
        if i + 1 < len(moves):
            # The engine's best line from the position after the user's move: how it gets punished.
            nxt = moves[i + 1]
            m["reply_line"] = describe_line(nxt["fen_before"], nxt["pv_san"], analysis["user_color"])
    return analysis
