#!/usr/bin/env python3
"""corecap: PMOS gate capacitors that compensate the four FVF-type input loops of the translinear core.
Each core input node (x1_ix_sq, x1_iz_sq, x1_ix_lin, x1_iz_lin) is a high-impedance node (fed by an L=7 PMOS)
inside a local 2-pole loop (cascode XM1 -> node -> foot XM18 -> net1 -> XM1); without a dominant-pole cap it
oscillates (0.4-4.4 MHz, up to 1.6 V p-p internally; layout/top/stab). Gate = node, S/D/n-well = VDPWR:
Vsg ~ 1.0-1.3 V, strong inversion at every code / corner, so the capacitance is voltage-independent.
Per node: NF fingers W=16 L=4 (NF=8 -> 512 um2 of gate, ~4.4 pF). Reference: ref.spice."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../lib"))
from rowkit import Block
from lay import tap_strip
from runmagic import build

um = 1000
NF = int(os.environ.get("NF", "8"))
NODES = ["x1_ix_sq", "x1_iz_sq", "x1_ix_lin", "x1_iz_lin"]
b = Block("corecap")
for i, n in enumerate(NODES):
    dev = f"XC{i}"
    b.mband("p", [dict(islands=[([dev] * NF, "VDPWR")], t={dev: ("VDPWR", "VDPWR")}, g=n, W=16 * um, L=4 * um)],
            "VDPWR")
b.finish(["VDPWR"] + NODES, widths={"VDPWR": 1000}, bus_x="auto")
# one merged n-well for all (VDPWR) bands (nwell.2a), plus an n-tap above the top band (latch-up LU.3:
# every p-diffusion within 15 um of an n-tap), tied to the VDPWR bus.
lay = b.lay
wx1 = min(w[0] for w in b.wells); wx2 = max(w[2] for w in b.wells); wy1 = min(w[1] for w in b.wells)
yc = b.y
tap_strip(lay, "n", wx1 + 400, wx2 - 400, yc)
lay.rect("nwell", wx1, wy1, wx2, yc + 145 + 250)
bx = b.busx["VDPWR"]
lay.rect("metal1", wx2 - 800, yc - 145, bx + 300, yc + 145)
lay.m1_m3(bx, yc)
lay.vwire("metal3", bx, yc - 4000, yc + 300, 1000)
log = build(b.lay, os.path.join(HERE, "out"), extract=True)
print("\n".join(l for l in log.splitlines() if "DRC_TOTAL" in l or "rror" in l))
