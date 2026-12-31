<a href="https://chessboardfont.com">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme-dark.png" />
    <img src=".github/readme-light.png" alt="chess.ttf" width="2400" height="960" />
  </picture>
</a>

A full chess game embedded in a font.

```html
<div class="board">e4 e5 Nf3 Nc6 Bb5</div>

<style>
  @font-face {
    font-family: "chess.ttf";
    src: url(https://chessboardfont.com/chess.ttf);
  }
  .board {
    font: 400px/1 "chess.ttf"; /* the board is 400px wide */
    white-space: nowrap;
  }
</style>
```

## Playground & Download

- [Playground](https://chessboardfont.com)
- [Open in JSFiddle](https://chessboardfont.com/fiddle.html)
- [Download the font](https://chessboardfont.com/chess.zip)

## Highlights

- No JavaScript
- Paste a full PGN game
- Castling, en passant & promotion
- Custom colors with CSS
- Highlight the last move
- Flip the board
- 59 KB (`woff2`)

## Usage

Each line of text is its own board, so keep your game on one line.

### Colors

```css
@font-palette-values --green {
  font-family: "chess.ttf";
  override-colors:
    0 #eeeed2, /* light squares */
    1 #769656, /* dark squares */
    2 #ffffff, /* white pieces */
    3 #15171c, /* white outline */
    4 #15171c, /* black pieces */
    5 #f3eee3, /* black outline */
    6 #ffc83da6; /* last move */
}

.board {
  font-palette: --green;
}
```

You only need to list the colors you want to change.

### Highlight the last move

```css
.board {
  font-feature-settings: "ss01";
}
```

### Flip the board

```css
.board {
  font-feature-settings: "ss02";
}
```

To use both, set `"ss01", "ss02"`.

## Supported formats

```
e4 e5 Nf3           PGN
1. e4 e5 2. Nf3     numbers are fine too
d4d5c4dxc4          no spaces
e2e4 e7e5           from and to squares
Nbd2, R1e2          when two pieces can get there
O-O, O-O-O          castling
e8=N                promotion (defaults to a queen)
```

Comments and variations are skipped. So are moves that neither side can play.

If the side to move can't play a move but the other side can, the other side plays
it. So `d4e4` moves two white pawns.

It doesn't check if a king is moving into check, and it stops after 200 moves per
side.

## How it works

Fonts can swap what you type for a different shape. Coding fonts do it to turn `=>`
into an arrow. `chess.ttf` does it to turn your moves into a chessboard: the first
character becomes the 64 squares, and each move swaps the squares that changed.

The chess rules are in [`font/rules.py`](font/rules.py), and the pieces are in
[`font/pieces.py`](font/pieces.py).

## TODO

- [x] Chrome
- [x] Firefox
- [ ] Test Safari & iOS

## Contribute

```sh
pip install -r requirements.txt
python font/build.py # do this again whenever you change the font
python -m pytest -n auto tests
```

To run the site:

```sh
cd web
python3 -m http.server
```

## Thanks

Inspired by [Geist Mono Highlight](https://x.com/shuding/status/2135014212271550877)
by [Shu Ding](https://x.com/shuding).
