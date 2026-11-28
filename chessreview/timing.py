"""Stockfish thinking time per move, scaled to how strong the players are.

Stronger players make subtler mistakes, which need a deeper search to find.
"""
from __future__ import annotations

from .fetch import GameRecord

FAST, NORMAL, STRONG = 1.0, 2.0, 4.0  # seconds per move


def time_for(rec: GameRecord) -> float:
    """1s below 1200, 2s up to 1800, 4s above. The stronger player decides; unknown ratings get 2s."""
    ratings = [r for r in (rec.white_rating, rec.black_rating) if r]
    if not ratings:
        return NORMAL
    top = max(ratings)
    return FAST if top < 1200 else NORMAL if top <= 1800 else STRONG
