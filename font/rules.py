"""Chess, as glyph substitution rules.

The shaping buffer is the whole machine. After setup it looks like this:

    BOARD  a1 b1 c1 ... h8  TURN  |  HEAD DIS SQUARE  |  HEAD DIS SQUARE ...
           `--- 64 glyphs ---'       `--- move 1 ---'    `--- move 2 ---'

The program in `Machine.play` then runs once per half-move. Every run works out
which piece the first move refers to, updates the 64 cells in place, and folds
the used-up move into TURN, so the next move slides up against the board.

Two tricks keep the rules short:

* Untouched cells are classed as marks in GDEF, so a lookup flagged
  IgnoreMarks sees only the handful of glyphs that matter right now.
* The program is stored once. Each half-move is a set of one-rule dispatcher
  lookups that call it (see Gsub.dispatch).
"""
from gsub import Gsub, Rule, IGNORE_MARKS

WHITE, BLACK = 0, 1
EMPTY = 12
K, Q, R, B, N, P = range(6)
OO, OOO = 6, 7
PUSH, CAPTURE, EP = 5, 6, 7  # what a pawn's target square says about the move
START = [R, N, B, Q, K, B, N, R]


def piece(color, kind):
    return color * 6 + kind


class Glyphs:
    """Allocates contiguous glyph id blocks."""

    def __init__(self):
        self.names = [".notdef"]
        self.marks = set()

    def one(self, name, mark=False):
        self.names.append(name)
        if mark:
            self.marks.add(len(self.names) - 1)
        return len(self.names) - 1

    def many(self, name, n, mark=False):
        return [self.one("%s.%d" % (name, i), mark) for i in range(n)]

    def board(self, name, mark=False):
        """13 contents x 64 squares; result[content][square]."""
        flat = self.many(name, 13 * 64, mark)
        return [flat[i * 64:i * 64 + 64] for i in range(13)]


def flat(block):
    return [g for row in block for g in row]


