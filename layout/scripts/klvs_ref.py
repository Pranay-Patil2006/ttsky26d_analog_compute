#!/usr/bin/env python3
"""Reference netlist for KLayout LVS (PDK sky130.lvs): same circuit as the netgen reference
(layout/top/lvs/ref.spice). Only syntax is adapted: xschem writes W/L/PD/PS in um and AD/AS in um^2
as bare numbers (ngspice sky130 models use scale=1e-6); KLayout's SPICE reader is SI, so explicit
unit suffixes are added (u for lengths, p for areas). Values are unchanged."""
import sys, re
src, dst = sys.argv[1:3]
U = {"w": "u", "l": "u", "pd": "u", "ps": "u", "ad": "p", "as": "p"}
def fix(m):
    k, v = m.group(1), m.group(2)
    return f"{k}={v}{U[k.lower()]}"
out = []
for l in open(src).read().replace("\n+", " ").splitlines():
    m = re.match(r"^(X\S+) (\S+) (\S+) sky130_fd_pr__cap_mim_m3_1 W=([0-9.]+) L=([0-9.]+)(?: MF=(\d+))?", l)
    if m:   # deck device = sky130_fd_pr__model__cap_mim (terminals: met3 bottom plate, capm top plate),
            # sized by area / perimeter (the deck compares A and P, not C); xschem symbol order is
            # (top, bottom) -> swapped. Written as a C element, as the deck's reader expects for capacitors.
        w, h = float(m.group(4)), float(m.group(5))
        l = f"C{m.group(1)[1:]} {m.group(3)} {m.group(2)} sky130_fd_pr__model__cap_mim A={w*h:g}p P={2*(w+h):g}u"
    elif l[:1].upper() == "X" and "sky130_fd_pr__" in l:
        l = re.sub(r"\b(W|L|w|l|pd|ps|ad|as|PD|PS|AD|AS)=([-+0-9.eE]+)(?=\s|$)", fix, l)
    out.append(l)
open(dst, "w").write("\n".join(out) + "\n")
