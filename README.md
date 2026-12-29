# chess.ttf

A chess board embedded entirely in a font family. By [@fernandorojo](https://x.com/fernandorojo).

```html
<style>
  @font-face { font-family: "chess.ttf"; src: url(https://cdn.jsdelivr.net/gh/nandorojo/chessfont@master/dist/chess.woff2); }
  .board { font: 400px/1 "chess.ttf"; white-space: nowrap; }
</style>

<div class="board">1. e4 e5 2. Nf3 Nc6 3. Bb5</div>
```

That is a 400px board after 3. Bb5. There is no JavaScript: the position is
worked out by OpenType glyph substitution (GSUB) while the text is being shaped.

- **Font:** `dist/chess.woff2` (59 KB), `dist/chess.ttf`
- **Homepage and playground:** `web/`, a static page. `cd web && python3 -m http.server`

## What it reads

| Text | Meaning |
| --- | --- |
| `1. e4 e5 2. Nf3` | PGN, numbers optional |
| `d4d5c4dxc4` | Spaces are optional too |
| `e2e4`, `e1g1`, `e7e8q` | From and to squares |
| `Nbd2`, `R1e2`, `Qh4e1` | Disambiguation. Pinned pieces are ruled out, as SAN expects |
| `O-O`, `0-0-0`, `exd6`, `e8=N` | Castling, en passant, promotion (a queen by default) |
| `{…}` `(…)` `[…]` `$1` `!?` `+` `#` | Skipped |

Unfinished and illegal moves are ignored. If the side to move cannot make a move
but the other side can, the other side makes it, so `d4e4` puts both of White's
pawns out. The font does not check whether a king moves into check.

Limits: 200 moves a side (`PLIES` in `font/build.py`). Moves past that are ignored.
Each line of text is its own board, so keep a game on one line.

## Styling

- `font-size` is the width of the board. The board is exactly 1em square.
- `font-feature-settings: "ss01"` tints the last move, `"ss02"` puts Black at the bottom.
- Colors are a CPAL palette, so CSS can change them:

```css
@font-palette-values --green {
  font-family: "chess.ttf";
  /* 0 light, 1 dark, 2/3 white fill/line, 4/5 black fill/line, 6 last move */
  override-colors: 0 #eeeed2, 1 #769656;
}
.board { font-palette: --green; }
```

## How it works

The first character is replaced by 64 glyphs, one per square, plus a glyph for
whose turn it is. The rest of the text is boiled down to `HEAD DIS SQUARE`
triples. Then one program runs per half-move:

1. Find the named square and turn it into a beacon that says what wants to land there.
2. Mark every piece that could reach the beacon, with one rule per direction and distance.
3. Drop candidates on the wrong file or rank, then any that are pinned.
4. Move the piece, plus the rook or captured pawn if there is one.
5. Fold the used text into the turn glyph, which brings the next move up against the board.

HarfBuzz refuses fonts whose lookups hold more than 16,384 subtables in total, and
400 copies of that program would hold far more. So the program is stored once,
and each half-move is 19 tiny lookups that call into it. `font/gsub.py` writes those
bytes directly. `font/rules.py` is the program.

## Build and test

```sh
pip install -r requirements.txt
python font/build.py        # writes dist/ and copies the font into web/
python -m pytest -n auto tests
```

The tests shape text with HarfBuzz, read the board back from the glyph ids and
compare it with python-chess, over about 400 random games plus notation cases.

| Engine | Status |
| --- | --- |
| HarfBuzz (Chrome, Firefox) | Tested, on Linux |
| CoreText (Safari, all iOS browsers) | Not tested yet |
