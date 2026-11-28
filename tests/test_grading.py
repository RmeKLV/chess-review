import chess
import chess.engine

from chessreview.grading import grade, score_to_cp, winning_chances


def test_winning_chances_zero():
    assert winning_chances(0) == 0


def test_blunder_and_none():
    assert grade(0, -1000) == "blunder"
    assert grade(0, -40) is None


def test_mistake_or_worse_from_300_to_0():
    drop = winning_chances(300) - winning_chances(0)
    expected = "blunder" if drop >= 0.3 else "mistake" if drop >= 0.2 else "inaccuracy"
    assert grade(300, 0) == expected
    assert expected in ("mistake", "blunder")


def test_score_to_cp_mate():
    s = chess.engine.PovScore(chess.engine.Mate(2), chess.WHITE)
    assert score_to_cp(s, chess.WHITE) == 10000 - 2
    assert score_to_cp(s, chess.BLACK) == -(10000 - 2)
