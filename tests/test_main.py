from chessreview.fetch import GameRecord
from main import run


def test_second_run_skips_cached_analysis(tmp_path):
    recs = [GameRecord("g1", "", "white", "rapid", 1, "me", "opp", "win")]
    calls = []

    def fake_fetch(username, cache_dir):
        return recs

    def fake_analyse(rec, engine_path, nodes, progress=None):
        calls.append(rec.id)
        return {"id": rec.id, "white": "me", "black": "opp", "user_color": "white", "result": "win",
                "time_class": "rapid", "end_time": 1, "start_fen": "8/8/8/8/8/8/8/8 w - - 0 1",
                "final_fen": "8/8/8/8/8/8/8/8 w - - 0 1", "start_eval_white_cp": 0, "moves": []}

    run("me", tmp_path, 1000, fetch=fake_fetch, analyse=fake_analyse)
    index = tmp_path / "reports" / "index.html"
    index.unlink()
    run("me", tmp_path, 1000, fetch=fake_fetch, analyse=fake_analyse)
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


def test_analysis_at_lower_level_is_redone(tmp_path):
    seen = []
    recs = _recs(1)
    run("me", tmp_path, 10_000_000, fetch=lambda u, d: recs, analyse=_fake_analyse(seen))
    run("me", tmp_path, 10_000_000, fetch=lambda u, d: recs, analyse=_fake_analyse(seen))
    assert seen == ["g0"]                      # same level: kept
    run("me", tmp_path, 40_000_000, fetch=lambda u, d: recs, analyse=_fake_analyse(seen))
    assert seen == ["g0", "g0"]                # higher level chosen: analysed again
    run("me", tmp_path, 10_000_000, fetch=lambda u, d: recs, analyse=_fake_analyse(seen))
    assert seen == ["g0", "g0"]                # a deeper analysis is never thrown away


def _recs(n):
    return [GameRecord(f"g{i}", "", "white", "rapid", 100 + i, "me", "opp", "win") for i in range(n)]


def _fake_analyse(seen):
    def analyse(rec, engine_path, nodes, progress=None):
        seen.append(rec.id)
        return {"id": rec.id, "white": "me", "black": "opp", "user_color": "white", "result": "win",
                "time_class": "rapid", "end_time": rec.end_time, "start_fen": "8/8/8/8/8/8/8/8 w - - 0 1",
                "final_fen": "8/8/8/8/8/8/8/8 w - - 0 1", "start_eval_white_cp": 0, "moves": []}
    return analyse


def test_many_new_games_asks_and_takes_latest(tmp_path):
    seen, asked = [], []
    recs = _recs(25)
    run("me", tmp_path, 1000, fetch=lambda u, d: recs, analyse=_fake_analyse(seen),
        choose=lambda n, minutes: asked.append(n) or 3)
    assert asked == [25]
    assert seen == ["g22", "g23", "g24"]
    # Next run: the skipped older games are not offered again, so no question.
    run("me", tmp_path, 1000, fetch=lambda u, d: recs, analyse=_fake_analyse(seen), choose=lambda n, m: 1 / 0)
    assert seen == ["g22", "g23", "g24"]
    # A new game arrives: analysed without asking.
    recs2 = recs + [GameRecord("g99", "", "white", "rapid", 999, "me", "opp", "win")]
    run("me", tmp_path, 1000, fetch=lambda u, d: recs2, analyse=_fake_analyse(seen), choose=lambda n, m: 1 / 0)
    assert seen[-1] == "g99" and len(seen) == 4


def test_one_new_game_no_question(tmp_path):
    seen = []
    run("me", tmp_path, 1000, fetch=lambda u, d: _recs(1), analyse=_fake_analyse(seen), choose=lambda n, m: 1 / 0)
    assert len(seen) == 1


def test_two_new_games_asks(tmp_path):
    seen, asked = [], []
    run("me", tmp_path, 1000, fetch=lambda u, d: _recs(2), analyse=_fake_analyse(seen),
        choose=lambda n, m: asked.append(n) or n)
    assert asked == [2] and len(seen) == 2


def test_last_option_goes_further_back(tmp_path):
    seen = []
    recs = _recs(25)
    run("me", tmp_path, 1000, fetch=lambda u, d: recs, analyse=_fake_analyse(seen), choose=lambda n, m: 2)
    run("me", tmp_path, 1000, fetch=lambda u, d: recs, analyse=_fake_analyse(seen), last=5, choose=lambda n, m: 1 / 0)
    assert seen == ["g23", "g24", "g20", "g21", "g22"]


def test_ask_count_answers():
    from main import ask_count
    answers = iter(["abc", "0", "5"])
    assert ask_count(300, 600, ask=lambda q: next(answers)) == 5   # bad answers are asked again
    assert ask_count(300, 600, ask=lambda q: "") == 5              # Enter = 5
    assert ask_count(3, 10, ask=lambda q: "") == 3
    assert ask_count(300, 600, ask=lambda q: "ALL") == 300
    assert ask_count(300, 600, ask=lambda q: "999") == 300
    prompt = []
    ask_count(300, 600, ask=lambda q: prompt.append(q) or "")
    assert "300 games" in prompt[0] and "about 10 hours" in prompt[0]


