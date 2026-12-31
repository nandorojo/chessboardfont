"""Every board here is read back out of glyphs shaped by HarfBuzz and compared
with python-chess, which acts as the referee."""
import io
import random
import zipfile

import chess
import chess.pgn
import pytest
from fontTools.ttLib import TTFont

from shape import ROOT, Machine, Shaper, expand
from build import PLIES

START = chess.STARTING_FEN.split()[0]


@pytest.fixture(scope="session")
def font():
    return Shaper(ROOT / "dist" / "chess.ttf", Machine(PLIES))


def after(*sans):
    b = chess.Board()
    for s in sans:
        b.push_san(s)
    return expand(b.board_fen())


def random_game(seed, limit=PLIES):
    """Random legal play that keeps pieces on, so pins and doubles do occur."""
    rng, b, sans, pinned = random.Random(seed), chess.Board(), [], 0
    while len(sans) < limit and not b.is_game_over():
        moves = list(b.legal_moves)
        calm = [m for m in moves if not b.is_capture(m) and b.piece_type_at(m.from_square) != chess.KING]
        m = rng.choice(calm if calm and rng.random() < 0.8 else moves)
        kind = b.piece_type_at(m.from_square)
        if kind not in (chess.PAWN, chess.KING):
            rivals = [x for x in b.pseudo_legal_moves
                      if x.to_square == m.to_square and x.from_square != m.from_square
                      and b.piece_type_at(x.from_square) == kind and not b.is_legal(x)
                      and b.is_pinned(b.turn, x.from_square)]
            pinned += bool(rivals)
        sans.append(b.san(m))
        b.push(m)
    return sans, expand(b.board_fen()), pinned


@pytest.mark.parametrize("batch", range(16))
def test_random_games(font, batch):
    for seed in range(batch * 25, batch * 25 + 25):
        sans, want, _ = random_game(seed)
        assert font.board(" ".join(sans)) == want, (seed, sans)


@pytest.mark.parametrize("seed", range(8))
def test_every_position_along_the_way(font, seed):
    sans, _, _ = random_game(1000 + seed, 120)
    b = chess.Board()
    for i, s in enumerate(sans):
        b.push_san(s)
        assert font.board("".join(sans[:i + 1])) == expand(b.board_fen()), sans[:i + 1]


def test_random_games_do_exercise_pins():
    # i.e. moves written without a file only because the rival piece is pinned
    assert sum(random_game(s)[2] for s in range(40)) >= 10


@pytest.mark.parametrize("seed", range(8))
def test_from_to_notation(font, seed):
    rng, b, moves = random.Random(seed), chess.Board(), []
    while len(moves) < 200 and not b.is_game_over():
        m = rng.choice(list(b.legal_moves))
        moves.append(m.uci())
        b.push(m)
    assert font.board("".join(moves)) == expand(b.board_fen()), moves


