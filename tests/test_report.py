from chessreview.report import write_game_page, write_index


def analysis(gid="42", color="black", moves=None):
    return {
        "id": gid, "white": "opp", "black": "exampleuser", "user_color": color,
        "result": "checkmated", "time_class": "rapid", "end_time": 1764300000,
        "start_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "final_fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
        "start_eval_white_cp": 20,
        "moves": moves if moves is not None else [{
            "ply": 1, "san": "e4", "uci": "e2e4", "color": "white",
            "fen_before": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "eval_after_white_cp": 30, "best_san": "e4", "best_uci": "e2e4", "pv_san": [],
            "grade": "blunder", "label": "x </script> y", "is_user": False, "missed_chance": False,
        }],
    }


def test_game_page_embeds_json_and_orientation(tmp_path):
    p = write_game_page(analysis(), tmp_path)
    html = p.read_text(encoding="utf-8")
    assert p.name == "game_42.html"
    assert "const GAME =" in html
    assert 'orientation: "black"' in html
    assert "x </script> y" not in html  # escaped so the page doesn't break


def test_empty_game_page(tmp_path):
    p = write_game_page(analysis(moves=[]), tmp_path)
    assert p.exists()


def test_index_rows(tmp_path):
    a1 = analysis("1", "white")
    a1["end_time"] = 1764000000
    a2 = analysis("2")
    p = write_index([a1, a2], tmp_path)
    html = p.read_text(encoding="utf-8")
    assert html.index("game_2.html") < html.index("game_1.html")  # newest first
    assert "opp" in html and "rapid" in html and "checkmated" in html
    assert 'data-blunders="0"' in html  # opponent's blunder isn't counted as the user's


def test_game_page_embeds_all_12_pieces(tmp_path):
    html = write_game_page(analysis(), tmp_path).read_text(encoding="utf-8")
    assert "__PIECES_JSON__" not in html
    for code in ["wK", "wQ", "wR", "wB", "wN", "wP", "bK", "bQ", "bR", "bB", "bN", "bP"]:
        assert f'"{code}": "data:image/svg+xml;base64,' in html


def test_game_page_includes_lines_for_user_mistakes(tmp_path):
    a = analysis(color="white")
    a["moves"][0]["is_user"] = True
    a["moves"][0]["pv_san"] = ["e4", "e5"]
    html = write_game_page(a, tmp_path).read_text(encoding="utf-8")
    assert '"best_line"' in html and "No material changes hands" in html
    assert "best_line" not in a["moves"][0]  # the caller's data is not changed
