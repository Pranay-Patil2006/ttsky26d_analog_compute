#!/usr/bin/env python3
"""Single-cut via audit on the full-chip GDS (flattened).
A 'connection' = one connected piece of (lower layer AND upper layer); it is redundant if >= 2 cuts land in it.
usage: via_audit.py [gds] [report_prefix]"""
import sys, collections
import klayout.db as db
gds = sys.argv[1] if len(sys.argv) > 1 else "../../../gds/tt_um_ttsky26d_analog_compute.gds"
ly = db.Layout(); ly.read(gds); top = ly.top_cell()
R = lambda a, b: db.Region(top.begin_shapes_rec(ly.layer(a, b))).merged()
poly, diff, tap, li, m1, m2, m3, m4 = R(66, 20), R(65, 20), R(65, 44), R(67, 20), R(68, 20), R(69, 20), R(70, 20), R(71, 20)
cuts = {"licon": ((66, 44), [poly, diff | tap], li), "mcon": ((67, 44), [li], m1), "via": ((68, 44), [m1], m2),
        "via2": ((69, 44), [m2], m3), "via3": ((70, 44), [m3], m4)}
res = {}
for name, ((a, b), lows, up) in cuts.items():
    c = db.Region(top.begin_shapes_rec(ly.layer(a, b)))   # unmerged: one polygon per cut
    c_m = c.merged()                                         # (magic writes arrays as separate squares)
    singles, total, conns = [], 0, 0
    for low in lows:
        ov = (low & up).merged()
        cc = c_m & low
        cnt = collections.Counter()
        cutlist = list(cc.each())
        # count cuts per overlap piece
        for poly_ in ov.each():
            pr = db.Region(poly_)
            n = cc.interacting(pr).count()
            if n == 0: continue
            conns += 1; total += n
            if n == 1: singles.append(pr.bbox())
    res[name] = (conns, total, singles)
    print(f"{name:6s} connections {conns:6d}  cuts {total:6d}  single-cut connections {len(singles):6d}")
with open("single_cuts.txt", "w") as f:
    for n, (_, _, s) in res.items():
        for b in s: f.write(f"{n} {b.left/1000:.3f} {b.bottom/1000:.3f} {b.right/1000:.3f} {b.top/1000:.3f}\n")
