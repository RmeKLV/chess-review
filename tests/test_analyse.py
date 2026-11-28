from pathlib import Path

import pytest

from chessreview.analyse import analyse_game
from chessreview.fetch import GameRecord

ENGINE = Path(__file__).resolve().parent.parent / "engine" / "stockfish.exe"
pytestmark = pytest.mark.skipif(not ENGINE.exists(), reason="engine/stockfish.exe missing")


def rec(pgn, color="white"):
    return GameRecord(id="t1", pgn=pgn, user_color=color, time_class="rapid",
                      end_time=0, white="a", black="b", result="")


FOOLS = '[Event "t"]\n\n1. f3 e5 2. g4 Qh4# 0-1'


def test_fools_mate_user_white():
    a = analyse_game(rec(FOOLS), ENGINE, time_per_move=0.05)
    g4 = a["moves"][2]
    assert g4["san"] == "g4"
    assert g4["grade"] == "blunder"
    assert g4["label"].startswith("Walked into checkmate")


def test_user_black_flags_black_moves():
    a = analyse_game(rec(FOOLS, "black"), ENGINE, time_per_move=0.05)
    assert [m["is_user"] for m in a["moves"]] == [False, True, False, True]
    assert a["user_color"] == "black"


def test_empty_game():
    a = analyse_game(rec('[Event "t"]\n\n*'), ENGINE, time_per_move=0.05)
    assert a["moves"] == []


def test_missed_chance():
    pgn = '[Event "t"]\n\n1. e4 e5 2. Nf3 Qg5 3. Nc3 *'
    a = analyse_game(rec(pgn), ENGINE, time_per_move=0.05)
    nc3 = a["moves"][4]
    assert a["moves"][3]["grade"] == "blunder"
    assert nc3["missed_chance"] is True
    assert nc3["label"] == "Missed a free queen on g5"
