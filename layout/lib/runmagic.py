"""Run magic in batch on a generated Layout: paint, save, DRC report, extract."""
import os
import subprocess

PDK_ROOT = os.environ.get("PDK_ROOT", "/foss/pdks")
RC = f"{PDK_ROOT}/sky130A/libs.tech/magic/sky130A.magicrc"


def run_tcl(script, cwd, log="magic.log", timeout=900):
    path = os.path.join(cwd, "_run.tcl")
    with open(path, "w") as f:
        f.write(script)
    env = dict(os.environ, PDK_ROOT=PDK_ROOT, PDK="sky130A")
    with open(os.path.join(cwd, log), "w") as lf:
        subprocess.run(["magic", "-dnull", "-noconsole", "-rcfile", RC, path],
                       cwd=cwd, stdout=lf, stderr=subprocess.STDOUT,
                       stdin=subprocess.DEVNULL, env=env, timeout=timeout)
    return open(os.path.join(cwd, log)).read()


DRC_DUMP = r"""
proc drc_dump {fname} {
    set fo [open $fname w]
    select top cell
    drc check
    drc catchup
    set tot 0
    foreach {why boxes} [drc listall why] {
        foreach b $boxes {
            set coords {}
            foreach c $b { lappend coords [expr {$c * 0.005}] }
            puts $fo "$why | $coords"
            incr tot
        }
    }
    close $fo
    puts "DRC_TOTAL $tot"
}
"""


def build(lay, cwd, extract=True, gds=True, drc=True, extra=""):
    """Paint + DRC + GDS + extract.  Unless VIADOUBLE=0, single-cut vias are doubled first
    (lib/viadouble.py); any addition that magic DRC flags is dropped and the cell rebuilt."""
    if os.environ.get("VIADOUBLE", "1") == "0" or not drc:
        return _build(lay, cwd, extract, gds, drc, extra)
    import copy, re
    import viadouble
    base = copy.deepcopy(dict(lay.shapes))
    reject = set()
    for it in range(6):
        lay.shapes.clear(); lay.shapes.update(copy.deepcopy(base))
        import klayout.db as kdb
        bx = kdb.Box(*lay.bbox()).enlarged(-600, -600)
        av = kdb.Region()
        for (_n, _l, x1, y1, x2, y2, port) in lay.labels:
            if port is not None:
                av.insert(kdb.Box(x1, y1, x2, y2).enlarged(1500, 1500))
        st = viadouble.double(lay.shapes, reject, keepout=bx, avoid=av)
        added = lay.shapes.pop("_added")
        out = _build(lay, cwd, extract, gds, drc, extra)
        errs = []
        for l in open(os.path.join(cwd, lay.name + ".drc")):
            why, xy = l.split("|", 1)
            errs.append((why, tuple(float(t) * 1000 for t in xy.split())))
        bad = viadouble.blame(errs, added)
        msg = " ".join(f"{k} {v[1]}/{v[0]}" for k, v in st.items())
        print(f"[viadouble] {lay.name} pass {it}: doubled {msg}; DRC {len(errs)}; dropping {len(bad)}")
        with open(os.path.join(cwd, "viadouble.log"), "a" if it else "w") as f:
            f.write(f"pass {it}: single->doubled {msg}; DRC {len(errs)}; dropped {len(bad)}\n")
        if not bad:
            return out
        reject |= bad
    return out


def _build(lay, cwd, extract=True, gds=True, drc=True, extra=""):
    os.makedirs(cwd, exist_ok=True)
    for ext in (".mag", ".ext", ".drc", ".gds", ".lvs.spice"):
        p = os.path.join(cwd, lay.name + ext)
        if os.path.exists(p):
            os.remove(p)
    s = DRC_DUMP + lay.tcl()
    s += f"save {lay.name}\n"
    if drc:
        s += f"drc euclidean on\ndrc style drc(full)\ndrc_dump {lay.name}.drc\n"
    if gds:
        s += f"gds write {lay.name}.gds\n"
    if extract:
        s += ("select top cell\nextract all\next2spice lvs\n"
              f"ext2spice -o {lay.name}.lvs.spice\n")
    s += extra
    s += "quit -noprompt\n"
    return run_tcl(s, cwd)
