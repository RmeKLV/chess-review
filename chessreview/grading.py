"""Move grading by drop in winning chances (the Lichess method)."""
from __future__ import annotations

import math

import chess
import chess.engine

MATE_SCORE = 10000
THRESHOLDS = (("blunder", 0.3), ("mistake", 0.2), ("inaccuracy", 0.1))


def winning_chances(cp: int) -> float:
    """Winning chances in -1..1 for the side whose centipawn score this is."""
    return 2 / (1 + math.exp(-0.00368208 * cp)) - 1


def grade(cp_before: int, cp_after: int) -> str | None:
    """Grade a move from the mover's point of view: eval before it vs eval after it."""
    drop = winning_chances(cp_before) - winning_chances(cp_after)
    for name, limit in THRESHOLDS:
        if drop >= limit:
            return name
    return None


def score_to_cp(score: chess.engine.PovScore, color: chess.Color) -> int:
    return score.pov(color).score(mate_score=MATE_SCORE)
