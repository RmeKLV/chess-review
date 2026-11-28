import chess

from chessreview.lines import describe_line, enrich

START = chess.STARTING_FEN


def test_line_ending_in_mate_against_user():
    fen = "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2"
    d = describe_line(fen, ["Qh4#"], "white")
    assert d["ucis"] == ["d8h4"]
    assert len(d["fens"]) == 1
    assert d["summary"] == "Your opponent checkmates you."


def test_line_with_captures_and_quiet_end():
    # White to move; Rxe5 wins an undefended bishop, then quiet king moves.
    fen = "4k3/8/8/4b3/8/8/8/K3R3 w - - 0 1"
    d = describe_line(fen, ["Rxe5+", "Kd7", "Kb2"], "white")
    assert d["summary"] == "You win a bishop. Material after these moves: +3 for you."


def test_net_material_not_claimed_mid_exchange():
    # Line ends on a capture: the recapture might come next, so no net claim.
    fen = "4k3/8/3p4/4b3/8/8/8/K3R3 w - - 0 1"
    d = describe_line(fen, ["Rxe5+", "dxe5"], "white")
    assert d["summary"] == "You win a bishop. Your opponent wins a rook."


def test_quiet_line():
    d = describe_line(START, ["e4", "e5"], "white")
    assert d["summary"] == "No material changes hands in these moves."


def test_bad_san_stops_line_safely():
    d = describe_line(START, ["e4", "Qxh7"], "white")
    assert d["sans"] == ["e4"]


def test_enrich_adds_lines_to_user_mistakes_only():
    moves = [
        {"ply": 1, "san": "f3", "fen_before": START, "is_user": True, "grade": None, "pv_san": ["e4"]},
        {"ply": 2, "san": "e5", "fen_before": "rnbqkbnr/pppppppp/8/8/8/5P2/PPPPP1PP/RNBQKBNR b KQkq - 0 1",
         "is_user": False, "grade": None, "pv_san": ["e5"]},
        {"ply": 3, "san": "g4", "fen_before": "rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2",
         "is_user": True, "grade": "blunder", "pv_san": ["e4", "Qh4+"]},
        {"ply": 4, "san": "Qh4#", "fen_before": "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2",
         "is_user": False, "grade": None, "pv_san": ["Qh4#"]},
    ]
    a = {"user_color": "white", "moves": moves}
    enrich(a)
    assert "best_line" not in moves[0]
    assert moves[2]["best_line"]["sans"] == ["e4", "Qh4+"]
    assert moves[2]["reply_line"]["summary"] == "Your opponent checkmates you."