class Machine:
    def __init__(self, plies):
        self.plies = plies
        g = self.g = Glyphs()
        s = self.gsub = Gsub()

        # --- text -------------------------------------------------------------
        self.space = g.one("space")
        self.file = g.many("file", 8)
        self.rank = g.many("rank", 8)
        self.letter = g.many("letter", 5)  # K Q R B N
        self.x = g.one("capture")
        self.o = g.one("castle_o")
        self.dash = g.one("dash")
        self.equals = g.one("equals")
        self.brackets = g.many("bracket", 6)  # { } [ ] ( )
        self.other = g.one("other")
        self.raw = list(range(self.space, self.other + 1))

        # --- parsed moves -----------------------------------------------------
        self.junk = g.one("junk")
        self.comment = g.many("comment", 2)
        self.variation = g.many("variation", 3)
        self.vopen = g.many("vopen", 3)
        self.vclose = g.many("vclose", 3)
        self.square = g.many("square", 64)
        self.nosquare = g.one("nosquare")
        self.castle = g.many("castle", 2)
        self.promo = g.many("promo", 5)
        self.head = g.many("head", 8)  # K Q R B N P O-O O-O-O
        self.live = [g.many("live.w", 8), g.many("live.b", 8)]
        self.nodis = g.one("nodis")
        self.source = g.many("source", 64)
        self.stash = g.board("stash")  # target square + what stood on it
        self.used = g.one("used")

        # --- state ------------------------------------------------------------
        self.start = g.one("start")
        self.bg = g.one("bg")
        self.turn = g.many("turn", 2)
        self.retry = g.many("retry", 2)
        self.ok = g.many("ok", 2)
        self.drop = g.many("drop", 2)
        self.cell = g.board("cell", mark=True)
        self.moved = g.board("moved", mark=True)  # touched by the last move
        self.target = g.board("target")
        self.aim = [
            [g.many("aim.%d.%d" % (c, k), 64) for k in range(8)] for c in (0, 1)
        ]
        self.maybe = g.board("maybe")
        self.sure = g.board("sure")
        self.mover = g.board("mover")

        # --- what you see -----------------------------------------------------
        self.bg_done = g.one("board")
        self.bg_flip = g.one("board.flip")
        self.tint = g.many("tint", 64)
        self.done = g.board("done")
        self.done_moved = g.board("done_moved")

        self.setup()
        self.build_steps()
        for _ in range(plies):
            for lookup in self.program:
                s.step(lookup)
        s.step(self.gate)
        s.step(s.single(  # past the move limit: show what we have
            {**dict(zip(flat(self.cell), flat(self.done))),
             **dict(zip(flat(self.moved), flat(self.done_moved))),
             self.bg: self.bg_done}))
        core = len(s.steps)
        hl = s.step(s.multiple({
            self.done_moved[p][i]: [self.tint[i], self.done[p][i]]
            for p in range(13) for i in range(64)}))
        flip = {self.bg_done: self.bg_flip, self.bg_flip: self.bg_done}
        for i in range(64):
            flip[self.tint[i]] = self.tint[63 - i]
            for p in range(13):
                flip[self.done[p][i]] = self.done[p][63 - i]
                flip[self.done_moved[p][i]] = self.done_moved[p][63 - i]
        fl = s.step(s.single(flip))
        self.features = [("ccmp", list(range(core))), ("ss01", [hl]), ("ss02", [fl])]

    # ------------------------------------------------------------------ parsing
    def cmap(self):
        m = {c: self.other for c in range(0x21, 0x7F)}
        m.update({c: self.other for c in (
            0xA1, 0xA7, 0xAB, 0xBB, 0xB1, 0xBD, 0xB7, 0x2018, 0x2019, 0x201C,
            0x201D, 0x2020, 0x2021, 0x2026, 0x2213, 0x221E, 0x2A71, 0x2A72,
            0x25A1, 0x2659, 0x265F)})
        for c in (0x09, 0x0A, 0x0D, 0x20, 0xA0, 0x2009, 0x202F):
            m[c] = self.space
        for i in range(8):
            m[ord("a") + i] = m[ord("A") + i] = self.file[i]
            m[ord("1") + i] = self.rank[i]
        for i, ch in enumerate("KQRBN"):
            m[ord(ch)] = self.letter[i]
            if ch != "B":
                m[ord(ch.lower())] = self.letter[i]
            m[0x2654 + i] = m[0x265A + i] = self.letter[i]
        for ch in "xX\u00d7:":
            m[ord(ch)] = self.x
        for ch in "oO0":
            m[ord(ch)] = self.o
        for ch in "-\u2010\u2011\u2012\u2013\u2014\u2212":
            m[ord(ch)] = self.dash
        m[ord("=")] = self.equals
        for i, ch in enumerate("{}[]()"):
            m[ord(ch)] = self.brackets[i]
        return m

    def setup(self):
        s, raw = self.gsub, self.raw
        step, ctx, one = s.step, s.context, s.single

        def to(glyphs, out):
            return one({x: out for x in glyphs})

        # Put a START in front of the first character, then unfold it into a
        # board with the pieces set up.
        step(ctx([
            Rule([raw], [raw], [], None),
            Rule([], [raw], [], s.multiple({x: [self.start, x] for x in raw})),
        ]))
        cells = []
        for i in range(64):
            r, f = divmod(i, 8)
            p = {0: piece(WHITE, START[f]), 1: piece(WHITE, P),
                 6: piece(BLACK, P), 7: piece(BLACK, START[f])}.get(r, EMPTY)
            cells.append(self.cell[p][i])
        step(s.multiple({self.start: [self.bg] + cells + [self.turn[WHITE]]}))

        # {comments}, [headers] and (variations (nested, even)).
        for n in range(2):
            opening, closing = self.brackets[2 * n], self.brackets[2 * n + 1]
            inside = self.comment[n]
            step(ctx([
                Rule([[opening, inside]], [[closing]], [], to([closing], self.junk)),
                Rule([[opening, inside]], [raw], [], to(raw, inside)),
            ]))
        po, pc = self.brackets[4], self.brackets[5]
        text = raw + self.comment + self.brackets[:4] + [self.junk]
        rules = []
        for d in range(3):
            state = [self.vopen[d], self.variation[d]]
            if d < 2:
                state.append(self.vclose[d + 1])
                rules.append(Rule([state], [[po]], [], to([po], self.vopen[d + 1])))
            rules.append(Rule([state], [[pc]], [], to([pc], self.vclose[d])))
            rules.append(Rule([state], [text], [], to(text, self.variation[d])))
        rules.append(Rule([], [[po]], [], to([po], self.vopen[0])))
        step(ctx(rules))

        file, rank, letter = self.file, self.rank, self.letter
        # Phones capitalise: "B4" is a pawn move unless it is "B4d5" or "B4xd5".
        step(ctx([
            Rule([], [[letter[B]]], [rank, file + [self.x]], None),
            Rule([], [[letter[B]]], [rank], to([letter[B]], file[1])),
        ]))
        # A digit only counts right after a file or a piece; move numbers don't.
        step(ctx([
            Rule([file + letter], [rank], [], None),
            Rule([], [rank], [], to(rank, self.junk)),
        ]))
        o, d = self.o, self.dash
        step(s.ligature({(o, d, o, d, o): self.castle[1], (o, d, o): self.castle[0]}))

        last, more = [rank[0], rank[7]], file + rank + [self.x]
        promo = one({letter[k]: self.promo[k] for k in (Q, R, B, N)})
        officers = [letter[k] for k in (Q, R, B, N)]
        lower_b = to([file[1]], self.promo[B])
        step(ctx([
            Rule([[self.equals]], [officers], [], promo),
            Rule([[self.equals]], [[file[1]]], [], lower_b),
            # e7e8q is unmistakable; a bare e8 must not steal the N of "e8 Nf3".
            Rule([file, [rank[1], rank[6]], file, last], [officers], [], promo),
            Rule([file, [rank[1], rank[6]], file, last], [[file[1]]], [file], lower_b),
            Rule([file, last], [officers], [more], None),
            Rule([file, last], [officers], [], promo),
            Rule([file, last], [[file[1]]], [more], None),
            Rule([file, last], [[file[1]]], [], lower_b),
        ]))

        noise = [self.space, self.x, o, d, self.equals, self.other]
        noise += self.brackets + self.comment + self.variation + self.vopen + self.vclose
        step(to(noise, self.junk))

        # Swallow junk: long runs collapse to one, and the glyph before eats it.
        # (Substituting to nothing also works in most engines. Most.)
        runs = s.ligature({(self.junk,) * n: self.junk for n in range(2, 40)})
        tokens = (file + rank + letter + self.castle + self.promo + self.square
                  + self.head + [self.nodis, self.nosquare, self.turn[WHITE]])
        eat = s.ligature({(t, self.junk): t for t in tokens})
        for x in (runs, runs, runs, eat):
            step(x)

        step(s.ligature({(file[i % 8], rank[i // 8]): self.square[i] for i in range(64)}))

        # Every move becomes exactly HEAD DIS SQUARE (and maybe PROMO).
        sq, head = self.square, self.head
        plain = s.multiple({letter[k]: [head[k], self.nodis] for k in range(5)})
        step(ctx([
            Rule([], [letter], [sq], plain),
            Rule([], [letter], [file + rank, sq],
                 one({letter[k]: head[k] for k in range(5)})),
            Rule([], [letter], [], to(letter, self.junk)),
            Rule([head[:5]], [file + rank], [sq], None),
            Rule([], [file], [sq], s.multiple({f: [head[P], f] for f in file})),
            Rule([], [file + rank], [], to(file + rank, self.junk)),
            Rule([[self.nodis] + file + rank], [sq], [], None),
            Rule([], [sq], [], s.multiple({q: [head[P], self.nodis, q] for q in sq})),
            Rule([sq], [self.promo], [], None),
            Rule([], [self.promo], [], to(self.promo, self.junk)),
            Rule([], [self.castle], [], s.multiple({
                self.castle[i]: [head[OO + i], self.nodis, self.nosquare]
                for i in (0, 1)})),
        ]))
        for x in (runs, eat):
            step(x)

    # ------------------------------------------------------------------ playing
    def build_steps(self):
        s = self.gsub
        ctx, one = s.context, s.single
        cell, target, aim = self.cell, self.target, self.aim
        maybe, sure, mover = self.maybe, self.sure, self.mover
        E = EMPTY

        def cast(src, dst, contents=range(13)):
            return one({a: b for p in contents for a, b in zip(src[p], dst[p])})

        def become(src, content, dst=cell, contents=range(13)):
            return one({src[p][i]: dst[content][i] for p in contents for i in range(64)})

        aims = [a for side in aim for a in flat(side)]
        ANY = frozenset(flat(cell) + flat(self.moved) + flat(target) + aims
                        + flat(maybe) + flat(sure) + flat(mover))
        lives = flat(self.live)
        dis = [self.nodis] + self.file + self.rank + self.source
        to_play = self.turn + self.retry
        ours = [[self.turn[c], self.retry[c]] for c in (0, 1)]
        side = [range(0, 6), range(6, 12)]

        # Anything left to do? If not, freeze the board; every later pass then
        # finds nothing it recognises and costs next to nothing.
        frozen = [self.bg_done] + flat(self.done) + flat(self.done_moved)
        to_done = one({**dict(zip(flat(cell), flat(self.done))),
                       **dict(zip(flat(self.moved), flat(self.done_moved)))})
        self.gate = s.dispatch(ctx([
            Rule([frozen], [flat(cell) + flat(self.moved)], [], to_done),
            Rule([], [flat(self.moved)], [], cast(self.moved, cell)),
            Rule([], [[self.bg]], [ANY] * 64 + [to_play, self.head], None),
            Rule([], [[self.bg]], [], one({self.bg: self.bg_done})),
        ]))

        # The next move belongs to whoever's turn it is.
        activate = ctx([
            Rule([ours[c]], [self.head], [], one(dict(zip(self.head, self.live[c]))))
            for c in (0, 1)])

        # Find the square the move names.
        to_target = cast(cell, target)
        locate = s.dispatch(ctx([
            Rule([], [[cell[p][i] for p in range(13)]],
                 [ANY] * (63 - i) + [to_play, lives, dis, [self.square[i]]], to_target)
            for i in range(64)]))

        # If the mover already owns that square it must be a "from" square, as in
        # e2e4 or Qh4e1. Fold it into the move and look again.
        fold = s.ligature({
            (self.nodis, self.square[i], self.head[P], self.nodis): self.source[i]
            for i in range(64)})
        tail = [[self.nodis], self.square, [self.head[P]], [self.nodis]]
        from_to = ctx(
            [Rule([[g for p in side[c] for g in target[p]], ours[c], [self.live[c][P]]],
                  tail, [self.square], fold) for c in (0, 1)]
            + [Rule([target[piece(c, k)], ours[c], [self.live[c][k]]],
                    tail, [self.square], fold) for c in (0, 1) for k in range(5)],
            IGNORE_MARKS)
        pick_source = ctx([
            Rule([], [flat(target)], [to_play, lives, self.source], cast(target, mover))
        ], IGNORE_MARKS)

        # e2e4 says nothing about the piece, so read it off the board.
        king_hop = []
        for c, home in ((WHITE, 0), (BLACK, 56)):
            for move, dest in ((OO, 6), (OOO, 2)):
                king = [mover[piece(c, K)][home + 4]]
                goal = [target[E][home + dest]]
                span = [goal, [cell[E][home + 3]], king] if move == OOO else \
                    [king, [cell[E][home + 5]], goal]
                rest = 64 - (home + (5 if move == OOO else 7))
                king_hop.append(Rule(
                    span + [ANY] * rest + [ours[c]], [[self.live[c][K], self.live[c][P]]],
                    [self.source],
                    one({self.live[c][k]: self.live[c][move] for k in (K, P)})))
        king_hop = ctx(king_hop)
        movers = [m for m in self.live[0][:6] + self.live[1][:6]]
        read_kind = ctx([
            Rule([mover[piece(c, k)]] + gap + [ours[c]], [movers], [self.source],
                 one({self.live[d][j]: self.live[d][k] for d in (0, 1) for j in range(6)}))
            for c in (0, 1) for k in range(6) for gap in ([], [flat(target)])
        ], IGNORE_MARKS)

        # Remember what stood on the target, then turn the target into a beacon
        # that says what is trying to land there.
        stash = ctx([
            Rule([target[p]] + gap + [to_play, lives, dis], [self.square], [],
                 one(dict(zip(self.square, self.stash[p]))))
            for p in range(13) for gap in ([], [flat(mover)])
        ], IGNORE_MARKS)
        beacon = []
        for c in (0, 1):
            others = [g for p in range(13) if p not in side[c] for g in target[p]]
            theirs = [g for p in side[1 - c] for g in target[p]]
            for gap in ([], [flat(mover)]):
                for k in range(5):
                    beacon.append(Rule([], [others], gap + [ours[c], [self.live[c][k]]],
                                       become(target, k, aim[c])))
                pawn = gap + [ours[c], [self.live[c][P]]]
                empty = target[E]
                with_file = self.file + self.source
                beacon += [
                    Rule([], [empty], pawn + [[self.nodis]], become(target, PUSH, aim[c])),
                    Rule([], [theirs], pawn + [with_file], become(target, CAPTURE, aim[c])),
                    Rule([], [empty], pawn + [with_file], become(target, EP, aim[c])),
                ]
        beacon = ctx(beacon, IGNORE_MARKS)

        # Which pieces could get there? Pure geometry, one rule per
        # (piece, direction, distance).
        select = one({**{a: b for a, b in zip(flat(cell), flat(maybe))},
                      **{a: b for a, b in zip(flat(mover), flat(sure))}})
        geometry = []

        def on_board(df, dr, n):
            return [i for i in range(64)
                    if 0 <= i % 8 + df * n < 8 and 0 <= i // 8 + dr * n < 8]

        def reach(p, squares, df, dr, n, goal, before=None, after=None):
            """Piece p on one of `squares` sees `goal` n steps away, path clear."""
            off = df + 8 * dr
            path = [ANY] * (abs(off) * n - 1) + [goal]
            for j in range(1, n):
                path[abs(off) * j - 1] = cell[E]
            here = [b[p][i] for b in (cell, mover) for i in squares]
            if off > 0:
                return Rule(before or [], [here], path, select)
            return Rule(path[::-1], [here], after or [], select)

        straight = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        diagonal = [(1, 1), (-1, 1), (1, -1), (-1, -1)]
        hops = [(1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)]
        for c in (0, 1):
            for df, dr in hops:
                geometry.append(reach(piece(c, N), on_board(df, dr, 1), df, dr, 1, aim[c][N]))
            for df, dr in straight + diagonal:
                geometry.append(reach(piece(c, K), on_board(df, dr, 1), df, dr, 1, aim[c][K]))
            for k, dirs in ((R, straight), (B, diagonal), (Q, straight + diagonal)):
                for df, dr in dirs:
                    for n in range(1, 8):
                        geometry.append(reach(
                            piece(c, k), on_board(df, dr, n), df, dr, n, aim[c][k]))
            up = 1 if c == WHITE else -1
            home = [i for i in range(64) if i // 8 == (1 if c == WHITE else 6)]
            fifth = [i for i in range(64) if i // 8 == (4 if c == WHITE else 3)]
            # A pawn written with a from-square may be pushing too.
            pushes = aim[c][PUSH] + aim[c][EP]
            pawn = piece(c, P)
            geometry.append(reach(pawn, on_board(0, up, 1), 0, up, 1, pushes))
            geometry.append(reach(pawn, home, 0, up, 2, pushes))
            for df in (1, -1):
                ok = on_board(df, up, 1)
                geometry.append(reach(pawn, ok, df, up, 1, aim[c][CAPTURE]))
                # En passant: the pawn being taken stands right beside us.
                victim = [cell[piece(1 - c, P)]]
                rule = reach(pawn, [i for i in ok if i in fifth], df, up, 1, aim[c][EP])
                if df > 0:
                    if rule.after:
                        rule.after[0] = frozenset(victim[0])
                    else:
                        rule.after = [frozenset(victim[0])]
                else:
                    if rule.before:
                        rule.before[-1] = frozenset(victim[0])
                    else:
                        rule.before = [frozenset(victim[0])]
                geometry.append(rule)
            # Castling: king and rook at home, nothing in between.
            h = 0 if c == WHITE else 56
            king = [b[piece(c, K)][h + 4] for b in (cell, mover)]
            rook = lambda i: [cell[piece(c, R)][h + i]]
            free = lambda i: [cell[E][h + i], target[E][h + i]]
            tail = [ANY] * (56 - h) + [ours[c]]
            geometry.append(Rule([], [king], [free(5), free(6), rook(7)] + tail
                                 + [[self.live[c][OO]]], select))
            geometry.append(Rule([rook(0), free(1), free(2), free(3)], [king],
                                 [ANY] * 3 + tail + [[self.live[c][OOO]]], select))
        geometry = s.dispatch(ctx(geometry))

        # Nbd2, R1e2: drop candidates on the wrong file or rank.
        crowd = flat(maybe) + flat(sure) + flat(mover) + aims + flat(target)
        drop = cast(maybe, cell)
        men = range(12)
        narrow = []
        for m in range(9):
            path = [crowd] * m + [to_play, lives]
            for i in range(8):
                narrow.append(Rule([], [[maybe[p][q] for p in men for q in range(64)
                                         if q % 8 != i]], path + [[self.file[i]]], drop))
                narrow.append(Rule([], [[maybe[p][q] for p in men for q in range(64)
                                         if q // 8 != i]], path + [[self.rank[i]]], drop))
            narrow.append(Rule([], [flat(maybe[:12])], path + [self.source], drop))
        narrow = ctx(narrow, IGNORE_MARKS)

        # Ne2 with a second knight pinned on c3 is not ambiguous, so SAN leaves
        # the file out. Which means we have to understand pins.
        unpick = one({**dict(zip(flat(maybe), flat(cell))),
                      **dict(zip(flat(sure), flat(cell)))})
        pins = []
        for c in (0, 1):
            king = cell[piece(c, K)]
            for dirs, sliders in ((straight, (R, Q)), (diagonal, (B, Q))):
                attackers = [g for k in sliders for g in cell[piece(1 - c, k)]]
                for df, dr in dirs:
                    off = df + 8 * dr
                    if off < 0:
                        continue  # each line is covered once, both ways round
                    for i in range(1, 7):
                        for j in range(1, 8 - i):
                            squares = [q for q in on_board(df, dr, i)
                                       if q in on_board(-df, -dr, j)]
                            if not squares:
                                continue
                            here = [b[p][q] for b in (maybe, sure)
                                    for p in side[c] for q in squares]
                            for far, near in ((king, attackers), (attackers, king)):
                                ahead = [ANY] * (off * i - 1) + [far]
                                behind = [ANY] * (off * j - 1) + [near]
                                for n in range(1, i):
                                    ahead[off * n - 1] = cell[E]
                                for n in range(1, j):
                                    behind[off * n - 1] = cell[E]
                                pins.append(Rule(behind[::-1], [here], ahead, unpick))
        pins = ctx(pins)

        to_mover = one({**dict(zip(flat(maybe), flat(mover))),
                        **dict(zip(flat(sure), flat(mover)))})
        choose = ctx([
            Rule([], [flat(sure)], [], to_mover),
            Rule([], [flat(mover)], [], cast(mover, cell)),
            Rule([flat(mover)], [flat(maybe)], [], drop),
            Rule([flat(mover), aims], [flat(maybe)], [], drop),
            Rule([], [flat(maybe)], [], to_mover),
        ], IGNORE_MARKS)

        # The rook's half of castling.
        side_step = []
        for c in (0, 1):
            h = 0 if c == WHITE else 56
            kg, rk = piece(c, K), piece(c, R)
            king = [mover[kg][h + 4]]
            tail = [ANY] * (56 - h) + [ours[c]]
            short, long = tail + [[self.live[c][OO]]], tail + [[self.live[c][OOO]]]
            put = lambda p, i, block: one({
                g: block[p][h + i] for g in
                [cell[E][h + i], target[E][h + i], cell[rk][h + i]]})
            free = lambda i: [cell[E][h + i], target[E][h + i]]
            side_step += [
                Rule([king], [free(5)], [ANY, ANY] + short, put(rk, 5, cell)),
                Rule([king, ANY], [free(6)], [ANY] + short, put(kg, 6, self.moved)),
                Rule([king, ANY, ANY], [[cell[rk][h + 7]]], short, put(E, 7, cell)),
                Rule([], [[cell[rk][h]]], [ANY] * 3 + [king] + [ANY] * 3 + long,
                     put(E, 0, cell)),
                Rule([], [free(2)], [ANY, king] + [ANY] * 3 + long, put(kg, 2, self.moved)),
                Rule([], [free(3)], [king] + [ANY] * 3 + long, put(rk, 3, cell)),
            ]
        side_step = ctx(side_step)

        # En passant leaves a pawn to clean up.
        remove = one({cell[p][i]: cell[E][i] for p in (P, 6 + P) for i in range(64)})
        en_passant = []
        for c in (0, 1):
            victims = [i for i in range(64) if i // 8 == (4 if c == WHITE else 3)]
            pawn, goal = piece(c, P), aim[c][EP]
            for df in (-1, 1):
                here = [cell[piece(1 - c, P)][i] for i in victims if 0 <= i % 8 + df < 8]
                before, after = [], []
                if df > 0:
                    after = [mover[pawn]]
                else:
                    before = [mover[pawn]]
                if c == WHITE:
                    after = after + [ANY] * (7 - len(after)) + [goal]
                else:
                    before = [goal] + [ANY] * (7 - len(before)) + before
                en_passant.append(Rule(before, [here], after, remove))
        en_passant = ctx(en_passant)

        # Did it work? If the side to move can't do it, let the other side try
        # ("d4e4" plays both of White's pawns). If nobody can, skip the move.
        flip = [1, 0]
        done = {g: self.ok[flip[c]] for c in (0, 1) for g in ours[c]}
        sources = self.source
        verdict = ctx([
            Rule([flat(mover)], [to_play], [], one(done)),
            Rule([flat(mover), aims], [to_play], [], one(done)),
            Rule([], [self.turn], [lives, sources],
                 one({self.turn[c]: self.drop[c] for c in (0, 1)})),
            Rule([], [self.retry], [lives],
                 one({self.retry[c]: self.drop[flip[c]] for c in (0, 1)})),
            Rule([], [self.turn], [lives],
                 one({self.turn[c]: self.retry[flip[c]] for c in (0, 1)})),
        ], IGNORE_MARKS)

        # Land the piece, or put everything back.
        kinds = [K, Q, R, B, N, P, P, P]

        def land(kind_of):
            return one({aim[c][k][i]: self.moved[piece(c, kind_of(k))][i]
                        for c in (0, 1) for k in range(8) for i in range(64)})

        failed = self.retry + self.drop
        squares = self.square + flat(self.stash) + [self.nosquare]
        last = [aim[0][k][i] for k in (5, 6, 7) for i in range(56, 64)]
        last += [aim[1][k][i] for k in (5, 6, 7) for i in range(8)]
        settle = [Rule([], [aims], [failed, lives, dis, self.stash[p]],
                       one({a[i]: cell[p][i] for sd in aim for a in sd for i in range(64)}))
                  for p in range(13)]
        for k in (Q, R, B, N):
            for gap in ([], [flat(mover)]):
                settle.append(Rule([], [last], gap + [self.ok, lives, dis, squares,
                                                      [self.promo[k]]], land(lambda _: k)))
        used = lambda gs: one({x: self.used for x in gs})
        settle += [
            Rule([], [last], [], land(lambda _: Q)),
            Rule([], [aims], [], land(lambda k: kinds[k])),
            Rule([], [flat(target)], [], cast(target, cell)),
            Rule([], [flat(maybe)], [], drop),
            Rule([], [flat(mover)], [], become(mover, E, self.moved)),
            Rule([self.ok + self.drop], [lives], [], used(lives)),
            Rule([], [lives], [], one({self.live[c][k]: self.head[k]
                                       for c in (0, 1) for k in range(8)})),
            Rule([[self.used]], [dis + squares + self.promo], [],
                 used(dis + squares + self.promo)),
            Rule([], [flat(self.stash)], [],
                 one({self.stash[p][i]: self.square[i] for p in range(13) for i in range(64)})),
        ]
        settle = ctx(settle, IGNORE_MARKS)

        advance = s.ligature({
            (g,) + (self.used,) * n: self.turn[c]
            for block in (self.ok, self.drop) for c, g in enumerate(block) for n in (3, 4)})

        d = s.dispatch
        self.program = [
            self.gate, activate, locate, d(from_to), d(pick_source), locate,
            d(king_hop), d(read_kind), d(stash), d(beacon), geometry, d(narrow),
            d(pins), d(choose), d(side_step), d(en_passant), d(verdict), d(settle),
            advance,
        ]
