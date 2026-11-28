import chess

from chessreview.labels import label_move

M = chess.Move.from_uci


def test_missed_mate():
    # White: Qh5 ... back-rank: white rook a1, black king g8 behind pawns -> Ra8#
    b = chess.Board("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1")
    lab = label_move(b, M("a1a2"), M("a1a8"), None, mate_before=1, mate_after_for_opponent=None)
    assert lab == "Missed checkmate in 1 (best: Ra8#)"


def test_walked_into_mate():
    b = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2")
    lab = label_move(b, M("g2g4"), M("e2e4"), M("d8h4"), mate_before=None, mate_after_for_opponent=1)
    assert lab == "Walked into checkmate in 1"


def test_hung_piece():
    # White knight moves to c4 where black pawn on b5 takes it; no white defender of c4.
    b = chess.Board("4k3/8/8/1p6/8/4N3/8/4K3 w - - 0 1")
    lab = label_move(b, M("e3c4"), M("e1d2"), M("b5c4"), mate_before=None, mate_after_for_opponent=None)
    assert lab == "Left your knight on c4 undefended"


def test_missed_free_piece():
    # Black bishop on e5 undefended, white rook e1 can take it.
    b = chess.Board("4k3/8/8/4b3/8/8/8/K3R3 w - - 0 1")
    lab = label_move(b, M("a1b1"), M("e1e5"), None, mate_before=None, mate_after_for_opponent=None)
    assert lab == "Missed a free bishop on e5"


def test_plain_bad_move():
    b = chess.Board()
    assert label_move(b, M("g2g4"), M("e2e4"), M("e7e5"), None, None) is None


def test_free_piece_not_claimed_when_player_took_it():
    b = chess.Board("4k3/8/8/3n4/8/8/3R4/3QK3 w - - 0 1")
    assert label_move(b, M("d1d5"), M("d2d5"), None, None, None) is None


def test_recapture_is_not_free():
    # Black knight just captured a white queen on d5; taking it back isn't "free".
    b = chess.Board("4k3/8/8/3Q4/8/2n5/3R4/4K3 b - - 0 1")
    b.push(M("c3d5"))
    assert label_move(b, M("e1f1"), M("d2d5"), None, None, None) is None


def test_hung_piece_already_hanging_before_is_not_blamed():
    # White knight on c4 was already attacked by b5 pawn and undefended; white plays a king move.
    b = chess.Board("4k3/8/8/1p6/2N5/8/8/4K3 w - - 0 1")
    assert label_move(b, M("e1d1"), M("c4d6"), M("b5c4"), None, None) is None
