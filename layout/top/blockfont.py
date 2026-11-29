"""5x7 block capitals for layout text. No two pixels touch only at a corner (met width/notch rules)."""
GLYPHS = {
    "M": ["XXXXX", "X.X.X", "X.X.X", "X.X.X", "X...X", "X...X", "X...X"],
    "A": ["XXXXX", "X...X", "X...X", "XXXXX", "X...X", "X...X", "X...X"],
    "D": ["XXXX.", "X..XX", "X...X", "X...X", "X...X", "X..XX", "XXXX."],
    "H": ["X...X", "X...X", "X...X", "XXXXX", "X...X", "X...X", "X...X"],
    "V": ["X...X", "X...X", "X...X", "X...X", "X...X", "XX.XX", ".XXX."],
    "I": ["XXXXX", "..X..", "..X..", "..X..", "..X..", "..X..", "XXXXX"],
    "T": ["XXXXX", "..X..", "..X..", "..X..", "..X..", "..X..", "..X.."],
    "Y": ["X...X", "X...X", "XXXXX", "..X..", "..X..", "..X..", "..X.."],
    "P": ["XXXXX", "X...X", "X...X", "XXXXX", "X....", "X....", "X...."],
    "R": ["XXXXX", "X...X", "X...X", "XXXXX", "X.XX.", "X..XX", "X...X"],
    "N": ["X...X", "XX..X", "XXX.X", "X.XXX", "X..XX", "X...X", "X...X"],
    "L": ["X....", "X....", "X....", "X....", "X....", "X....", "XXXXX"],
    "C": ["XXXXX", "X....", "X....", "X....", "X....", "X....", "XXXXX"],
    "S": ["XXXXX", "X....", "X....", "XXXXX", "....X", "....X", "XXXXX"],
    " ": ["....."] * 7,
}


def check():
    for ch, g in GLYPHS.items():
        for r in range(7):
            for c in range(5):
                if g[r][c] != "X":
                    continue
                for dr, dc in ((1, 1), (1, -1)):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < 7 and 0 <= cc < 5 and g[rr][cc] == "X" and g[r][cc] != "X" and g[rr][c] != "X":
                        raise ValueError(f"corner-only contact in {ch} at {r},{c}")


def text_boxes(lines, x0, y0, px, gap_px=1, line_gap_px=3):
    """lines top to bottom; (x0, y0) = top-left corner in um. Returns merged per-row rectangles."""
    check()
    out = []
    for li, line in enumerate(lines):
        top = y0 - li * (7 + line_gap_px) * px
        for ci, ch in enumerate(line):
            gx0 = x0 + ci * (5 + gap_px) * px
            g = GLYPHS[ch]
            for r in range(7):
                c = 0
                while c < 5:
                    if g[r][c] == "X":
                        c2 = c
                        while c2 + 1 < 5 and g[r][c2 + 1] == "X":
                            c2 += 1
                        out.append((gx0 + c * px, top - (r + 1) * px, gx0 + (c2 + 1) * px, top - r * px))
                        c = c2 + 1
                    else:
                        c += 1
    return out


def size(lines, px, gap_px=1, line_gap_px=3):
    w = max(len(l) for l in lines) * (5 + gap_px) * px - gap_px * px
    h = len(lines) * 7 * px + (len(lines) - 1) * line_gap_px * px
    return w, h
