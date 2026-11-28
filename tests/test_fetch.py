import json
from urllib.error import URLError

from chessreview.fetch import fetch_games

ARCH = "https://api.chess.com/pub/player/exampleuser/games/archives"
M1 = "https://api.chess.com/pub/player/exampleuser/games/2026/11"


def _game(gid, white, black, rules="chess"):
    return {
        "url": f"https://www.chess.com/game/live/{gid}",
        "pgn": '[Event "x"]\n\n1. e4 e5 *',
        "rules": rules,
        "time_class": "rapid",
        "end_time": 1700000000 + gid,
        "white": {"username": white, "result": "win"},
        "black": {"username": black, "result": "checkmated"},
    }


def fake_http(games):
    def get(url):
        if url == ARCH:
            return {"archives": [M1]}
        if url == M1:
            return {"games": games}
        raise AssertionError(url)
    return get


def test_fetch_saves_standard_games_only(tmp_path):
    games = [_game(1, "exampleuser", "opp"), _game(2, "opp", "exampleuser", rules="chess960")]
    recs = fetch_games("exampleuser", tmp_path, http_get=fake_http(games))
    assert len(recs) == 1
    assert recs[0].id == "1"
    assert len(list(tmp_path.glob("[!_]*.json"))) == 1


def test_user_color_case_insensitive(tmp_path):
    recs = fetch_games("EXAMPLEUSER", tmp_path, http_get=fake_http([_game(5, "Opp", "exampleuser")]))
    assert recs[0].user_color == "black"


def test_network_error_returns_cached(tmp_path):
    fetch_games("exampleuser", tmp_path, http_get=fake_http([_game(7, "exampleuser", "opp")]))

    def broken(url):
        raise URLError("down")

    recs = fetch_games("exampleuser", tmp_path, http_get=broken)
    assert [r.id for r in recs] == ["7"]


def test_ratings_saved(tmp_path):
    g = _game(9, "exampleuser", "opp")
    g["white"]["rating"], g["black"]["rating"] = 1500, 1650
    r = fetch_games("exampleuser", tmp_path, http_get=fake_http([g]))[0]
    assert (r.white_rating, r.black_rating) == (1500, 1650)


def test_old_cache_without_ratings_loads(tmp_path):
    import json as _j
    (tmp_path / "3.json").write_text(_j.dumps({"id": "3", "pgn": "", "user_color": "white", "time_class": "rapid",
                                               "end_time": 1, "white": "a", "black": "b", "result": "win"}))
    def broken(url):
        raise URLError("down")
    r = fetch_games("a", tmp_path, http_get=broken)[0]
    assert r.white_rating is None


def test_user_rating_is_best_current_rating():
    from chessreview.fetch import user_rating
    stats = {"chess_rapid": {"last": {"rating": 333}}, "chess_blitz": {"last": {"rating": 410}}, "fide": 0}
    assert user_rating("x", http_get=lambda url: stats) == 410
    assert user_rating("x", http_get=lambda url: {}) is None

    def broken(url):
        raise URLError("down")
    assert user_rating("x", http_get=broken) is None
