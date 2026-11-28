#!/usr/bin/env python3
"""Final stability check on the real netlists (no harness edits): xschem schematic or full-chip PEX-RC.
5 ns transient, Vin step of +10 mV at 10 us, 30 us. Reports Vout p-p (detrended) before the step and 20-30 us.
usage: final_tran.py TAG sch|pexrc corner temp vin codes(a,b,c; 1=off) load_pF"""
import os, re, sys, subprocess, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(f"{HERE}/../../..")
tag, kind, corner, temp, vin, codes, load = sys.argv[1:8]; vin = float(vin)
W = f"{HERE}/final"
NET = {"sch": (f"{ROOT}/xschem/netlists/tt_um_ttsky26d_analog_compute.subckt.spice", "tt_um_ttsky26d_analog_compute"),
       "pexrc": (f"{ROOT}/layout/top/pex/tt_um_pex_rc.spice", "pex_flat")}[kind]
txt = open(NET[0]).read().replace("\n+", " ")
ports = re.search(rf"^\.subckt {NET[1]} (.*)$", txt, re.M).group(1).split()
a, b, c = codes.split(",")
bit = lambda s, i: "VDPWR" if s[i] == "1" else "VGND"
nodes = []
for k, p in enumerate(ports):
    q = p.replace("ui[", "ui_in[").replace("uio[", "uio_in[")
    m = re.match(r"(ui_in|uio_in)\[(\d)\]", q)
    if q.startswith("VDPWR"): nodes.append("VDPWR")
    elif q.startswith("VGND"): nodes.append("VGND")
    elif q == "ua[0]": nodes.append("ua0")
    elif q == "ua[1]": nodes.append("ua1")
    elif q == "ua[2]": nodes.append("vout")
    elif q == "ua[3]": nodes.append("vin")
    elif q == "ua[4]": nodes.append("ua4")
    elif q == "ua[5]": nodes.append("vt0")
    elif m and m.group(1) == "ui_in": i = int(m.group(2)); nodes.append(bit(a, i) if i < 4 else bit(b, i - 4))
    elif m and m.group(1) == "uio_in" and int(m.group(2)) < 4: nodes.append(bit(c, int(m.group(2))))
    else: nodes.append(f"nc{k}")
nc = "\n".join(f"Rnc{n[2:]} {n} 0 1G" for n in nodes if n.startswith("nc"))
deck = f"""* {tag}
.lib /foss/pdks/sky130A/libs.tech/combined/sky130.lib.spice {corner}
.include {NET[0]}
.options method=gear reltol=1e-4 rshunt=1e12 gminsteps=0
.temp {temp}
Vdp VDPWR 0 1.8
Vgn VGND 0 0
Va ua0 0 1.8
Vc ua1 0 1.8
Vg ua4 0 0
Vvt0 vt0 0 0.7
Cl vout 0 {load}p
Vin vin 0 pwl(0 {vin} 10u {vin} 10.05u {vin + 0.01})
{nc}
X1 {' '.join(nodes)} {NET[1]}
.control
save v(vout)
tran 5n 30u
wrdata {W}/{tag}.txt v(vout)
.endc
.end
"""
open(f"{W}/{tag}.spice", "w").write(deck)
subprocess.run(["ngspice", "-b", f"{W}/{tag}.spice"], stdout=open(f"{W}/{tag}.log", "w"), stderr=subprocess.STDOUT)
d = np.loadtxt(f"{W}/{tag}.txt"); t, v = d[:, 0], d[:, 1]
def dpp(x, y):
    m = (t >= x) & (t <= y); r = v[m] - np.polyval(np.polyfit(t[m], v[m], 1), t[m]); return round(1e3 * np.ptp(r), 3)
print(f"{tag:26s} {kind:5s} {corner} {temp:>3s} vin {vin} codes {codes} load {load}p | Vout {v[(t>4e-6)&(t<10e-6)].mean():.4f} -> {v[t>25e-6].mean():.4f} V | p-p before step {dpp(4e-6,10e-6)} mV, 20-30us {dpp(20e-6,30e-6)} mV")
