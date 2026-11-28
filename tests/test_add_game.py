from chessreview.imports import add_files, add_pasted, migrate_import_folder, read_pasted_pgn

from tests.test_imports import BOT_GAME


def lines_of(text):
    it = iter(text.split("\n"))
    return lambda prompt="": next(it)


def test_paste_stops_after_the_result():
    pasted = BOT_GAME + "\nthis line must not be read\n"
    text = read_pasted_pgn(ask=lines_of(pasted))
    assert text.strip().endswith("1-0")
    assert "must not be read" not in text


def test_paste_ends_on_two_empty_lines_or_eof():
    assert read_pasted_pgn(ask=lines_of('[Event "x"]\n\n1. e4 e5\n\n\nignored')).strip().endswith("1. e4 e5")

    def eof_after_one(prompt="", _n=[0]):
        _n[0] += 1
        if _n[0] > 1:
            raise EOFError
        return "1. e4 e5 *"
    assert read_pasted_pgn(ask=eof_after_one).strip() == "1. e4 e5 *"


def test_add_pasted_saves_only_games_with_the_user(tmp_path):
    assert add_pasted(BOT_GAME, tmp_path, "exampleuser") == 1
    assert len(list(tmp_path.glob("*.pgn"))) == 1
    assert add_pasted(BOT_GAME, tmp_path, "someoneelse") == 0     # not your game: nothing saved
    assert add_pasted("not chess at all", tmp_path, "exampleuser") == 0
    assert len(list(tmp_path.glob("*.pgn"))) == 1


def test_add_files_copies_valid_files(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "maria.pgn").write_text(BOT_GAME, encoding="utf-8")
    (src / "junk.pgn").write_text("nope", encoding="utf-8")
    dest = tmp_path / "dest"
    assert add_files([src / "maria.pgn", src / "junk.pgn", src / "missing.pgn"], dest, "exampleuser") == 1
    assert [p.name for p in dest.glob("*.pgn")] == ["maria.pgn"]


def test_old_import_folder_is_moved(tmp_path):
    old = tmp_path / "import"
    old.mkdir()
    (old / "maria.pgn").write_text(BOT_GAME, encoding="utf-8")
    (old / "README.txt").write_text("instructions", encoding="utf-8")
    dest = tmp_path / "data" / "imported"
    migrate_import_folder(old, dest)
    assert (dest / "maria.pgn").exists()
    assert not old.exists()
