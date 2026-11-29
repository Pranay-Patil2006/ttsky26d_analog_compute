#!/usr/bin/env python3
"""Dangling-interconnect check on the full-chip GDS (flattened), met1..met4.

1. Floating pieces: a merged metal polygon that touches no via/contact of either neighbouring layer
   (and, for met4, no pin/stripe) is connected to nothing.
2. Dangling ends: every wire end (the short edge of a long thin piece) must lie within 0.5 um of a via
   or contact cut on that layer; anything else is metal running past its last connection.
usage: stub_check.py [gds]"""
import sys
import klayout.db as db

gds = sys.argv[1] if len(sys.argv) > 1 else "gds/tt_um_ttsky26d_analog_compute.gds"
ly = db.Layout(); ly.read(gds); top = ly.top_cell()
R = lambda a, b: db.Region(top.begin_shapes_rec(ly.layer(a, b)))
li, m1, m2, m3, m4 = R(67, 20), R(68, 20), R(69, 20), R(70, 20), R(71, 20)
mcon, v1, v2, v3, v4 = R(67, 44), R(68, 44), R(69, 44), R(70, 44), R(71, 44)
capm = R(89, 44)
pins4 = R(71, 16)
# cuts touching each layer
cuts = {"met1": mcon + v1, "met2": v1 + v2, "met3": v2 + v3 + capm, "met4": v3 + v4 + pins4}
layers = {"met1": m1, "met2": m2, "met3": m3, "met4": m4}
# the team-name artwork (met4 block letters, intentionally unconnected) is excluded and counted apart
TEXT = db.Region(db.Box(204500, 207500, 264000, 223500))
art = m4.merged().inside(TEXT)
print(f"met4 artwork inside the name box: {art.count()} letter pieces (not connected, by design)")
bad = 0
for name, reg in layers.items():
    m = reg.merged()
    if name == "met4":
        m = m - art
    c = cuts[name]
    floating = m.not_interacting(c)
    # dangling ends: end edges of thin wires (width <= 1 um, length >= 3x width) far from any cut
    near = c.sized(500)
    ends = []
    for poly in m.each():
        pts = list(poly.each_point_hull())
        n = len(pts)
        for k in range(n):
            a, b = pts[k], pts[(k + 1) % n]
            pa, nb = pts[k - 1], pts[(k + 2) % n]
            L = abs(b.x - a.x) + abs(b.y - a.y)
            if not 140 <= L <= 1000:
                continue
            # end cap: both neighbouring edges are long (>= 2x the cap) and run the same way (a U shape)
            l1 = abs(a.x - pa.x) + abs(a.y - pa.y); l2 = abs(nb.x - b.x) + abs(nb.y - b.y)
            d1 = (a.x - pa.x, a.y - pa.y); d2 = (nb.x - b.x, nb.y - b.y)
            if l1 < 2 * L or l2 < 2 * L or d1[0] * d2[0] + d1[1] * d2[1] >= 0:
                continue
            mid = db.Point((a.x + b.x) // 2, (a.y + b.y) // 2)
            probe = db.Region(db.Box(mid.x - 5, mid.y - 5, mid.x + 5, mid.y + 5))
            if (probe & near).is_empty():
                ends.append(mid)
    print(f"{name}: pieces {m.count():5d}  floating {floating.count():3d}  wire ends far from any via {len(ends):4d}")
    for p in list(floating.each())[:5]:
        b = p.bbox(); print(f"   floating at ({b.left/1000:.2f},{b.bottom/1000:.2f})-({b.right/1000:.2f},{b.top/1000:.2f})")
    for q in ends[:5]:
        print(f"   end at ({q.x/1000:.2f},{q.y/1000:.2f})")
    bad += floating.count() + len(ends)
print("TOTAL suspect:", bad)
