#!/usr/bin/env python3
"""add compensation to the 4 FVF-type input loops of `combined` in a netlist copy and run a 5 ns transient.
usage: core_comp.py TAG base_net.spice base_tr.spice mode(shunt|miller) C_pF [vin]"""
import re, sys, subprocess, numpy as np
tag, net, tr, mode, C = sys.argv[1:6]; vin = sys.argv[6] if len(sys.argv) > 6 else None
s = open(net).read(); m = re.search(r"\.subckt combined .*?\.ends", s, re.S); b = m.group(0)
pairs = [("ix_sq", "net1"), ("iz_sq", "net2"), ("ix_lin", "net3"), ("iz_lin", "net4")]
if mode == "pcap":    # real PMOS gate caps: gate = input node, S/D/well = vdd; C = number of W8 L4 fingers
    add = "".join(f"XCcmp{i} vdd {a} vdd vdd sky130_fd_pr__pfet_01v8 L=4 W=8 nf=1 mult={int(float(C))} m={int(float(C))}\n" for i, (a, n) in enumerate(pairs))
else:
    add = "".join(f"Ccmp{i} {a} {'out' if mode == 'shunt' else n} {C}p\n" for i, (a, n) in enumerate(pairs))
s = s[:m.start()] + b.replace(".ends", add + ".ends") + s[m.end():]
open(f"{tag}_net.spice", "w").write(s)
corner = sys.argv[7] if len(sys.argv) > 7 else None; temp = sys.argv[8] if len(sys.argv) > 8 else None
t = open(tr).read().replace(net.split('/')[-1], f"{tag}_net.spice")
t = re.sub(r"wrdata \S+", f"wrdata {tag}.txt", t)
if vin:
    t = re.sub(r"Vin vin 0 pwl\(0 [\d.]+ 10u [\d.]+ 10.05u [\d.]+\)", f"Vin vin 0 pwl(0 {vin} 10u {vin} 10.05u {float(vin)+0.01})", t)
if corner: t = re.sub(r"(sky130.lib.spice) \w+", r"\1 " + corner, t)
if temp: t = re.sub(r"\.temp \S+", ".temp " + temp, t)
open(f"{tag}.spice", "w").write(t)
subprocess.run(["ngspice", "-b", f"{tag}.spice"], stdout=open(f"{tag}.log", "w"), stderr=subprocess.STDOUT)
d = np.loadtxt(f"{tag}.txt"); tt, v = d[:, 0], d[:, 1]
pp = lambda a, c: round(1e3 * np.ptp(v[(tt >= a) & (tt <= c)]), 2)
print(tag, mode, C, "vin", vin, "pp 8-10us", pp(8e-6, 10e-6), "pp 25-30us", pp(25e-6, 30e-6), "mean", round(v[tt > 25e-6].mean(), 4))
