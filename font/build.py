"""Build dist/chess.ttf and dist/chess.woff2."""
import pathlib
import shutil
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import fontTools.ttLib.tables.otTables as ot
from fontTools.fontBuilder import FontBuilder
from fontTools.ttLib import newTable
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphComponent
from fontTools.ttLib.tables.DefaultTable import DefaultTable

import pieces
from rules import EMPTY, Machine

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSION = "1.000"
PLIES = 400  # 200 full moves
CELL = 256
UPM = CELL * 8  # the board is exactly 1em square
DESCENT = 256

LIGHT, DARK, WHITE, WHITE_LINE, BLACK, BLACK_LINE, LAST_MOVE = range(7)
PALETTE = ["#F4EFE4", "#4377C6", "#FFFFFF", "#15171C", "#15171C", "#F3EEE3",
           "#FFC83DA6"]


def rgba(h):
    return tuple(int((h + "FF")[i:i + 2], 16) / 255 for i in (1, 3, 5, 7))


def rect(pen, x, y, w, h):
    pen.moveTo((x, y))
    pen.lineTo((x, y + h))
    pen.lineTo((x + w, y + h))
    pen.lineTo((x + w, y))
    pen.closePath()


def is_dark(i):
    return (i // 8 + i % 8) % 2 == 0


def at(i):
    return (i % 8) * CELL, (i // 8) * CELL - DESCENT


def composite(parts):
    g = Glyph()
    g.numberOfContours = -1
    g.components = []
    for name, x, y in parts:
        c = GlyphComponent()
        c.glyphName, c.x, c.y, c.flags = name, x, y, 0x0002 | 0x0004
        g.components.append(c)
    return g


def coordinates(names, flipped):
    """Rank numbers in the a-side corner, file letters along the bottom."""
    on_light, on_dark = [], []
    for k in range(8):
        file, rank = "abcdefgh"[k], str(k + 1)
        col, row = (7 - k, 7 - k) if flipped else (k, k)
        (on_dark if is_dark(row * 8) else on_light).append(
            (names[rank], 0, row * CELL - DESCENT + CELL))
        (on_dark if is_dark(col) else on_light).append(
            (names[file], (col + 1) * CELL, -DESCENT))
    return composite(on_light), composite(on_dark)


def build(plies=PLIES):
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    m = Machine(plies)
    names = list(m.g.names)
    glyphs = {n: Glyph() for n in names}
    color = {}

    def add(name, glyph):
        names.append(name)
        glyphs[name] = glyph
        return name

    pen = TTGlyphPen(None)
    rect(pen, 0, -DESCENT, UPM, UPM)
    add("p.light", pen.glyph())
    pen = TTGlyphPen(None)
    for i in range(64):
        if is_dark(i):
            rect(pen, *at(i), CELL, CELL)
    add("p.dark", pen.glyph())
    pen = TTGlyphPen(None)
    rect(pen, 0, 0, CELL, CELL)
    add("p.square", pen.glyph())

    chars = {}
    s = 2.15
    for c in pieces.CHARS:
        dx, dy = (9, -13) if c.isdigit() else (-10 * s - 5, 14 * s + 18)
        chars[c] = add("p.char." + c, pieces.to_glyph(pieces.char(c), s, dx, dy))
    for name, flipped in ((names[m.bg_done], False), (names[m.bg_flip], True)):
        a, b = coordinates(chars, flipped)
        tag = ".flip" if flipped else ""
        add("p.coords.light" + tag, a)
        add("p.coords.dark" + tag, b)
        color[name] = [("p.light", LIGHT), ("p.dark", DARK),
                       ("p.coords.light" + tag, DARK), ("p.coords.dark" + tag, LIGHT)]
        glyphs[name] = composite([("p.dark", 0, 0)])  # where colour isn't supported

    for i in range(64):
        n = names[m.tint[i]]
        glyphs[n] = composite([("p.square", *at(i))])
        copy = add("p.tint.%d" % i, composite([("p.square", *at(i))]))
        color[n] = [(copy, LAST_MOVE)]

    for k, kind in enumerate("KQRBNP"):
        art = {}
        for part, path in zip(("outer", "inner", "ring", "detail"), pieces.layers(kind)):
            art[part] = add("p.%s.%s" % (kind, part),
                            pieces.to_glyph(path, CELL / 100, 0, CELL))
        for i in range(64):
            here = {part: add("p.%s.%s.%d" % (kind, part, i), composite([(art[part], *at(i))]))
                    for part in ("outer", "inner", "detail")}
            for block in (m.done, m.done_moved):
                w, b = names[block[k][i]], names[block[k + 6][i]]
                glyphs[w] = composite([(art["ring"], *at(i)), (art["detail"], *at(i))])
                glyphs[b] = composite([(art["outer"], *at(i))])
                color[w] = [(here["outer"], WHITE_LINE), (here["inner"], WHITE),
                            (here["detail"], WHITE_LINE)]
                color[b] = [(here["outer"], BLACK), (here["detail"], BLACK_LINE)]

    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({c: names[g] for c, g in m.cmap().items()})
    fb.setupGlyf(glyphs)
    glyf = fb.font["glyf"]
    # Everything is drawn from the same origin. The one TURN glyph, which always
    # follows the last square, then moves the pen past the finished board.
    wide = {names[g] for g in m.turn + m.retry + m.ok + m.drop}
    fb.setupHorizontalMetrics({
        n: (UPM if n in wide else 0, getattr(glyf[n], "xMin", 0) or 0) for n in names})
    ascent = UPM - DESCENT
    fb.setupHorizontalHeader(ascent=ascent, descent=-DESCENT, lineGap=0)
    fb.setupOS2(sTypoAscender=ascent, sTypoDescender=-DESCENT, sTypoLineGap=0,
                usWinAscent=ascent, usWinDescent=DESCENT, fsSelection=0x40 | 0x80,
                sxHeight=1024, sCapHeight=1536, version=4)
    fb.setupNameTable({
        "familyName": "chess.ttf", "styleName": "Regular",
        "uniqueFontIdentifier": "chess.ttf " + VERSION, "fullName": "chess.ttf",
        "psName": "ChessTTF-Regular", "version": "Version " + VERSION})
    fb.setupPost(keepGlyphNames=False, isFixedPitch=0)
    fb.setupCOLR(color, version=0)
    fb.setupCPAL([[rgba(h) for h in PALETTE]])

    gdef = newTable("GDEF")
    gdef.table = ot.GDEF()
    gdef.table.Version = 0x00010000
    classes = ot.GlyphClassDef()
    classes.classDefs = {n: 3 if i in m.g.marks else 1 for i, n in enumerate(names)}
    gdef.table.GlyphClassDef = classes
    gdef.table.AttachList = gdef.table.LigCaretList = gdef.table.MarkAttachClassDef = None
    fb.font["GDEF"] = gdef

    gsub = DefaultTable("GSUB")
    gsub.data = m.gsub.compile(m.features)
    fb.font["GSUB"] = gsub
    return fb.font, m


def pack(web):
    """The download: both font files in one zip."""
    with zipfile.ZipFile(web / "chess.zip", "w") as z:
        for f in ("chess.ttf", "chess.woff2"):
            info = zipfile.ZipInfo(f)  # a fixed date, so the same font gives the same zip
            info.external_attr = 0o644 << 16
            z.writestr(info, (web / f).read_bytes(), zipfile.ZIP_DEFLATED)


if __name__ == "__main__":
    font, m = build()
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    font.save(out / "chess.ttf")
    font.flavor = "woff2"
    font.save(out / "chess.woff2")
    for f in ("chess.ttf", "chess.woff2"):  # the playground is self-contained
        shutil.copy(out / f, ROOT / "web" / f)
    pack(ROOT / "web")
    for k, v in m.gsub.stats.items():
        print("%-20s %d" % (k, v))
    for f in ("chess.ttf", "chess.woff2"):
        print("%-20s %d KB" % (f, (out / f).stat().st_size // 1024))
