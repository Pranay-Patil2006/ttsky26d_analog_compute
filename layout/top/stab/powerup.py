#!/usr/bin/env python3
"""Power-up transient: every node starts at 0 V (uic, no nodeset). Supplies ramp per scenario.
usage: powerup.py TAG sch|pexc corner temp vin codes trise_us order(sim|vdp_first|ua_first|vt0_late) load_pF
Reports final Vout / I(ua0) / I(ua1) / I(VDPWR), steady-state ripple, and worst negative (reverse) supply current."""
import os, re, sys, subprocess, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(f"{HERE}/../../..")
tag, kind, corner, temp, vin, codes, tr, order, load = sys.argv[1:10]; vin = float(vin); tr = float(tr)
W = f"{HERE}/powerup"
NET = {"sch": (f"{ROOT}/xschem/netlists/tt_um_ttsky26d_analog_compute.subckt.spice", "tt_um_ttsky26d_analog_compute"),
       "pexc": (f"{ROOT}/layout/top/pex/tt_um_pex_c.spice", "pex_flat")}[kind]
txt = open(NET[0]).read().replace("\n+", " ")
ports = re.search(rf"^\.subckt {NET[1]} (.*)$", txt, re.M).group(1).split()
a, b, c = codes.split(",")
bit = lambda s, i: "VDPWR" if s[i] == "1" else "VGND"
nodes = []
for k, p in enumerate(ports):
    q = p.replace("ui[", "ui_in[").replace("uio[", "uio_in[")
    m = re.match(r"(ui_in|uio_in)\[(\d)\]", q)
    mp = {"ua[0]": "ua0", "ua[1]": "ua1", "ua[2]": "vout", "ua[3]": "vin", "ua[4]": "ua4", "ua[5]": "vt0"}
    if q.startswith("VDPWR"): nodes.append("VDPWR")
    elif q.startswith("VGND"): nodes.append("VGND")
    elif q in mp: nodes.append(mp[q])
    elif m and m.group(1) == "ui_in": i = int(m.group(2)); nodes.append(bit(a, i) if i < 4 else bit(b, i - 4))
    elif m and m.group(1) == "uio_in" and int(m.group(2)) < 4: nodes.append(bit(c, int(m.group(2))))
    else: nodes.append(f"nc{k}")
nc = "\n".join(f"Rnc{n[2:]} {n} 0 1G" for n in nodes if n.startswith("nc"))
T = tr * 1e-6
def ramp(v, t0): return f"pwl(0 0 {t0} 0 {t0 + T} {v})"
d0 = {"sim": (0, 0, 0), "vdp_first": (0, 2 * T, 0), "ua_first": (2 * T, 0, 0), "vt0_late": (0, 0, 2 * T)}[order]
tstop = max(40e-6, 3 * T + 30e-6)
deck = f"""* {tag}
.lib /foss/pdks/sky130A/libs.tech/combined/sky130.lib.spice {corner}
.include {NET[0]}
.options method=gear reltol=1e-4 rshunt=1e12
.temp {temp}
Vdp VDPWR 0 {ramp(1.8, d0[0] + 1e-9)}
Vgn VGND 0 0
Va ua0 0 {ramp(1.8, d0[1] + 1e-9)}
Vc ua1 0 {ramp(1.8, d0[1] + 1e-9)}
Vg ua4 0 0
Vvt0 vt0 0 {ramp(0.7, d0[2] + 1e-9)}
Vin vin 0 {ramp(vin, d0[2] + 1e-9)}
Cl vout 0 {load}p
{nc}
X1 {' '.join(nodes)} {NET[1]}
.control
save v(vout) i(Vdp) i(Va) i(Vc) i(Vg)
tran 5n {tstop} 0 20n uic
wrdata {W}/{tag}.txt v(vout) i(Vdp) i(Va) i(Vc) i(Vg)
.endc
.end
"""
open(f"{W}/{tag}.spice", "w").write(deck)
subprocess.run(["ngspice", "-b", f"{W}/{tag}.spice"], stdout=open(f"{W}/{tag}.log", "w"), stderr=subprocess.STDOUT)
d = np.loadtxt(f"{W}/{tag}.txt"); t = d[:, 0]; v = d[:, 1]; idp, ia, ic, ig = -d[:, 3], -d[:, 5], -d[:, 7], d[:, 9]
e = t > tstop - 5e-6
pk = lambda x: 1e6 * x.max()
neg = lambda x: 1e6 * min(0, x.min())
r = v[e] - np.polyval(np.polyfit(t[e], v[e], 1), t[e])
print(f"{tag:28s} {kind} {corner} {temp:>3s} vin {vin} codes {codes} tr {tr}us {order:9s} | Vout {v[e].mean():.4f} V pp {1e3*np.ptp(r):.3f} mV | "
      f"I ua0 {1e6*ia[e].mean():.2f} ua1 {1e6*ic[e].mean():.2f} VDP {1e6*idp[e].mean():.2f} ua4 {1e6*ig[e].mean():.2f} uA | "
      f"peak ua0 {pk(ia):.1f} ua1 {pk(ic):.1f} VDP {pk(idp):.1f} | min(rev) ua0 {neg(ia):.2f} ua1 {neg(ic):.2f} VDP {neg(idp):.2f} uA")
