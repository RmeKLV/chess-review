from chessreview.imports import import_games

BOT_GAME = """[Event "Play vs Bot"]
[Site "Chess.com"]
[Date "2026.11.28"]
[White "ExampleUser"]
[Black "Maria-BOT"]
[Result "1-0"]
[WhiteElo "333"]
[BlackElo "1000"]
[Termination "ExampleUser won by checkmate"]
[EndDate "2026.11.28"]
[Link "https://www.chess.com/game/computer/1000000001?move=0"]

1. e4 e5 2. Nf3 Nc6 3. Nc3 Nf6 1-0
"""

OTHER_SITE = """[Event "Casual"]
[White "someone"]
[Black "exampleuser"]
[Result "1/2-1/2"]
[Date "2026.10.01"]

1. d4 d5 1/2-1/2

[Event "Casual"]
[White "exampleuser"]
[Black "someone"]
[Result "0-1"]
[Date "2026.10.02"]

1. f3 e5 2. g4 Qh4# 0-1
"""


def test_bot_game_from_chess_com(tmp_path):
    (tmp_path / "maria.pgn").write_text(BOT_GAME, encoding="utf-8")
    [r] = import_games(tmp_path, "exampleuser")
    assert r.id == "computer-1000000001"
    assert r.user_color == "white"
    assert r.result == "win"
    assert r.time_class == "vs bot"
    assert (r.white_rating, r.black_rating) == (333, 1000)
    assert r.end_time > 0


def test_several_games_in_one_file_and_results(tmp_path):
    (tmp_path / "games.txt").write_text(OTHER_SITE, encoding="utf-8")
    recs = import_games(tmp_path, "ExampleUser")
    assert [(r.user_color, r.result) for r in recs] == [("black", "agreed"), ("white", "lost")]
    assert recs[0].id != recs[1].id
    assert recs[0].end_time < recs[1].end_time
    assert recs[0].time_class == "imported"


def test_same_game_twice_gets_same_id(tmp_path):
    (tmp_path / "a.pgn").write_text(OTHER_SITE, encoding="utf-8")
    first = [r.id for r in import_games(tmp_path, "exampleuser")]
    assert first == [r.id for r in import_games(tmp_path, "exampleuser")]


def test_games_without_the_user_are_skipped(tmp_path):
    (tmp_path / "x.pgn").write_text(BOT_GAME, encoding="utf-8")
    assert import_games(tmp_path, "nobody") == []


def test_missing_folder_and_junk_file(tmp_path):
    assert import_games(tmp_path / "nope", "u") == []
    (tmp_path / "junk.pgn").write_text("hello, not chess", encoding="utf-8")
    assert import_games(tmp_path, "u") == []