def test_imported_games_are_analysed_too(tmp_path):
    from tests.test_imports import BOT_GAME
    (tmp_path / "data" / "imported").mkdir(parents=True)
    (tmp_path / "data" / "imported" / "bot.pgn").write_text(BOT_GAME, encoding="utf-8")
    (tmp_path / "config.json").write_text('{"since": 99999999999}')  # older online games were skipped before
    seen = []
    run("exampleuser", tmp_path, 1000, fetch=lambda u, d: _recs(3), analyse=_fake_analyse(seen), choose=lambda n, m: 1 / 0)
    assert seen == ["computer-1000000001"]


def test_old_import_folder_is_moved_and_its_games_analysed(tmp_path):
    from tests.test_imports import BOT_GAME
    (tmp_path / "import").mkdir()
    (tmp_path / "import" / "bot.pgn").write_text(BOT_GAME, encoding="utf-8")
    seen = []
    run("exampleuser", tmp_path, 1000, fetch=lambda u, d: [], analyse=_fake_analyse(seen))
    assert not (tmp_path / "import").exists()
    assert (tmp_path / "data" / "imported" / "bot.pgn").exists()
    assert seen == ["computer-1000000001"]


def test_tip_about_bot_games_when_none_added(tmp_path, capsys):
    run("me", tmp_path, 1000, fetch=lambda u, d: [], analyse=_fake_analyse([]))
    assert "add-game.bat" in capsys.readouterr().out


def test_no_one_to_answer_uses_defaults(monkeypatch):
    import builtins
    from main import answer, ask_count
    from chessreview.levels import ask_level

    def eof(prompt=""):
        raise EOFError
    monkeypatch.setattr(builtins, "input", eof)
    assert answer("q") == ""
    assert ask_level(12_000_000, "deep", 1500, ask=answer) == "deep"
    assert ask_count(30, 60, ask=answer) == 5


def test_no_username_and_no_one_to_ask_exits_cleanly(tmp_path, monkeypatch):
    import builtins
    import pytest
    from main import answer, get_username
    monkeypatch.setattr(builtins, "input", lambda p="": (_ for _ in ()).throw(EOFError))
    with pytest.raises(SystemExit):
        get_username(None, tmp_path, ask=answer)


def test_speed_test_warns_and_waits_first(capsys):
    from main import speed_test
    events = []
    nps = speed_test("engine", ask=lambda q: events.append(("ask", q)) or "",
                     bench=lambda path, progress=None: events.append(("bench", path)) or 12_345_678.9)
    assert nps == 12_345_679
    assert [e[0] for e in events] == ["ask", "bench"]          # waits for Enter before testing
    out = capsys.readouterr().out
    assert "speed test" in out.lower()
    assert "keep this window in front" in out.lower()
    assert "12.3 million positions per second" in out
    assert "--benchmark" in out                                 # how to redo it


def test_progress_bar_text():
    from main import progress_line
    assert progress_line(0, 70, 0) .startswith("  [------------------------]   0/70")
    line = progress_line(35, 70, 60)  # half done after 60 s
    assert "[############------------]" in line and "35/70 positions" in line and "about 1 min left" in line
    assert "done" in progress_line(70, 70, 120)


def test_add_games_by_paste_and_by_file(tmp_path, capsys):
    from main import add_games
    from tests.test_imports import BOT_GAME
    lines = iter(BOT_GAME.split("\n"))
    assert add_games([], tmp_path, "exampleuser", ask=lambda p="": next(lines)) == 1
    out = capsys.readouterr().out
    assert "Paste" in out and "Added 1 game" in out
    f = tmp_path / "x.pgn"
    f.write_text(BOT_GAME, encoding="utf-8")
    assert add_games([str(f)], tmp_path, "exampleuser") == 1
    assert len(list((tmp_path / "data" / "imported").glob("*.pgn"))) == 2


def test_add_games_nothing_valid_explains(tmp_path, capsys):
    from main import add_games
    lines = iter(["hello", "", ""])
    assert add_games([], tmp_path, "exampleuser", ask=lambda p="": next(lines)) == 0
    assert "Share" in capsys.readouterr().out


def test_added_games_are_analysed_even_with_last(tmp_path):
    from tests.test_imports import BOT_GAME
    (tmp_path / "data" / "imported").mkdir(parents=True)
    (tmp_path / "data" / "imported" / "bot.pgn").write_text(BOT_GAME, encoding="utf-8")
    seen = []
    recs = [GameRecord(f"n{i}", "", "white", "rapid", 2_000_000_000 + i, "me", "opp", "win") for i in range(3)]
    run("exampleuser", tmp_path, 1000, fetch=lambda u, d: recs, analyse=_fake_analyse(seen), last=1)
    assert sorted(seen) == ["computer-1000000001", "n2"]
