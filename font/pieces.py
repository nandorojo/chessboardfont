"""Original piece artwork, drawn in a 100x100 box (y down) per square."""
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path
from pathops import LineCap, LineJoin, Path, PathOp, op

OUTLINE = 4.6
DETAIL = 3.2


def circle(x, y, r):
    return "M%g %g a%g %g 0 1 0 %g 0 a%g %g 0 1 0 %g 0 Z" % (
        x - r, y, r, r, 2 * r, r, r, -2 * r)


BASE = "M24 88 V83 Q24 77.5 30 77.5 H70 Q76 77.5 76 83 V88 Z"

# name: (filled shapes, detail strokes, detail dots)
ART = {
    "K": ([
        "M47 8 H53 V13 H58.5 V19 H53 V27 H47 V19 H41.5 V13 H47 Z",
        "M50 24 C56 24 59 30 57.5 37 C64 30 82 30 83 45 C83.8 56 74 62 70.5 72 V79"
        " H29.5 V72 C26 62 16.2 56 17 45 C18 30 36 30 42.5 37 C41 30 44 24 50 24 Z",
        BASE],
        ["M50 41 V66", "M50 66 C50 52 58 40 67 40 C74 40 75.5 46 74 50.5 C72 56.5 66 60 64 66.5",
         "M50 66 C50 52 42 40 33 40 C26 40 24.5 46 26 50.5 C28 56.5 34 60 36 66.5",
         "M30 70.5 Q50 65 70 70.5", "M29 78.5 H71"], []),
    "Q": ([
        "M30 74 L17 37 L33.5 54 L33 28 L44.5 51 L50 23 L55.5 51 L67 28 L66.5 54 L83 37 L70 74"
        " V80 H30 Z",
        circle(15.5, 34, 5.2), circle(32.5, 24.5, 5.2), circle(50, 19, 5.2),
        circle(67.5, 24.5, 5.2), circle(84.5, 34, 5.2), BASE],
        ["M29 65.5 Q50 60 71 65.5", "M30.5 72.5 Q50 67.5 69.5 72.5", "M29 78.5 H71"], []),
    "R": ([
        "M27 20 H36.5 V26.5 H45 V20 H55 V26.5 H63.5 V20 H73 V36 L65.5 43 V64 L71 71 V79"
        " H29 V71 L34.5 64 V43 L27 36 Z", BASE],
        ["M31 36.5 H69", "M36 43.5 H64", "M36 64 H64", "M29 78.5 H71"], []),
    "B": ([
        circle(50, 16.5, 5.4),
        "M50 21 C58 26 68.5 36 68.5 49 C68.5 56 65 60 62 63.5 L66 72 V79 H34 V72 L38 63.5"
        " C35 60 31.5 56 31.5 49 C31.5 36 42 26 50 21 Z", BASE],
        ["M50 35 V52", "M42 43.5 H58", "M38.5 63.5 H61.5", "M35.5 71 H64.5", "M29 78.5 H71"], []),
    "N": ([
        "M43 27 L41.5 15.5 L51 22 C69 24.5 78 41 76 61 C75.4 67 74 73 74 79 H33"
        " C33 66 45 61 48.5 49.5 C44 53.5 39.5 54.5 35.5 55.5 C33 58.5 31 62 27 62"
        " C21.5 62 18 57 19.5 52 C21 47 27 42 30 35.5 C32 31.5 37 28 43 27 Z", BASE],
        ["M56 29.5 C67.5 35 70 50 67.5 70", "M48.5 49.5 C51 46 51.5 43 51 39.5",
         "M29 78.5 H71"],
        [circle(40.5, 37, 2.9), circle(25.5, 54.5, 1.9)]),
    "P": ([
        circle(50, 34.5, 11.5),
        "M38 45.5 H62 Q64.5 45.5 64.5 48 V49 Q64.5 51.5 62 51.5 H58.5 C59.5 61 64 67 69 72"
        " V79 H31 V72 C36 67 40.5 61 41.5 51.5 H38 Q35.5 51.5 35.5 49 V48 Q35.5 45.5 38 45.5 Z",
        BASE],
        ["M42 51.5 H58", "M29 78.5 H71"], []),
}

