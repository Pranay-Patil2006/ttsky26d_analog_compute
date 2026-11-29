#!/usr/bin/env python3
"""tiabias: class-A bias sink for the I->V output stage (I_V_conv XM28, nfet W10 L1 x20, gate MN_TAIL_BIAS).
Keeps >= ~5 uA in the output PMOS XM27 at any signal so its gm (and the TIA phase margin) never collapses.
One interdigitated diffusion, 20 fingers, S/D alternate VGND / iv_vo. Reference for block LVS: ref.spice."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../lib"))
from rowkit import Block
from runmagic import build

um = 1000
b = Block("tiabias")
b.mband("n", [dict(islands=[(["XM28"] * 20, "VGND")], t={"XM28": ("VGND", "iv_vo")}, g="MN_TAIL_BIAS",
                   W=10 * um, L=1 * um)], "VGND")
b.finish(["iv_vo", "MN_TAIL_BIAS", "VGND"], widths={"VGND": 1000}, bus_x="auto")
log = build(b.lay, os.path.join(HERE, "out"), extract=True)
print("\n".join(l for l in log.splitlines() if "DRC_TOTAL" in l or "rror" in l))
