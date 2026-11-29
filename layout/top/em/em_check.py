#!/usr/bin/env python3
"""Electromigration check of the full-chip GDS against the sky130 tech-LEF current-density limits.

Limits (sky130_fd_sc_hd__nom.tlef, DC average, Tj = 90 C): met1/met2 2.8 mA/um, met3/met4 6.8 mA/um,
mcon 0.36 mA, via 0.29 mA, via2/via3 0.48 mA per cut. Derated to 125 C by 1/3.5 (Black, n = 2, Ea = 0.9 eV:
an assumption; the PDK gives no derating). li1 has no published limit.

Currents: worst case ff / 125 C / 1.98 V / Vin = 0.7 V from the extracted netlist (layout/top/power/em_currents.json).
* Top-level supply routing can carry the full pin current of its net.
* Wiring inside a block carries at most that block's draw from the supply (per-block ammeters).
* Any signal wire carries at most the largest signal-net current (sum of device currents / 2).
Widths: KLayout net extraction of the GDS; the narrowest point of each net on each layer (width_check)."""
import json, sys
import klayout.db as db
ROOT = "/foss/designs/ttsky26d_analog_compute"
GDS = f"{ROOT}/gds/tt_um_ttsky26d_analog_compute.gds"
cur = json.load(open(f"{ROOT}/layout/top/power/em_currents.json"))
DER = 3.5
JW = {"met1": 2.8, "met2": 2.8, "met3": 6.8, "met4": 6.8}          # mA/um at 90 C
JV = {"mcon": 0.36, "via": 0.29, "via2": 0.48, "via3": 0.48}       # mA/cut at 90 C

ly = db.Layout(); ly.read(GDS)
l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, ly.top_cell(), []))
L = {}
for name, (a, b) in {"li": (67, 20), "mcon": (67, 44), "met1": (68, 20), "via": (68, 44), "met2": (69, 20),
                     "via2": (69, 44), "met3": (70, 20), "via3": (70, 44), "met4": (71, 20)}.items():
    L[name] = l2n.make_layer(ly.layer(a, b), name)
for lbl, (a, b) in {"met1": (68, 5), "met2": (69, 5), "met3": (70, 5), "met4": (71, 5)}.items():
    L[lbl + "_lbl"] = l2n.make_text_layer(ly.layer(a, b), lbl + "_lbl")
for m in ("li", "met1", "met2", "met3", "met4"):
    l2n.connect(L[m])
for a, v, b in (("li", "mcon", "met1"), ("met1", "via", "met2"), ("met2", "via2", "met3"), ("met3", "via3", "met4")):
    l2n.connect(L[a], L[v]); l2n.connect(L[v], L[b])
for m in ("met1", "met2", "met3", "met4"):
    l2n.connect(L[m], L[m + "_lbl"])
l2n.extract_netlist()
nl = l2n.netlist(); top = nl.circuit_by_name(ly.top_cell().name)

def min_width(reg):
    """narrowest width of a region in nm (0 if empty), by bisection on width_check"""
    reg = reg.merged()
    if reg.is_empty():
        return 0
    lo, hi = 0, 5000
    while hi - lo > 10:
        mid = (lo + hi) // 2
        if reg.width_check(mid).is_empty():
            lo = mid
        else:
            hi = mid
    return lo

SUP = {"VDPWR": cur["pins_uA"]["vdp"], "VGND": cur["pins_uA"]["vdp"] + cur["pins_uA"]["va"] + cur["pins_uA"]["vc"]
       - cur["pins_uA"]["vg"], "ua[0]": cur["pins_uA"]["va"], "ua[1]": cur["pins_uA"]["vc"], "ua[4]": cur["pins_uA"]["vg"]}
rows, worst = [], []
for name, I in SUP.items():
    net = top.net_by_name(name) or next((n for n in top.each_net() if name in n.name.split(",")), None)
    if net is None:
        print("net not found:", name); continue
    blk = max([v for k, v in cur["block_uA"].items() if k.endswith("|" + name)] or [0])
    for m in ("met3", "met4"):
        top_only = l2n.shapes_of_net(net, L[m], False)      # top-level routing only
        allr = l2n.shapes_of_net(net, L[m], True)
        wt, wa = min_width(top_only), min_width(allr)
        if wt:
            lim = JW[m] * wt / 1000 * 1000 / DER         # uA at 125 C
            rows.append((name, m, "top-level route", I, wt, lim)); worst.append(lim / I)
        if wa and wa < wt or (wa and not wt):
            lim = JW[m] * wa / 1000 * 1000 / DER
            rows.append((name, m, "inside blocks", blk, wa, lim)); worst.append(lim / max(blk, 1e-9))
    for m in ("met1", "met2"):
        wa = min_width(l2n.shapes_of_net(net, L[m], True))
        if wa:
            lim = JW[m] * wa / 1000 * 1000 / DER
            rows.append((name, m, "inside blocks", blk, wa, lim)); worst.append(lim / max(blk, 1e-9))
sig = cur["max_signal_net"][1]; dev = cur["max_device_uA"]
for m, w in (("met1", 140), ("met2", 140), ("met3", 300), ("met4", 300)):
    lim = JW[m] * w / 1000 * 1000 / DER
    rows.append(("any signal net", m, "minimum rule width", max(sig, dev), w, lim)); worst.append(lim / max(sig, dev))
print(f"{'net':16s} {'layer':5s} {'where':20s} {'I_max uA':>9s} {'min w um':>9s} {'limit uA @125C':>15s} {'margin':>7s}")
for n, m, wh, I, w, lim in rows:
    print(f"{n:16s} {m:5s} {wh:20s} {I:9.1f} {w/1000:9.2f} {lim:15.0f} {lim/max(I,1e-9):6.1f}x")
vrows = []
for v in ("mcon", "via", "via2", "via3"):
    lim = JV[v] * 1000 / DER
    vrows.append((v, max(sig, dev), lim))
print("\nsingle via cut, worst current through one cut (largest device / block draw):")
blkmax = max(cur["block_uA"].values())
for v, I, lim in vrows:
    I2 = max(I, blkmax)
    print(f"  {v:5s} worst {I2:6.1f} uA  limit {lim:5.0f} uA @125C  margin {lim/I2:4.1f}x  (most connections have 2+ cuts)")
    worst.append(lim / I2)
print(f"\nRESULT: {'PASS' if min(worst) >= 1 else 'FAIL'}  (smallest margin {min(worst):.2f}x at 125 C; x3.5 more at 90 C)")
json.dump({"rows": rows, "vias": vrows, "min_margin": min(worst)}, open(f"{ROOT}/layout/top/em/em_report.json", "w"), indent=1)
