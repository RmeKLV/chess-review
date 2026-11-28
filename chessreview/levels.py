"""Precision levels: a fixed amount of engine work per move.

Fixed work (positions searched) gives the same precision on every computer;
a slower computer just takes longer. A short speed test tells each user how long.
"""
from __future__ import annotations

import os
from pathlib import Path

import chess
import chess.engine

LEVELS = {"standard": 10_000_000, "deep": 40_000_000, "maximum": 150_000_000}  # positions per move
DEPTH = {"standard": "~23", "deep": "~27", "maximum": "~33"}  # typical depth reached (measured)
ORDER = ["standard", "deep", "maximum"]
POSITIONS_PER_GAME = 70  # a typical game, both sides

BENCH_FENS = [
    "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
    "r2q1rk1/pp2bppp/2n1pn2/3p4/3P4/2NBPN2/PP3PPP/R2Q1RK1 w - - 0 10",
    "r1b2rk1/2q1bppp/p2p1n2/np2p3/3PP3/5N1P/PPB2PP1/RNBQR1K1 w - - 0 12",
]


def suggest_level(rating: int | None) -> str:
    if rating is None:
        return "deep"
    return "standard" if rating < 1200 else "deep" if rating <= 2000 else "maximum"


def estimate_minutes(level: str, nps: float, positions: int = POSITIONS_PER_GAME) -> float:
    return LEVELS[level] * positions / nps / 60


def benchmark(engine_path: Path, seconds_per_position: float = 4.0, progress=None) -> float:
    """Positions per second this computer searches, using all CPU cores (about 12 seconds)."""
    engine = chess.engine.SimpleEngine.popen_uci(str(engine_path))
    try:
        engine.configure({"Threads": os.cpu_count() or 1, "Hash": 1024})
        nodes = secs = 0.0
        for i, fen in enumerate(BENCH_FENS, 1):
            info = engine.analyse(chess.Board(fen), chess.engine.Limit(time=seconds_per_position))
            nodes += info.get("nodes", 0)
            secs += info.get("time", seconds_per_position)
            if progress:
                progress(i, len(BENCH_FENS))
        return nodes / secs if secs else 0.0
    finally:
        engine.quit()


def _minutes(m: float) -> str:
    return f"about {max(1, round(m))} minute{'s' if round(m) != 1 else ''}" if m < 90 else f"about {m / 60:.1f} hours"


def ask_level(nps: float, suggested: str, rating: int | None, ask=input) -> str:
    lines = [f"Your computer searches about {nps / 1e6:.1f} million positions per second.",
             "How precise should the analysis be? Every computer gets the same precision; slower ones take longer.",
             ""]
    for i, name in enumerate(ORDER, 1):
        note = ""
        if name == suggested:
            note = f"   <- suggested for your rating ({rating})" if rating else "   <- suggested"
        lines.append(f"  {i}. {name.capitalize():<9} depth {DEPTH[name]}, {_minutes(estimate_minutes(name, nps))} per game{note}")
    default = ORDER.index(suggested) + 1
    prompt = "\n".join(lines) + f"\n\nChoose 1, 2 or 3 [Enter = {default}]: "
    while True:
        a = ask(prompt).strip().lower()
        if not a:
            return suggested
        if a in ("1", "2", "3"):
            return ORDER[int(a) - 1]
        if a in LEVELS:
            return a
