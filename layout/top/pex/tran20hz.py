#!/usr/bin/env python3
"""20 Hz transient check (large and small signal) against the static transfer curve.
Testbench = run_sims.tb (codes a=b=0000, c=1111, vt0 0.7 V, ideal pins) with 10 pF on Vout.
  ramp : Vin 0.1 -> 0.7 V in 1 ms (quasi-static reference curve, same corner/temperature)
  sine : Vin = 0.4 + A*sin(2*pi*20*t), A = 0.3 V (full scale) or 0.01 V (small signal), 4 periods
Reports: worst |Vout_sine - Vout_static(Vin)| over the last 2 periods, gain at 20 Hz (small signal),
and the spectral content of Vout above 1 kHz (oscillation check).
usage: tran20hz.py [dut ...]   (dut = schematic | pex_rc | pex_c)"""
import os, re, sys, json, subprocess
from concurrent.futures import ThreadPoolExecutor
import numpy as np
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_sims.py")).read()
exec(src.split("\njobs = []")[0])
duts = sys.argv[1:] or ["schematic"]
CASES = [("tt", 27), ("ss", 27), ("ff", 27), ("sf", 27), ("fs", 27), ("ss", -40), ("ff", 125)]

def deck(dut, corner, temp, kind, amp=0.3):
    tag = f"t20_{dut}_{corner}_{temp}_{kind}".replace("-", "m")
    f, _ = tb(dut, corner=corner, temp=temp, tag=tag)
    s = open(f).read()
    if kind == "ramp":
        vin, stop, step = "pwl(0 0.1 50u 0.1 1.05m 0.7)", "1.05m", "2u"
    else:
        vin, stop, step = f"sin(0.4 {amp} 20 0 0 0)", "200m", "20u"
    s = re.sub(r"^Vin vin 0 .*$", f"Vin vin 0 {vin}", s, flags=re.M)
    s = s.replace("Vvt0 vt0 0 0.7", "Vvt0 vt0 0 0.7\nCload vout 0 10p")
    s = re.sub(r"^tran .*$", f"tran {step} {stop} 0 {step}", s, flags=re.M)
    open(f, "w").write(s)
    return f, tag

jobs = []
for dut in duts:
    for c, t in CASES:
        jobs += [deck(dut, c, t, "ramp"), deck(dut, c, t, "sine")]
    jobs.append(deck(dut, "tt", 27, "small", amp=0.01))
with ThreadPoolExecutor(max_workers=16) as ex:
    data = dict(ex.map(run, jobs))

def hf(t, v):
    """rms of Vout content above 1 kHz (resampled uniformly)"""
    tu = np.linspace(t[0], t[-1], 2 ** 16); vu = np.interp(tu, t, v)
    sp = np.fft.rfft((vu - vu.mean()) * np.hanning(len(vu))); fr = np.fft.rfftfreq(len(vu), tu[1] - tu[0])
    return float(np.sqrt(np.sum(np.abs(sp[fr > 1e3]) ** 2) / np.sum(np.abs(sp) ** 2 + 1e-30)))

rows = []
for dut in duts:
    for c, t, kind in [(c, t, "sine") for c, t in CASES] + [("tt", 27, "small")]:
        r = data.get(f"t20_{dut}_{c}_{t}_ramp".replace("-", "m"))
        d = data.get(f"t20_{dut}_{c}_{t}_{kind}".replace("-", "m"))
        if d is None or r is None:
            rows.append((dut, c, t, kind, None)); continue
        o = np.argsort(r[:, 1]); vs, vo_s = r[o, 1], r[o, 2]
        tt_, vin, vo = d[:, 0], d[:, 1], d[:, 2]
        m = tt_ >= 0.1                                   # last 2 periods
        err = vo[m] - np.interp(vin[m], vs, vo_s)
        res = {"err_max_mV": 1e3 * float(np.max(np.abs(err))), "vout_min": float(vo[m].min()),
               "vout_max": float(vo[m].max()), "hf_fraction": hf(tt_[m], vo[m])}
        if kind == "small":
            res["gain_20Hz"] = float(np.ptp(vo[m]) / np.ptp(vin[m]))
            res["gain_static"] = float(np.interp(0.41, vs, vo_s) - np.interp(0.39, vs, vo_s)) / 0.02
        rows.append((dut, c, t, kind, res))
json.dump([list(r) for r in rows], open(f"{RES}/tran20hz.json", "w"), indent=1)
for r in rows:
    print(r[:4], {k: round(v, 4) for k, v in r[4].items()} if r[4] else "FAILED")
