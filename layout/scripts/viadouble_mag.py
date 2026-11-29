#!/usr/bin/env python3
"""Apply lib/viadouble.py to a flat magic .mag (e.g. the OTA IP).  Original kept as <file>.orig.
Iterates: add vias -> magic DRC -> drop additions near DRC errors."""
import os, re, sys, subprocess, copy
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../lib"))
import viadouble
src = sys.argv[1]; orig = src + ".orig"
cell = os.path.basename(src)[:-4]; cwd = os.path.dirname(os.path.abspath(src))
text = open(orig).read()
shapes, cur = {}, None
for l in text.splitlines():
    m = re.match(r"<< (\S+) >>", l)
    if m: cur = m.group(1); continue
    if cur and l.startswith("rect "):
        x1, y1, x2, y2 = (int(v) * 5 for v in l.split()[1:5])
        shapes.setdefault(cur, []).append((x1, y1, x2, y2))
RC = "/foss/pdks/sky130A/libs.tech/magic/sky130A.magicrc"
reject = set()
for it in range(6):
    sh = copy.deepcopy(shapes)
    import klayout.db as kdb
    allb = kdb.Region()
    for k, v in shapes.items():
        if k not in ("checkpaint",):
            for b in v: allb.insert(kdb.Box(*b))
    av = kdb.Region()
    tl = text.splitlines()
    for k, l in enumerate(tl):                        # port labels: flabel ... followed by a 'port' line
        f = l.split()
        if f and f[0] in ("flabel", "rlabel") and k + 1 < len(tl) and tl[k + 1].startswith("port"):
            nums = [t for t in f[2:] if re.fullmatch(r"-?\d+", t)][:4]
            if len(nums) == 4:
                av.insert(kdb.Box(*(int(v) * 5 for v in nums)).enlarged(1500, 1500))
    st = viadouble.double(sh, reject, keepout=allb.bbox().enlarged(-600, -600), avoid=av)
    added = sh.pop("_added")
    # write: original text + one paint script for the additions
    open(src, "w").write(text)
    tcl = [f"load {cell}", "snap internal", "tech unlock *"]
    for via, c, geo in added:
        for layer, (x1, y1, x2, y2) in sorted(geo, key=lambda g: viadouble.VIAS.get(g[0]) is not None):
            tcl += [f"box {x1/1000:.3f}um {y1/1000:.3f}um {x2/1000:.3f}um {y2/1000:.3f}um", f"paint {layer}"]
    tcl += [f"save {cell}", "select top cell", "drc euclidean on", "drc style drc(full)", "drc check", "drc catchup",
            "set fo [open _vd.drc w]",
            "foreach {why boxes} [drc listall why] { foreach b $boxes { set c {}; foreach v $b { lappend c [expr {$v*5}] }; puts $fo \"$why | $c\" } }",
            "close $fo", "quit -noprompt"]
    open(f"{cwd}/_vd.tcl", "w").write("\n".join(tcl) + "\n")
    subprocess.run(["magic", "-dnull", "-noconsole", "-rcfile", RC, "_vd.tcl"], cwd=cwd,
                   stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    errs = [(l.split("|")[0], tuple(float(t) for t in l.split("|")[1].split())) for l in open(f"{cwd}/_vd.drc")]
    bad = viadouble.blame(errs, added)
    print(f"pass {it}: " + " ".join(f"{k} {v[1]}/{v[0]}" for k, v in st.items()) + f"; DRC {len(errs)}; dropping {len(bad)}")
    if not bad:
        print("unattributed DRC errors:", len(errs)); break
    reject |= bad
