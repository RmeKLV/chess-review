from chessreview.fetch import GameRecord
from chessreview.timing import time_for


def rec(w, b):
    return GameRecord("1", "", "white", "rapid", 0, "a", "b", "win", w, b)


def test_time_by_rating():
    assert time_for(rec(200, 350)) == 1.0
    assert time_for(rec(1100, 1250)) == 2.0   # the stronger player decides
    assert time_for(rec(1800, 1700)) == 2.0
    assert time_for(rec(1801, 1500)) == 4.0
    assert time_for(rec(None, None)) == 2.0   # unknown ratings: the middle setting
