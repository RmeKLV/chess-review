from pathlib import Path

import pytest

from chessreview.levels import LEVELS, ask_level, benchmark, estimate_minutes, suggest_level

ENGINE = Path(__file__).resolve().parent.parent / "engine" / "stockfish.exe"


def test_levels_are_fixed_work():
    assert [LEVELS[k] for k in ("standard", "deep", "maximum")] == [10_000_000, 40_000_000, 150_000_000]


def test_suggest_by_rating():
    assert suggest_level(333) == "standard"
    assert suggest_level(1199) == "standard"
    assert suggest_level(1200) == "deep"
    assert suggest_level(2000) == "deep"
    assert suggest_level(2001) == "maximum"
    assert suggest_level(None) == "deep"


def test_estimate_minutes():
    # 40M nodes per move, 70 positions, 12.6M nodes/s -> about 3.7 minutes
    assert round(estimate_minutes("deep", 12_600_000), 1) == 3.7


def test_ask_level():
    answers = iter(["7", "x", "3"])
    assert ask_level(12_600_000, "deep", 333, ask=lambda q: next(answers)) == "maximum"  # bad answers asked again
    assert ask_level(12_600_000, "deep", 333, ask=lambda q: "") == "deep"               # Enter = suggestion
    assert ask_level(12_600_000, "deep", 333, ask=lambda q: "Standard") == "standard"
    shown = []
    ask_level(2_000_000, "standard", 333, ask=lambda q: shown.append(q) or "")
    assert "2.0 million positions per second" in shown[0]
    assert "suggested for your rating (333)" in shown[0]
    assert "about 23 minutes per game" in shown[0]   # deep on a slow PC: 40M*70/2M/60


@pytest.mark.skipif(not ENGINE.exists(), reason="engine missing")
def test_benchmark_measures_speed():
    nps = benchmark(ENGINE, seconds_per_position=0.3)
    assert nps > 100_000


@pytest.mark.skipif(not ENGINE.exists(), reason="engine missing")
def test_benchmark_reports_progress():
    calls = []
    benchmark(ENGINE, seconds_per_position=0.1, progress=lambda d, t: calls.append((d, t)))
    assert calls == [(1, 3), (2, 3), (3, 3)]
