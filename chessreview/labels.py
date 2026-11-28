"""Plain-words labels for bad moves. A label is only given when the board proves it."""
from __future__ import annotations

import chess

PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def _hung(board_before: chess.Board, played: chess.Move, reply: chess.Move | None) -> str | None:
    if reply is None:
        return None
    me = board_before.turn
    taken_by_me = board_before.piece_at(played.to_square) if board_before.is_capture(played) else None
    after = board_before.copy()
    after.push(played)
    if reply not in after.legal_moves or not after.is_capture(reply) or after.is_en_passant(reply):
        return None
    victim = after.piece_at(reply.to_square)
    if victim is None or victim.color != me or victim.piece_type in (chess.PAWN, chess.KING):
        return None
    if after.attackers(me, reply.to_square):
        return None  # defended: it's a trade, not a hung piece
    if taken_by_me and reply.to_square == played.to_square and VALUES[taken_by_me.piece_type] >= VALUES[victim.piece_type]:
        return None  # an even (or better) trade
    sq = reply.to_square
    if (played.from_square != sq and board_before.piece_at(sq) == victim
            and board_before.attackers(not me, sq) and not board_before.attackers(me, sq)):
        return None  # it was already hanging before this move, so this move didn't cause it
    return f"Left your {PIECE_NAMES[victim.piece_type]} on {chess.square_name(reply.to_square)} undefended"


def _free_piece(board_before: chess.Board, played: chess.Move, best: chess.Move) -> str | None:
    if played == best or not board_before.is_capture(best) or board_before.is_en_passant(best):
        return None
    if board_before.is_capture(played) and played.to_square == best.to_square:
        return None  # the player did take it, just with another piece
    if board_before.move_stack:
        prev = board_before.copy()
        last = prev.pop()
        if last.to_square == best.to_square and prev.is_capture(last):
            return None  # taking back a piece that just captured: a recapture, not a free piece
    victim = board_before.piece_at(best.to_square)
    if victim is None or victim.piece_type in (chess.PAWN, chess.KING):
        return None
    if board_before.attackers(victim.color, best.to_square):
        return None  # defended, so not free
    return f"Missed a free {PIECE_NAMES[victim.piece_type]} on {chess.square_name(best.to_square)}"


def label_move(
    board_before: chess.Board,
    played: chess.Move,
    best: chess.Move,
    reply_best: chess.Move | None,
    mate_before: int | None,
    mate_after_for_opponent: int | None,
) -> str | None:
    """Label a bad move.

    mate_before: N if the mover had a forced mate in N before the move, else None.
    mate_after_for_opponent: N if after the move the opponent has a forced mate in N
        (and did not already have one before), else None.
    reply_best: the engine's best reply after the played move.
    """
    if mate_before and mate_before > 0 and played != best:
        return f"Missed checkmate in {mate_before} (best: {board_before.san(best)})"
    if mate_after_for_opponent and mate_after_for_opponent > 0 and not mate_before:
        return f"Walked into checkmate in {mate_after_for_opponent}"
    return _hung(board_before, played, reply_best) or _free_piece(board_before, played, best)
