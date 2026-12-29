"""Shape text with HarfBuzz and read the board back out of the glyph ids."""
import sys, pathlib
import uharfbuzz as hb

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "font"))
from rules import Machine  # noqa: E402

PIECES = "KQRBNPkqrbnp"


class Shaper:
    def __init__(self, path, machine):
        self.font = hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))
        self.seen = {}
        for block in (machine.done, machine.done_moved):
            for p in range(13):
                for i in range(64):
                    self.seen[block[p][i]] = (p, i)

    def glyphs(self, text, features=None):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.font, buf, features or {})
        return [i.codepoint for i in buf.glyph_infos]

    def board(self, text):
        """The placement field of a FEN, read from the shaped glyphs."""
        cells = [None] * 64
        for g in self.glyphs(text):
            if g in self.seen:
                p, i = self.seen[g]
                assert cells[i] is None, "square drawn twice"
                cells[i] = "." if p == 12 else PIECES[p]
        assert None not in cells, "missing squares: %r" % (cells,)
        return "/".join(
            "".join(cells[r * 8:r * 8 + 8]) for r in range(7, -1, -1))


def expand(placement):
    for n in "12345678":
        placement = placement.replace(n, "." * int(n))
    return placement