@pytest.mark.parametrize("text, sans", [
    ("d4", ["d4"]),
    ("1. d4 d5 2. c4 e6", ["d4", "d5", "c4", "e6"]),
    ("1.d4 d5 2.c4 dxc4", ["d4", "d5", "c4", "dxc4"]),
    ("d4d5c4dc4", ["d4", "d5", "c4", "dxc4"]),
    ("D4 D5 Nf3 nf6", ["d4", "d5", "Nf3", "Nf6"]),
    ("B4 e5 Bb2", ["b4", "e5", "Bb2"]),
    ("e4 e5 \u2658f3 \u265ec6", ["e4", "e5", "Nf3", "Nc6"]),
    ("e4! e5? 2 Nf3!? Nc6?! $14 3 Bc4 +/- 1/2-1/2", ["e4", "e5", "Nf3", "Nc6", "Bc4"]),
    ("e4 e5 Nf3 Nc6 Bc4 Bc5 0-0", ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O"]),
    ("e4 e5 Nf3 Nc6 Bc4 Bc5 e1g1", ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O"]),
    ("d4 d5 Nc3 Nc6 Bf4 Bf5 Qd2 Qd7 O-O-O o-o-o",
     ["d4", "d5", "Nc3", "Nc6", "Bf4", "Bf5", "Qd2", "Qd7", "O-O-O", "O-O-O"]),
    # Nc3 is pinned, so Ne2 can only be the other knight.
    ("d4 Nf6 c4 e6 Nc3 Bb4 e3 O-O Ne2", ["d4", "Nf6", "c4", "e6", "Nc3", "Bb4", "e3", "O-O", "Ne2"]),
    ("e4 a6 e5 d5 exd6", ["e4", "a6", "e5", "d5", "exd6"]),
    ("a4 b5 axb5 a6 bxa6 Nc6 a7 Rb8 a8=N", ["a4", "b5", "axb5", "a6", "bxa6", "Nc6", "a7", "Rb8", "a8=N"]),
    ("a4 b5 axb5 a6 bxa6 Nc6 a7 Rb8 a8R", ["a4", "b5", "axb5", "a6", "bxa6", "Nc6", "a7", "Rb8", "a8=R"]),
    ("a4 b5 axb5 a6 bxa6 Nc6 a7 Rb8 a8", ["a4", "b5", "axb5", "a6", "bxa6", "Nc6", "a7", "Rb8", "a8=Q"]),
    ("e4 {the best move, says 1. d4 nobody (ha)} e5 (1... c5 2. Nf3 (2. c3 d5) d6) 2. Nf3",
     ["e4", "e5", "Nf3"]),
    ('[Event "Casual e4 Game"] [Date "1992.11.04"] 1. e4 e5 1-0', ["e4", "e5"]),
])
def test_notation(font, text, sans):
    assert font.board(text) == after(*sans)


@pytest.mark.parametrize("text", [" ", "1.", "e", "N", "Nf", "[", "hello", "Ke2", "O-O", "Qh5"])
def test_nothing_happens(font, text):
    assert font.board(text) == expand(START)


def test_the_other_side_may_move_instead(font):
    b = chess.Board()
    b.set_piece_at(chess.D4, b.remove_piece_at(chess.D2))
    b.set_piece_at(chess.E4, b.remove_piece_at(chess.E2))
    assert font.board("d4e4") == expand(b.board_fen())


def test_illegal_moves_are_skipped(font):
    assert font.board("e4 Ke4 e5 Qh8 Nf3") == after("e4", "e5", "Nf3")


def test_move_limit(font):
    shuffle = ["Nf3", "Nf6", "Ng1", "Ng8"] * (PLIES // 4)
    assert font.board(" ".join(shuffle)) == expand(START)
    assert font.board(" ".join(shuffle + ["e4", "e5"])) == expand(START)


OPERA = """1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7
8. Nc3 c6 9. Bg5 b5 10. Nxb5 cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7 14. Rd1 Qe6
15. Bxd7+ Nxd7 16. Qb8+ Nxb8 17. Rd8# 1-0"""


def test_opera_game(font):
    game = chess.pgn.read_game(io.StringIO(OPERA))
    assert font.board(OPERA) == expand(game.end().board().board_fen())


def test_layout(font):
    import uharfbuzz as hb
    for text in (" ", "e4", OPERA):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(font.font, buf)
        assert sum(p.x_advance for p in buf.glyph_positions) == font.font.face.upem


def test_playground_examples(font):
    """Every game on the web page is legal and renders as python-chess has it."""
    import re
    page = (ROOT / "web" / "index.html").read_text()
    listed = re.findall(r'<b>[^<]+</b><code>(.+?)</code>', page)
    listed = [re.sub(r"</?span>", "", x) for x in listed]
    assert len(listed) >= 10
    for text in listed:
        game = chess.pgn.read_game(io.StringIO(text))
        assert not game.errors, text
        assert font.board(text) == expand(game.end().board().board_fen()), text


def test_page_colors_match_the_font():
    """The page lists every color so it can be edited there. They start as the font's own."""
    import re
    page = (ROOT / "web" / "index.html").read_text()
    listed = re.search(r"--board \{.*?override-colors:(.*?);", page, re.S)[1]
    listed = dict(re.findall(r"(\d) (#\w+)", listed))
    colors = TTFont(ROOT / "web" / "chess.ttf")["CPAL"].palettes[0]
    assert listed == {str(i): "#%02x%02x%02x" % (c.red, c.green, c.blue) + ("" if c.alpha == 255 else "%02x" % c.alpha)
                      for i, c in enumerate(colors)}


def test_download_zip_matches_the_font():
    with zipfile.ZipFile(ROOT / "web" / "chess.zip") as z:
        assert sorted(z.namelist()) == ["chess.ttf", "chess.woff2"]
        for f in z.namelist():
            assert z.read(f) == (ROOT / "web" / f).read_bytes()
