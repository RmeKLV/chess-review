from chessreview.fetch import GameRecord
from main import run


def test_second_run_skips_cached_analysis(tmp_path):
    recs = [GameRecord("g1", "", "white", "rapid", 1, "me", "opp", "win")]
    calls = []

    def fake_fetch(username, cache_dir):
        return recs

    def fake_analyse(rec, engine_path, time_per_move):
        calls.append(rec.id)
        return {"id": rec.id, "white": "me", "black": "opp", "user_color": "white", "result": "win",
                "time_class": "rapid", "end_time": 1, "start_fen": "8/8/8/8/8/8/8/8 w - - 0 1",
                "final_fen": "8/8/8/8/8/8/8/8 w - - 0 1", "start_eval_white_cp": 0, "moves": []}

    run("me", tmp_path, 0.1, fetch=fake_fetch, analyse=fake_analyse)
    index = tmp_path / "reports" / "index.html"
    index.unlink()
    run("me", tmp_path, 0.1, fetch=fake_fetch, analyse=fake_analyse)
    assert calls == ["g1"]
    assert index.exists()
    assert (tmp_path / "reports" / "game_g1.html").exists()


def test_username_asked_once_then_remembered(tmp_path):
    from main import get_username
    asked = []
    assert get_username(None, tmp_path, ask=lambda q: asked.append(q) or "  SomePlayer ") == "SomePlayer"
    assert get_username(None, tmp_path, ask=lambda q: 1 / 0) == "SomePlayer"
    assert len(asked) == 1
    assert get_username("other", tmp_path, ask=lambda q: 1 / 0) == "other"  # a name given on the command line wins and is saved
    assert get_username(None, tmp_path, ask=lambda q: 1 / 0) == "other"


def test_auto_time_uses_ratings(tmp_path):
    recs = [GameRecord("g2", "", "white", "rapid", 1, "me", "opp", "win", 2100, 1500)]
    seen = []

    def fake_analyse(rec, engine_path, time_per_move):
        seen.append(time_per_move)
        return {"id": rec.id, "white": "me", "black": "opp", "user_color": "white", "result": "win",
                "time_class": "rapid", "end_time": 1, "start_fen": "8/8/8/8/8/8/8/8 w - - 0 1",
                "final_fen": "8/8/8/8/8/8/8/8 w - - 0 1", "start_eval_white_cp": 0, "moves": []}

    run("me", tmp_path, None, fetch=lambda u, d: recs, analyse=fake_analyse)
    assert seen == [4.0]
