#!/usr/bin/env python3
"""core compensation variants on the ss/85C/vin=0.1 worst case (kick at 10 us), 45 us transient.
usage: core_var.py TAG base_net base_tr 'spec' [corner temp vin]
spec items (comma separated): pcap:N (PMOS W8L4 xN on ix/iz to vdd), pcapy:N (same on iy_sq/iy_lin),
  mill:C (ideal pF ix->net1 etc), mim:W (MIM WxW um ix->net1 etc), rmill:R (ohm in series with Miller)"""
import re, sys, subprocess, numpy as np
tag, net, tr, spec = sys.argv[1:5]; corner, temp, vin = (sys.argv[5:8] + [None] * 3)[:3] if len(sys.argv) > 5 else ("ss", "85", "0.1")
s = open(net).read(); m = re.search(r"\.subckt combined .*?\.ends", s, re.S); b = m.group(0)
pairs = [("ix_sq", "net1"), ("iz_sq", "net2"), ("ix_lin", "net3"), ("iz_lin", "net4")]
add = ""
for it in [x for x in spec.split(",") if x]:
    k, v = it.split(":")
    for i, (a, n) in enumerate(pairs):
        if k == "pcap": add += f"XCp{i} vdd {a} vdd vdd sky130_fd_pr__pfet_01v8 L=4 W=8 nf=1 mult={v} m={v}\n"
        if k == "mill": add += f"Cm{i} {a} {('rm%d' % i) if 'rmill' in spec else n} {v}p\n"
        if k == "mim": add += f"XCm{i} {a} {('rm%d' % i) if 'rmill' in spec else n} sky130_fd_pr__cap_mim_m3_1 W={v} L={v} MF=1\n"
        if k == "rmill": add += f"Rm{i} rm{i} {n} {v}\n"
    if k == "pcapy":
        for i, a in enumerate(("iy_sq", "iy_lin")):
            add += f"XCy{i} vdd {a} vdd vdd sky130_fd_pr__pfet_01v8 L=4 W=8 nf=1 mult={v} m={v}\n"
s = s[:m.start()] + b.replace(".ends", add + ".ends") + s[m.end():]
for it in [x for x in spec.split(",") if x.startswith("tcap:")]:   # top-level PMOS caps on the input nets, S/D/W = VDPWR
    n_ = it.split(":")[1]; mt = re.search(r"\.subckt tt_um_ttsky26d_analog_compute .*?\.ends", s, re.S); tb = mt.group(0)
    tadd = "".join(f"XCt{i} VDPWR {a} VDPWR VDPWR sky130_fd_pr__pfet_01v8 L=4 W=8 nf=1 mult={n_} m={n_}\n" for i, a in enumerate(("x1_ix_sq", "x1_iz_sq", "x1_ix_lin", "x1_iz_lin")))
    s = s[:mt.start()] + tb.replace(".ends", tadd + ".ends", 1) + s[mt.end():]
open(f"{tag}_net.spice", "w").write(s)
t = open(tr).read().replace(net.split('/')[-1], f"{tag}_net.spice")
t = re.sub(r"wrdata \S+.*", f"wrdata {tag}.txt v(vout) v(x1.x1_ix_sq) v(x1.x1_ix_lin) v(x1.x1_iz_sq)", t)
t = re.sub(r"tran \S+ \S+", "tran 5n 45u", t)
t = re.sub(r"Vin vin 0 pwl\(0 [\d.]+ 10u [\d.]+ 10.05u [\d.]+\)", f"Vin vin 0 pwl(0 {vin} 10u {vin} 10.05u {float(vin)+0.01})", t)
t = re.sub(r"(sky130.lib.spice) \w+", r"\1 " + corner, t); t = re.sub(r"\.temp \S+", ".temp " + temp, t)
open(f"{tag}.spice", "w").write(t)
subprocess.run(["ngspice", "-b", f"{tag}.spice"], stdout=open(f"{tag}.log", "w"), stderr=subprocess.STDOUT)
d = np.loadtxt(f"{tag}.txt"); tt = d[:, 0]
def dpp(col, a, c):
    mm = (tt >= a) & (tt <= c); v = d[mm, col]; p = np.polyfit(tt[mm], v, 1); return round(1e3 * np.ptp(v - np.polyval(p, tt[mm])), 2)
print(f"{tag:22s} {corner} {temp} vin {vin} | pre-kick ix_sq {dpp(3,5e-6,10e-6)} | 30-45us: vout {dpp(1,30e-6,45e-6)} ix_sq {dpp(3,30e-6,45e-6)} ix_lin {dpp(5,30e-6,45e-6)} iz_sq {dpp(7,30e-6,45e-6)} mV | vout {d[tt>40e-6,1].mean():.4f}")
