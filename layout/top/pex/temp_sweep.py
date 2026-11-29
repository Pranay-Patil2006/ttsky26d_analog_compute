#!/usr/bin/env python3
"""Transfer curve + supply currents across temperature (and corner / supply), same testbench as run_sims.py.
Vin 0.1 -> 0.7 V slow ramp, codes a=b=0000 (on), c=1111 (off), ideal pins. Results -> results/temp_sweep.{json,md}"""
import os, re, json, subprocess
from concurrent.futures import ThreadPoolExecutor
import numpy as np
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_sims.py")).read()
exec(src.split("\njobs = []")[0])                      # tb(), run(), DUTS, paths
_tb = tb
def tbv(dut, vdd=1.8, **kw):
    f, tag = _tb(dut, **kw)
    if vdd != 1.8:
        s = open(f).read()
        for n in ("Vdp VDPWR 0", "Va va 0", "Vc vc 0"): s = s.replace(f"{n} 1.8", f"{n} {vdd}")
        open(f, "w").write(s)
    return f, tag
TEMPS = [-40, 0, 27, 85, 125]
jobs, meta = [], {}
def add(dut, corner, temp, vdd=1.8):
    tag = f"T_{dut}_{corner}_{temp}_{vdd}".replace("-", "m")
    jobs.append(tbv(dut, vdd=vdd, corner=corner, temp=temp, tag=tag)); meta[tag] = (dut, corner, temp, vdd)
for c in ("tt", "ss", "ff", "sf", "fs"):
    for t in TEMPS: add("schematic", c, t)
for t in TEMPS: add("pex_rc", "tt", t)
add("pex_rc", "ss", -40); add("pex_rc", "ff", 125)
for t in (-40, 27, 125):
    for v in (1.62, 1.98): add("schematic", "tt", t, v)
with ThreadPoolExecutor(max_workers=20) as ex:
    data = dict(ex.map(run, jobs))
def at(d, vin): return d[np.argmin(abs(d[:, 1] - vin))]
rows = {}
for tag, (dut, c, t, vdd) in meta.items():
    d = data.get(tag)
    if d is None: rows[tag] = None; continue
    vin, vo = d[:, 1], d[:, 2]
    k2, k1, k0 = np.polyfit(vin, vo, 2)
    r = {"dut": dut, "corner": c, "temp": t, "vdd": vdd, "k0": k0, "k1": k1, "k2": k2,
         "fit_rms_mV": 1e3 * np.sqrt(np.mean((np.polyval([k2, k1, k0], vin) - vo) ** 2)),
         "vmax": float(vo.max())}
    for v in (0.1, 0.4, 0.7):
        p = at(d, v); r[f"vout_{v}"] = p[2]
        r[f"ia0_{v}"], r[f"ia1_{v}"], r[f"ia4_{v}"], r[f"idp_{v}"] = -p[3] * 1e6, -p[4] * 1e6, p[5] * 1e6, -p[6] * 1e6
    rows[tag] = r
json.dump(rows, open(f"{RES}/temp_sweep.json", "w"), indent=1, default=float)
print("failed:", [k for k, v in rows.items() if v is None])
hdr = "| netlist | corner | T (°C) | VDD | Vout@0.1 | Vout@0.4 | Vout@0.7 | k0 | k1 | k2 | max Vout | I(ua[1])@0.1/0.7 µA | P(ua[1])@0.7 µW | I(ua[0]) µA | I(VDPWR)@0.7 µA |"
out = [hdr, "|" + "---|" * 15]
for tag, r in rows.items():
    if not r: continue
    out.append(f"| {r['dut']} | {r['corner']} | {r['temp']} | {r['vdd']} | {r['vout_0.1']:.4f} | {r['vout_0.4']:.4f} | {r['vout_0.7']:.4f} | "
               f"{r['k0']:.3f} | {r['k1']:.3f} | {r['k2']:.3f} | {r['vmax']:.3f} | {r['ia1_0.1']:.2f} / {r['ia1_0.7']:.2f} | "
               f"{r['ia1_0.7']*r['vdd']:.1f} | {r['ia0_0.4']:.2f} | {r['idp_0.7']:.1f} |")
open(f"{RES}/temp_sweep.md", "w").write("\n".join(out) + "\n"); print("\n".join(out))