# Board coordinates: single-stroke characters on a 10x14 grid.
CHARS = {
    "a": ["M8.2 5 V14", "M8.2 9.5 A3.6 4.3 0 1 0 1 9.5 A3.6 4.3 0 1 0 8.2 9.5"],
    "b": ["M1.4 0 V14", "M1.4 9.5 A3.6 4.3 0 1 0 8.6 9.5 A3.6 4.3 0 1 0 1.4 9.5"],
    "c": ["M8 7 A3.7 4.3 0 1 0 8 12"],
    "d": ["M8.2 0 V14", "M8.2 9.5 A3.6 4.3 0 1 0 1 9.5 A3.6 4.3 0 1 0 8.2 9.5"],
    "e": ["M1.2 9.4 H8.4 A3.6 4.2 0 1 0 7.6 12.4"],
    "f": ["M7.6 0.4 C4.6 -0.4 3.8 1 3.8 3.4 V14", "M1.2 5.6 H7"],
    "g": ["M8.2 5 V14.4 C8.2 18 4 18.6 1.6 16.8", "M8.2 9.5 A3.6 4.3 0 1 0 1 9.5 A3.6 4.3 0 1 0 8.2 9.5"],
    "h": ["M1.4 0 V14", "M1.4 8.6 C2 4.6 8 4 8 8.6 V14"],
    "1": ["M1.8 3 L5 0.6 V14"],
    "2": ["M1.4 3.6 C1.8 -0.6 8.4 -0.4 8.2 4 C8 7.4 3 9.6 1.4 13.4 H8.8"],
    "3": ["M1.4 1 H8 L4.4 5.6 C9.6 5.4 9.8 13.4 4.6 13.5 C2.8 13.5 1.6 12.6 1 11.2"],
    "4": ["M6.4 14 V0.6 L0.8 9.8 H9"],
    "5": ["M8 0.8 H2.4 L1.8 6.4 C4.4 4.4 8.8 5.6 8.6 9.4 C8.4 13.8 3 14.6 1 11.6"],
    "6": ["M7 0.4 C4 3 1.2 6.4 1.2 9.6 A3.7 4 0 1 0 8.6 9.6 A3.7 4 0 0 0 1.4 8.4"],
    "7": ["M1 0.8 H8.6 C6 4.6 4.4 9 4 14"],
    "8": ["M4.8 6.2 A3 2.9 0 1 1 4.9 6.2 A3.7 3.7 0 1 1 4.8 6.2"],
}


def path_of(d):
    p = Path()
    parse_path(d, p.getPen())
    return p


def union(paths):
    out = Path()
    for p in paths:
        out = op(out, p, PathOp.UNION, fix_winding=True)
    return out


def stroke(p, width):
    q = Path(p)
    q.stroke(width, LineCap.ROUND_CAP, LineJoin.ROUND_JOIN, 4)
    q.convertConicsToQuads(0.05)
    q.simplify(fix_winding=True)
    return q


def to_glyph(p, scale, dx=0, dy=0):
    """100-box path (y down) to a TrueType glyph."""
    pen = TTGlyphPen(None)
    quad = Cu2QuPen(pen, 0.6, reverse_direction=False)
    p.draw(TransformPen(quad, (scale, 0, 0, -scale, dx, dy)))
    return pen.glyph()


def layers(kind):
    """(outer silhouette, inner fill, outline ring, inner detail)"""
    shapes, lines, dots = ART[kind]
    body = union([path_of(d) for d in shapes])
    outer = union([body, stroke(body, OUTLINE)])
    inner = op(body, stroke(body, OUTLINE * 0.35), PathOp.DIFFERENCE, fix_winding=True)
    ink = union([stroke(path_of(d), DETAIL) for d in lines] + [path_of(d) for d in dots])
    detail = op(ink, inner, PathOp.INTERSECTION, fix_winding=True)
    ring = op(outer, inner, PathOp.DIFFERENCE, fix_winding=True)
    return outer, inner, ring, detail


def char(c, weight=2.1):
    return union([stroke(path_of(d), weight) for d in CHARS[c]])
