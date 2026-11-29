#!/usr/bin/env python3
"""Top-level placement + routing for tt_um_ttsky26d_analog_compute.

* places every block (lower-left of its GDS bbox at the floorplan target),
* reads each block's port labels from its .mag,
* routes every top-level net on a 1 um grid with two layers: met3 (blocked over blocks, because
  blocks use met3 internally) and met4 (free over blocks; blocked by power stripes, MIM top plates,
  the TT pins of other nets),
* writes build_top_routed.tcl for magic (run from mag/).

Wires are 0.4 um on a 1.0 um pitch, so any two different nets on adjacent grid nodes are >= 0.6 um
apart (met3/met4 min space 0.3). Layer changes are via3 (0.32 cut-size drawn, 0.38 pads).
"""
import os, re, sys, json, heapq, itertools
import gdstk

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
DIE_W, DIE_H = 334.88, 225.76
G = 1.0                                    # grid pitch (um)
NX, NY = int(DIE_W // G), int(DIE_H // G)
WIRE = 0.4

OTA_DIR = f"{ROOT}/xschem/ip/rail_to_rail_ota/layout"
CELLS = {   # cell -> (mag path, gds path)
    "combined": (f"{ROOT}/layout/blocks/combined/out/combined.mag", f"{ROOT}/layout/blocks/combined/out/combined.gds"),
    "idac_universal": (f"{ROOT}/layout/blocks/idac_universal/out/idac_universal.mag",
                       f"{ROOT}/layout/blocks/idac_universal/out/idac_universal.gds"),
    "aux": (f"{ROOT}/layout/blocks/aux/out/aux.mag", f"{ROOT}/layout/blocks/aux/out/aux.gds"),
    "passives": (f"{ROOT}/layout/blocks/passives/out/passives.mag", f"{ROOT}/layout/blocks/passives/out/passives.gds"),
    "tiabias": (f"{ROOT}/layout/blocks/tiabias/out/tiabias.mag", f"{ROOT}/layout/blocks/tiabias/out/tiabias.gds"),
    "corecap": (f"{ROOT}/layout/blocks/corecap/out/corecap.mag", f"{ROOT}/layout/blocks/corecap/out/corecap.gds"),
    "Rail_to_Rail_IP_OP_OTA_with_Intrenal_Bias": (f"{OTA_DIR}/mag/Rail_to_Rail_IP_OP_OTA_with_Intrenal_Bias.mag",
                                                  f"{OTA_DIR}/gds/Rail_to_Rail_IP_OP_OTA_with_Intrenal_Bias.gds"),
}
OTA = "Rail_to_Rail_IP_OP_OTA_with_Intrenal_Bias"
# instance -> (cell, lower-left target um, {cell pin: top net})
PLACE = {
    "x_core": ("combined", (8.0, 3.0), dict(
        vdd_comp="ua[1]", vdd="ua[1]", out="ua[4]", vt0="ua[5]", GND="VGND", iz_lin="x1_iz_lin",
        iz_sq="x1_iz_sq", iy_sq="x1_iy_sq", ix_sq="x1_ix_sq", ix_lin="x1_ix_lin", iy_lin="x1_iy_lin",
        const_curr="x1_const_curr", i_v_out="x1_i_v_out")),
    "x_idac_c": ("idac_universal", (19.0, 155.0), dict(VDD="ua[0]", GND="VGND", Vbranch="Vbranch3",
        out="x1_const_curr", b0="uio_in[0]", b1="uio_in[1]", b2="uio_in[2]", b3="uio_in[3]")),
    "x_idac_b": ("idac_universal", (87.5, 155.0), dict(VDD="ua[0]", GND="VGND", Vbranch="Vbranch1",
        out="x1_iy_sq", b0="ui_in[4]", b1="ui_in[5]", b2="ui_in[6]", b3="ui_in[7]")),
    "x_idac_a": ("idac_universal", (156.0, 155.0), dict(VDD="ua[0]", GND="VGND", Vbranch="Vbranch2",
        out="x1_ix_lin", b0="ui_in[0]", b1="ui_in[1]", b2="ui_in[2]", b3="ui_in[3]")),
    "x_aux": ("aux", (271.0, 155.0), {n: n for n in (
        "VDPWR VGND MN_TAIL_BIAS Vbranch1 Vbranch2 Vbranch3 x1_iy_lin x1_ix_lin x1_iy_sq x1_ix_sq "
        "x1_iz_sq x1_iz_lin vi_vmir vi_net1 vi_net2").split()}),
    "x_ota_vi": (OTA, (192.0, 3.0), dict(VDD="VDPWR", EN="VDPWR", VINN="vi_net2", VOUT="vi_net1",
        VINP="ua[3]", MN_TAIL_BIAS="MN_TAIL_BIAS", GNDA="VGND")),
    "x_ota_iv": (OTA, (192.0, 56.0), dict(VDD="VDPWR", EN="VDPWR", VINN="MN_TAIL_BIAS", VOUT="iv_net1",
        VINP="x1_i_v_out", MN_TAIL_BIAS="MN_TAIL_BIAS", GNDA="VGND")),
    "x_pas": ("passives", (192.0, 109.5), dict(vi_vmir="vi_vmir", vi_net1="vi_net1", VGND="VGND",
        vi_net2="vi_net2", x1_i_v_out="x1_i_v_out", VDPWR="VDPWR", ua2="ua[2]", iv_net1="iv_net1",
        iv_vo="iv_vo", iv_cz="iv_cz")),
    "x_tib": ("tiabias", (284.0, 3.0), dict(iv_vo="iv_vo", MN_TAIL_BIAS="MN_TAIL_BIAS", VGND="VGND")),
    "x_ccap": ("corecap", (284.0, 19.5), {n: n for n in ("VDPWR x1_ix_sq x1_iz_sq x1_ix_lin x1_iz_lin").split()}),
}
# TT pins (template): analog pins on the bottom (met4 stubs drawn to y=5), digital pins on top
UA_X = [152.26, 132.94, 113.62, 94.30, 74.98, 55.66]
DIG_X = {f"ui_in[{i}]": 138.46 - 2.76 * i for i in range(8)}
DIG_X.update({f"uio_in[{i}]": 116.38 - 2.76 * i for i in range(8)})
# unused digital outputs (uo_out, uio_out, uio_oe): tied to VGND in silicon (TT: drive unused outputs low)
TIE_LOW = {f"uo_out[{i}]": 94.30 - 2.76 * i for i in range(8)}
TIE_LOW.update({f"uio_out[{i}]": 72.22 - 2.76 * i for i in range(8)})
TIE_LOW.update({f"uio_oe[{i}]": 50.14 - 2.76 * i for i in range(8)})
STRIPES = [("VDPWR", 1.0), ("VGND", 4.0), ("VDPWR", 265.0), ("VGND", 268.5)]   # x of 2-um met4 stripes


def mag_ports(path):
    """port labels of a .mag: list of (name, layer, cx, cy) in um (5 nm units)"""
    out, lines = [], open(path).read().splitlines()
    for i, l in enumerate(lines):
        if l.startswith("flabel") and i + 1 < len(lines) and lines[i + 1].startswith("port"):
            f = l.split()
            x1, y1, x2, y2 = (int(v) for v in f[3:7]) if f[2] in ("s",) else (int(v) for v in f[2:6])
            out.append((f[-1], f[1], (x1 + x2) / 400, (y1 + y2) / 400))
    return out


def gds_bbox(p):
    t = gdstk.read_gds(p).top_level()[0]
    return t.bounding_box()


# ------------------------------------------------------------------ build pin + blockage lists
pins = {}            # net -> list of (layer, x, y, kind)
inst_box = {}        # inst -> (x1,y1,x2,y2) top coordinates
origin = {}
m4_block = []        # boxes where met4 is forbidden for everyone except `net` (net, box)
for inst, (cell, (tx, ty), pmap) in PLACE.items():
    (bx1, by1), (bx2, by2) = gds_bbox(CELLS[cell][1])
    ox, oy = tx - bx1, ty - by1
    origin[inst] = (ox, oy)
    inst_box[inst] = (tx, ty, tx + bx2 - bx1, ty + by2 - by1)
    seen = set()
    for name, layer, cx, cy in mag_ports(CELLS[cell][0]):
        if name not in pmap:
            continue
        net = pmap[name]
        pins.setdefault(net, []).append((layer, cx + ox, cy + oy, inst))
        seen.add(name)
    missing = set(pmap) - seen
    if missing:
        raise SystemExit(f"{inst}: ports not found in {cell}.mag: {missing}")
_ib = list(inst_box.items())
for _i, (_a, _A) in enumerate(_ib):
    for _b, _B in _ib[_i + 1:]:
        if _A[0] < _B[2] + 1.0 and _B[0] < _A[2] + 1.0 and _A[1] < _B[3] + 1.0 and _B[1] < _A[3] + 1.0:
            raise SystemExit(f"placement: {_a} and {_b} overlap or are closer than 1 um")
# OTA met1/met2 pins: move each to a spot on the same pin shape where a via stack lands on
# no other metal (the OTA uses met2/met3 internally)
def _ota_safe_points():
    lib = gdstk.read_gds(CELLS[OTA][1]); c = lib.top_level()[0]
    L = {k: [p.bounding_box() for p in c.get_polygons(layer=l, datatype=20)]
         for k, l in (("metal1", 68), ("metal2", 69), ("metal3", 70))}
    def hits(boxes, x1, y1, x2, y2):
        return any(not (b[1][0] <= x1 or b[0][0] >= x2 or b[1][1] <= y1 or b[0][1] >= y2) for b in boxes)
    def inside(boxes, x1, y1, x2, y2):
        return any(b[0][0] <= x1 and b[0][1] <= y1 and b[1][0] >= x2 and b[1][1] >= y2 for b in boxes)
    res = {}
    for name, layer, cx, cy in mag_ports(CELLS[OTA][0]):
        if layer not in ("metal1", "metal2"):
            continue
        upper = ["metal2", "metal3"] if layer == "metal1" else ["metal3"]
        best = None
        for dx in range(-400, 401):
            for dy in range(-40, 41):
                x, y = cx + dx * 0.1, cy + dy * 0.1
                h = 0.35
                if not inside(L[layer], x - 0.2, y - 0.05, x + 0.2, y + 0.05):
                    continue
                if any(hits(L[u], x - h - 0.3, y - h - 0.3, x + h + 0.3, y + h + 0.3) for u in upper):
                    continue
                d = abs(dx) + abs(dy)
                if best is None or d < best[0]:
                    best = (d, x, y)
        if best is None:
            raise SystemExit(f"OTA pin {name}: no clean via spot")
        res[name] = (best[1], best[2])
    return res
OTA_SAFE = _ota_safe_points()
for inst, (cell, _, pmap) in PLACE.items():
    if cell != OTA:
        continue
    ox, oy = origin[inst]
    for name, (sx_, sy_) in OTA_SAFE.items():
        net = pmap[name]
        pins[net] = [p for p in pins[net] if not (p[3] == inst and p[0] in ("metal1", "metal2")
                     and abs(p[1] - ox - [q for q in mag_ports(CELLS[OTA][0]) if q[0] == name][0][2]) < 1e-6)]
        lay_ = [q for q in mag_ports(CELLS[OTA][0]) if q[0] == name][0][1]
        pins[net].append((lay_, sx_ + ox, sy_ + oy, inst))
print("OTA safe via spots:", {k: (round(v[0], 2), round(v[1], 2)) for k, v in OTA_SAFE.items()})
# MIM top plates of passives block met4 (except their own net). Every capm rect of the passives cell is a MIM;
# its met4 plate is the capm box shrunk by 0.5 um, and its net is the met4 pin label inside it.
pox, poy = origin["x_pas"]
def _capm(path):
    out, cur = [], None
    for l in open(path):
        if l.startswith("<< "):
            cur = l.split()[1]
        elif cur == "mimcap" and l.startswith("rect "):
            out.append(tuple(int(v) / 200 for v in l.split()[1:5]))
    merged = True                       # magic splits a cap into tiles: merge touching rects
    while merged:
        merged = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                A, B = out[i], out[j]
                if A[0] <= B[2] and B[0] <= A[2] and A[1] <= B[3] and B[1] <= A[3]:
                    out[i] = (min(A[0], B[0]), min(A[1], B[1]), max(A[2], B[2]), max(A[3], B[3]))
                    del out[j]; merged = True; break
            if merged:
                break
    return out
MIM_TOP = []          # (net, plate box in top coordinates)
for (a, b_, c, d) in _capm(CELLS["passives"][0]):
    box_ = (pox + a + 0.5, poy + b_ + 0.5, pox + c - 0.5, poy + d - 0.5)
    nets_ = [n for n, ps in pins.items() for p in ps
             if p[0] == "metal4" and p[3] == "x_pas" and box_[0] <= p[1] <= box_[2] and box_[1] <= p[2] <= box_[3]]
    if len(set(nets_)) != 1:
        raise SystemExit(f"MIM at {box_}: top-plate net not unique: {nets_}")
    MIM_TOP.append((nets_[0], box_))
    m4_block.append(("__MIM__", (box_[0] - 0.3, box_[1] - 0.3, box_[2] + 0.3, box_[3] + 0.3)))
for net_ in {n for n, _ in MIM_TOP}:
    pins[net_] = [p for p in pins[net_] if not (p[0] == "metal4" and p[3] == "x_pas")]
for net_, b_ in MIM_TOP:
    pins[net_].append(("mimtop", (b_[0] + b_[2]) / 2, b_[3], "x_pas"))
print("MIMs:", [(n, tuple(round(v, 1) for v in b_)) for n, b_ in MIM_TOP])
for i, x in enumerate(UA_X):
    pins.setdefault(f"ua[{i}]", []).append(("ua", x, 5.0, "pin"))
    m4_block.append((f"ua[{i}]", (x - 0.45, 0, x + 0.45, 5.0)))
for net, x in DIG_X.items():
    if net in pins:
        pins[net].append(("dig", x, 225.0, "pin"))
    m4_block.append((net, (x - 0.15, 224.76, x + 0.15, 225.76)))
for _n, x in TIE_LOW.items():
    pins["VGND"].append(("dig", x, 225.0, "pin"))
    m4_block.append(("VGND", (x - 0.15, 224.76, x + 0.15, 225.76)))
# Team names in met4 block capitals, in the largest empty rectangle of the die (found on the routed GDS);
# the rectangle is a routing blockage on met3 and met4.
import blockfont
TEXT_RECT = (204.5, 207.5, 264.0, 223.5)
TEXT_LINES = ["MADHAV LPCAS", "PRANAY ADITYA"]
TEXT_PX = 0.75
_tw, _th = blockfont.size(TEXT_LINES, TEXT_PX)
TEXT_BOXES = blockfont.text_boxes(TEXT_LINES, round((TEXT_RECT[0] + TEXT_RECT[2] - _tw) / 2 / 0.05) * 0.05,
                                  round((TEXT_RECT[1] + TEXT_RECT[3] + _th) / 2 / 0.05) * 0.05, TEXT_PX)
m4_block.append(("_TEXT", TEXT_RECT))
for net, x in STRIPES:
    m4_block.append((net, (x, 5.0, x + 2.0, 220.76)))
    pins.setdefault(net, []).append(("stripe", x + 1.0, 112.0, "stripe"))

# ------------------------------------------------------------------ grid
def gi(x): return int(round(x / G))
def gx(i): return i * G

INF = float("inf")
owner = {}           # (L, i, j) -> net    (L = 3 or 4)
blocked3 = set()
def _mag_rects(path, layers):
    out, cur = [], None
    for l in open(path):
        if l.startswith("<< "):
            cur = l.split()[1]
        elif cur in layers and l.startswith("rect "):
            out.append(tuple(int(v) / 200 for v in l.split()[1:5]))
    return out


for inst, (x1, y1, x2, y2) in inst_box.items():
    cell = PLACE[inst][0]
    if cell in (OTA, "passives"):          # full custom: met3 used anywhere -> block the whole box
        rects = [(x1, y1, x2, y2)]
    else:                                  # rowkit blocks use met3 only for the bus column
        ox, oy = origin[inst]
        rects = [(a + ox, b + oy, c + ox, d + oy)
                 for (a, b, c, d) in _mag_rects(CELLS[cell][0], ("metal3", "via2", "via3"))]
    for (a, b, c, d) in rects:
        for i in range(gi(a - 0.75), gi(c + 0.75) + 1):
            for j in range(gi(b - 0.75), gi(d + 0.75) + 1):
                blocked3.add((i, j))
for i in range(gi(TEXT_RECT[0] - 0.75), gi(TEXT_RECT[2] + 0.75) + 1):
    for j in range(gi(TEXT_RECT[1] - 0.75), gi(TEXT_RECT[3] + 0.75) + 1):
        blocked3.add((i, j))
for i in range(NX + 1):            # keep everything off the die edge
    for j in (0, 1, NY - 1, NY):
        blocked3.add((i, j))
m4_owner = {}
for net, (x1, y1, x2, y2) in m4_block:
    for i in range(gi(x1 - 0.7), gi(x2 + 0.7) + 1):
        for j in range(gi(y1 - 0.7), gi(y2 + 0.7) + 1):
            m4_owner.setdefault((i, j), set()).add(net)


RES = {}             # hard reservations (L,i,j) -> net (pin access, TT pin columns)


def hard_ok(L, i, j, net):
    if not (1 <= i < NX and 1 <= j < NY):
        return False
    r = RES.get((L, i, j))
    if r is not None and r != net:
        return False
    if L == 3 and (i, j) in blocked3:
        return False
    if L == 4:
        s = m4_owner.get((i, j))
        if s and net not in s:
            return False
    return True


# ---- bus extents (met3 rects under each m3 port label of the generated blocks)
def mag_rects(path, layer):
    out, cur = [], None
    for l in open(path):
        if l.startswith("<< "):
            cur = l.split()[1]
        elif cur == layer and l.startswith("rect "):
            out.append(tuple(int(v) / 200 for v in l.split()[1:5]))
    return out


BUS = {}
for inst, (cell, _, pmap) in PLACE.items():
    if cell == OTA:
        continue
    ox, oy = origin[inst]
    rs = mag_rects(CELLS[cell][0], "metal3") + mag_rects(CELLS[cell][0], "via2")
    BUS[inst] = [(x1 + ox, y1 + oy, x2 + ox, y2 + oy) for (x1, y1, x2, y2) in rs]


def bus_span(inst, x, y):
    """vertical extent of the met3 bus through (x,y): merge touching rect fragments that contain x"""
    rs = sorted((r for r in BUS.get(inst, []) if r[0] - 1e-6 <= x <= r[2] + 1e-6), key=lambda r: r[1])
    if not rs:
        return None
    lo = hi = y
    changed = True
    while changed:
        changed = False
        for (x1, y1, x2, y2) in rs:
            if y1 <= hi + 1e-6 and y2 >= lo - 1e-6 and (y1 < lo or y2 > hi):
                lo, hi = min(lo, y1), max(hi, y2); changed = True
    return (x - 0.2, lo, x + 0.2, hi)


DIG_DROP, UA_RISE = 214, 12
for net, x in DIG_X.items():
    if net in pins:
        for j in range(DIG_DROP, NY):
            RES[(4, gi(x), j)] = net
for x in TIE_LOW.values():          # tie-low drop columns belong to VGND
    for j in range(DIG_DROP, NY):
        RES[(4, gi(x), j)] = "VGND"
for k, x in enumerate(UA_X):
    for j in range(1, UA_RISE + 1):
        RES[(4, gi(x), j)] = f"ua[{k}]"

# ---- choose access nodes (staggered along buses so neighbouring buses never collide)
taken = set()
finish, acc_nodes = [], {}
def centroid(net):
    ps = pins[net]
    return sum(p[1] for p in ps) / len(ps), sum(p[2] for p in ps) / len(ps)
BUS_EXT = []         # met3 bus extensions to a free via3 landing node
for net in sorted(pins):
    for p in pins[net]:
        layer, x, y, inst = p
        if layer == "stripe":
            continue
        span = None
        if layer == "ua":
            node, geo = (4, gi(x), UA_RISE), ("uajog", x, y)
        elif layer == "dig":
            node, geo = (4, gi(x), DIG_DROP), ("m4jog_top", x, y)
        elif layer == "mimtop":
            node, geo = (4, gi(x), gi(y + 1.6)), ("m4jog", gi(x) * G, y - 0.5)
        else:
            kind = {"metal3": "via3", "metal4": "m4jog", "metal1": "stack1", "metal2": "stack2"}[layer]
            span = bus_span(inst, x, y) if layer == "metal3" else None
            if span:
                import math
                cx, cy = centroid(net)
                js = sorted(range(math.ceil(span[1] + 0.3), math.floor(span[3] - 0.3) + 1),
                            key=lambda j: abs(j - cy)) or [gi(y)]
                cn = [(gi(x), j) for j in js]
            else:          # point pin: nearest free node, short met4 jog back to the pin
                cn = sorted(((gi(x) + di, gi(y) + dj) for di in range(-2, 3) for dj in range(-3, 4)),
                            key=lambda q: abs(q[0] - x) + abs(q[1] - y))
            node = None
            def jog_box(i, j):
                return [(a, b) for a in range(min(i, gi(x)) - 1, max(i, gi(x)) + 2)
                        for b in range(min(j, gi(y)) - 1, max(j, gi(y)) + 2)]
            for (i, j) in cn:
                jb = jog_box(i, j) if not span else [(i + d, j) for d in (-1, 0, 1)]
                if all((i + di, j + dj) not in taken for di in (-1, 0, 1) for dj in (-2, -1, 0, 1, 2)) \
                        and hard_ok(4, i, j, net) \
                        and all(RES.get((4, a, b), net) == net for (a, b) in jb):
                    node = (4, i, j)
                    if span:
                        y = j * G
                    break
            if node is None and span:
                # no free landing node on the bus itself: extend the bus (met3, same x) to the nearest
                # free node, only where the extension clears all other met3/via geometry of the block
                import math
                ox_, oy_ = origin[inst]
                cell_m3 = [(a + ox_, b + oy_, c + ox_, d + oy_) for (a, b, c, d) in
                           _mag_rects(CELLS[PLACE[inst][0]][0], ("metal3", "via2", "via3"))
                           if not (a + ox_ >= span[0] - 0.05 and c + ox_ <= span[2] + 0.05
                                   and b + oy_ >= span[1] - 0.05 and d + oy_ <= span[3] + 0.05)]   # own bus pieces
                outs = [j for j in range(math.floor(span[1]) - 8, math.ceil(span[3]) + 9)
                        if j * G < span[1] + 0.3 or j * G > span[3] - 0.3]
                for j in sorted(outs, key=lambda j: min(abs(j * G - span[1]), abs(j * G - span[3]))):
                    e_lo, e_hi = min(j * G - 0.3, span[1]), max(j * G + 0.3, span[3])
                    ext = (x - 0.25, e_lo, x + 0.25, e_hi)
                    if any(r[0] < ext[2] + 0.3 and ext[0] - 0.3 < r[2] and r[1] < ext[3] + 0.3 and ext[1] - 0.3 < r[3]
                           for r in cell_m3):
                        continue
                    i = gi(x)
                    jb = [(i + d, j) for d in (-1, 0, 1)]
                    if all((i + di, j + dj) not in taken for di in (-1, 0, 1) for dj in (-2, -1, 0, 1, 2)) \
                            and hard_ok(4, i, j, net) and all(RES.get((4, a, b), net) == net for (a, b) in jb):
                        node = (4, i, j); y = j * G
                        BUS_EXT.append(ext)
                        for jj in range(gi(e_lo), gi(e_hi) + 1):
                            RES[(3, i, jj)] = net
                        break
            if node is None:
                raise SystemExit(f"no access for {net} at {p}")
            geo = ("via3bus" if span else kind, x, y)
        taken.add(node[1:])
        for di in (-1, 0, 1):
            RES[(4, node[1] + di, node[2])] = net
        if layer not in ("ua", "dig") and not span:
            for (a, b) in jog_box(node[1], node[2]):
                RES[(4, a, b)] = net
                taken.add((a, b))
        finish.append((net, geo, node))
        acc_nodes.setdefault(net, []).append(node)

stripe_nodes = {}
for net, x in STRIPES:
    stripe_nodes.setdefault(net, []).extend((4, gi(x + 1.0), j) for j in range(gi(8), gi(218), 2))

# ---- negotiated-congestion routing (PathFinder)
occ = {}             # node -> set of nets
hist = {}
def route_net(net, pres):
    tree = set(stripe_nodes.get(net, [])) or {acc_nodes[net][0]}
    todo = [a for a in acc_nodes.get(net, []) if a not in tree]
    paths = []
    while todo:
        tl = todo
        def h(n):
            return min(abs(n[1] - t[1]) + abs(n[2] - t[2]) for t in tl)
        pq, came, cost = [], {}, {}
        for s0 in tree:
            cost[s0] = 0; came[s0] = None
            heapq.heappush(pq, (h(s0), 0.0, s0))
        tset, hit = set(todo), None
        while pq:
            f, c, n = heapq.heappop(pq)
            if n in tset:
                hit = n; break
            if c > cost.get(n, INF):
                continue
            L, i, j = n
            for m in ((L, i + 1, j), (L, i - 1, j), (L, i, j + 1), (L, i, j - 1), (7 - L, i, j)):
                if not hard_ok(*m, net):
                    continue
                if m[0] != L:
                    base = 4.0
                elif net.startswith(("ui_in", "uio_in")):
                    # antenna (ratio is checked per metal layer): split the long run of the bit lines
                    # between met3 and met4 instead of putting nearly all of it on one layer
                    base = 1.0 if m[0] == 3 else 2.0
                else:
                    base = 1.5 if m[0] == 3 else 1.0
                others = len(occ.get(m, set()) - {net})
                nc = c + base * (1 + hist.get(m, 0)) + pres * others * 10
                if nc < cost.get(m, INF):
                    cost[m] = nc; came[m] = n
                    heapq.heappush(pq, (nc + h(m), nc, m))
        if hit is None:
            return None
        path = [hit]
        while came[path[-1]] is not None:
            path.append(came[path[-1]])
        path = path[::-1]
        paths.append(path)
        tree |= set(path)
        todo = [a for a in todo if a not in tree]
    return paths


def hpwl(n):
    xs = [p[1] for p in pins[n]]; ys = [p[2] for p in pins[n]]
    return max(xs) - min(xs) + max(ys) - min(ys)
order = sorted([n for n in pins if n not in ("VDPWR", "VGND")], key=hpwl) + ["VDPWR", "VGND"]
routes, pres = {}, 0.5
for it in range(80):
    failed = []
    for net in order:
        for path in routes.get(net, []):
            for n in path:
                occ.get(n, set()).discard(net)
        r = route_net(net, pres)
        if r is None:
            failed.append(net); routes[net] = []; continue
        routes[net] = r
        for path in r:
            for n in path:
                occ.setdefault(n, set()).add(net)
    over = [n for n, s in occ.items() if len(s) > 1]
    print(f"iter {it}: overused {len(over)} failed {failed}")
    if not over and not failed:
        break
    for n in over:
        hist[n] = hist.get(n, 0) + 1
    pres = min(pres * 1.6, 1e4)

# ---- stacked (shadow) met3 under met4 for supply / current-carrying nets: m3 || m4 halves series R.
# Only on m3 nodes that are not blocked, not reserved and not used by any other net; the 1 um grid keeps
# different nets >= 0.6 um apart, exactly as for the main router. Stitched with via3 on every node.
STITCH = 10          # via3 pitch (grid nodes = um) on the stacked met3/met4 runs
SHADOW_NETS = ["VGND", "VDPWR"] + sorted(n for n in routes if n not in ("VGND", "VDPWR"))  # all nets
used3 = {(n[1], n[2]) for n, s_ in occ.items() if n[0] == 3 and s_}
shadow = {}
for net in SHADOW_NETS:
    segs_ = []
    for path in routes.get(net, []):
        run = []
        for n in path:
            ok = (n[0] == 4 and hard_ok(3, n[1], n[2], net) and (n[1], n[2]) not in used3
                  and all(RES.get((3, n[1] + a, n[2] + b), net) == net for a in (-1, 0, 1) for b in (-1, 0, 1)))
            if ok and not (net not in ("VGND", "VDPWR") and n[2] <= UA_RISE + 1):
                run.append(n)
            else:
                if len(run) >= 3: segs_.append(run)
                run = []
        if len(run) >= 3: segs_.append(run)
    # keep runs that are straight-line connected (consecutive nodes adjacent)
    clean = []
    for run in segs_:
        cur = [run[0]]
        for a, b in zip(run, run[1:]):
            if abs(a[1] - b[1]) + abs(a[2] - b[2]) == 1:
                cur.append(b)
            else:
                if len(cur) >= 3: clean.append(cur)
                cur = [b]
        if len(cur) >= 3: clean.append(cur)
    for run in clean:
        for n in run:
            used3.add((n[1], n[2]))
    shadow[net] = clean

# ------------------------------------------------------------------ emit tcl
def um(v): return f"{v:.3f}um"
T = []
def box(layer, x1, y1, x2, y2):
    T.append(f"box {um(min(x1,x2))} {um(min(y1,y2))} {um(max(x1,x2))} {um(max(y1,y2))}\npaint {layer}")
def via3(x, y, m3hx=0.25):
    # m3 pad 0.25 um2 (met3.6); on a block bus the pad is exactly the bus width (no overhang notches)
    box("metal3", x - m3hx, y - 0.25, x + m3hx, y + 0.25); box("metal4", x - 0.19, y - 0.19, x + 0.19, y + 0.19)
    box("via3", x - 0.16, y - 0.16, x + 0.16, y + 0.16)
def wire(layer, a, b, w=WIRE):
    # a wide wire is widened across its direction only; along it, it ends WIRE/2 past the node like a
    # normal wire (a wide end would reach diagonally towards the neighbouring nodes)
    hp, ha = w / 2, WIRE / 2
    hx, hy = (ha, hp) if a[1] == b[1] and a[0] != b[0] else ((hp, ha) if a[0] == b[0] and a[1] != b[1] else (hp, hp))
    box(layer, min(a[0], b[0]) - hx, min(a[1], b[1]) - hy, max(a[0], b[0]) + hx, max(a[1], b[1]) + hy)

# Supply nets are drawn 2x wide (0.8 um) wherever the grid tracks on both sides of a segment are free of
# other nets: on the 1 um grid a 0.8 um wire still leaves 0.4 um to a 0.4 um neighbour (met3/met4 space 0.3).
SUPPLY = ("VGND", "VDPWR", "ua[0]", "ua[1]", "ua[4]")
WIDE = 0.8
_shadow_owner = {}
for _n, _runs in shadow.items():
    for _r in _runs:
        for _q in _r:
            _shadow_owner[(_q[1], _q[2])] = _n
def side_free(L, i, j, net):
    if occ.get((L, i, j), set()) - {net}:
        return False
    if RES.get((L, i, j), net) != net:
        return False
    if L == 3 and ((i, j) in blocked3 or _shadow_owner.get((i, j), net) != net):
        return False
    if L == 4 and (m4_owner.get((i, j), set()) - {net}):
        return False
    return True
def wide_ok(L, a, b, net):
    if a[1] == b[1]:   # vertical run: sides are i +- 1
        return all(side_free(L, a[1] + d, j, net) for j in range(min(a[2], b[2]), max(a[2], b[2]) + 1) for d in (-1, 1))
    return all(side_free(L, i, a[2] + d, net) for i in range(min(a[1], b[1]), max(a[1], b[1]) + 1) for d in (-1, 1))
WIDE_STATS = [0, 0]
def seg_width(L, a, b, net):
    if net not in SUPPLY:
        return WIRE
    WIDE_STATS[1] += 1
    if wide_ok(L, a, b, net):
        WIDE_STATS[0] += 1
        return WIDE
    return WIRE

for net, paths in routes.items():
    for path in paths:
        for a, b in zip(path, path[1:]):
            if a[0] != b[0]:
                via3(gx(a[1]), gx(a[2]))
            else:
                wire("metal4" if a[0] == 4 else "metal3", (gx(a[1]), gx(a[2])), (gx(b[1]), gx(b[2])),
                     seg_width(a[0], a, b, net))
for net, runs in shadow.items():
    for run in runs:
        for a, b in zip(run, run[1:]):
            wire("metal3", (gx(a[1]), gx(a[2])), (gx(b[1]), gx(b[2])), seg_width(3, (3,) + tuple(a[1:]), (3,) + tuple(b[1:]), net))
        # stitch m3 || m4 with via3 only at both ends of the run and every STITCH um in between
        # (>= 2 cuts per run for redundancy; not on every node, which wasted area)
        ks = sorted(set([0, len(run) - 1] + list(range(STITCH, len(run) - 1, STITCH))))
        for k in ks:
            via3(gx(run[k][1]), gx(run[k][2]))
    if net in stripe_nodes:          # stripe access: the stripe itself is the trunk
        pass
def jog(nx, ny, x, y):
    """grid node -> off-grid pin. Short jogs are one filled rectangle (no same-net notch);
    longer ones are an L whose corner is filled."""
    h = WIRE / 2
    if abs(nx - x) <= 1.6 and abs(ny - y) <= 1.6:
        # the x-neighbours of an access node are reserved for this net (RES), so widening the pad
        # to them is safe and closes same-net notches against a route that turns there
        box("metal4", min(nx - 1 + h, x - h), min(ny, y) - h, max(nx + 1 - h, x + h), max(ny, y) + h)
    else:
        wire("metal4", (nx, ny), (x, ny)); wire("metal4", (x, ny), (x, y))
        box("metal4", x - h, ny - h, x + h, ny + h)


for (a, b, c, d) in BUS_EXT:
    box("metal3", a, b, c, d)
for (a, b, c, d) in TEXT_BOXES:
    box("metal4", a, b, c, d)
for net, geo, node in finish:
    kind, x, y = geo
    nx, ny = gx(node[1]), gx(node[2])
    if kind == "uajog":
        wj = WIDE if net in SUPPLY else WIRE      # pin columns are reserved, so supply pin drops can be wide
        wire("metal4", (nx, ny), (nx, 4.0), wj); wire("metal4", (nx, 4.0), (x, 4.0), wj); wire("metal4", (x, 4.0), (x, y), wj)
    elif kind == "m4jog":
        jog(nx, ny, x, y)
    elif kind == "m4jog_top":
        wire("metal4", (nx, ny), (nx, 224.2)); wire("metal4", (nx, 224.2), (x, 224.2))
        wire("metal4", (x, 224.2), (x, 225.56))   # 225.76 die top - half wire
    elif kind == "via3":
        jog(nx, ny, x, y); via3(x, y)
    elif kind == "via3bus":
        jog(nx, ny, x, y); via3(x, y, m3hx=0.2)
    elif kind in ("stack1", "stack2"):
        jog(nx, ny, x, y); via3(x, y)
        box("metal3", x - 0.2, y - 0.2, x + 0.2, y + 0.2)
        box("via2", x - 0.14, y - 0.14, x + 0.14, y + 0.14)
        box("metal2", x - 0.185, y - 0.185, x + 0.185, y + 0.185)
        if kind == "stack1":
            box("via1", x - 0.13, y - 0.13, x + 0.13, y + 0.13)
            box("metal1", x - 0.16, y - 0.16, x + 0.16, y + 0.16)

# ---- redundant via3: stretch every single-cut top-level via3 to two cuts where the geometry allows
# (lib/viadouble.py). Block geometry (met3/met4 and their vias) is loaded as obstacles; only top-level
# via3 cuts are candidates. Additions flagged by the top DRC are listed in mag/via3_reject.txt.
if os.environ.get("VIADOUBLE", "1") != "0":
    sys.path.insert(0, f"{ROOT}/layout/lib")
    import viadouble, klayout.db as kdb
    sh = {}
    for t in T:
        b_, p_ = t.split("\n")
        v_ = [round(float(q[:-2]) * 1000) for q in b_.split()[1:5]]
        sh.setdefault(p_.split()[1], []).append(tuple(v_))
    only = kdb.Region()
    for b_ in sh.get("via3", []):
        only.insert(kdb.Box(*b_))
    for inst, (cell, _, _) in PLACE.items():
        ox, oy = origin[inst]
        for lay_ in ("metal3", "via2", "via3", "metal4", "mimcap", "mimcapcontact"):
            for (a, b, c, d) in _mag_rects(CELLS[cell][0], (lay_,)):
                sh.setdefault(lay_, []).append(tuple(round(v * 1000) for v in (a + ox, b + oy, c + ox, d + oy)))
    for net, x in STRIPES:
        sh.setdefault("metal4", []).append((round(x * 1000), 5000, round((x + 2) * 1000), 220760))
    for x in UA_X:
        sh.setdefault("metal4", []).append((round((x - 0.45) * 1000), 0, round((x + 0.45) * 1000), 5000))
    rej_f = f"{ROOT}/mag/via3_reject.txt"
    rej = {tuple(int(v) for v in l.split()) for l in open(rej_f)} if os.path.exists(rej_f) else set()
    st = viadouble.double(sh, rej, only=only, kinds=("via3",))
    VD_ADDED = sh.pop("_added")
    for via_, c_, geo in VD_ADDED:
        for lay_, (a, b, c, d) in sorted(geo, key=lambda g: g[0] == "via3"):
            box(lay_, a / 1000, b / 1000, c / 1000, d / 1000)
    json.dump([[c_[0], c_[1], [[g[0], list(g[1])] for g in geo]] for _, c_, geo in VD_ADDED],
              open(f"{ROOT}/mag/via3_added.json", "w"))
    print("via3 doubling:", st)

with open(f"{ROOT}/mag/route_top.tcl", "w") as f:
    f.write("# generated by layout/top/route.py\n")
    for inst, (cell, (tx, ty), _) in PLACE.items():
        ox, oy = origin[inst]
        f.write(f"box 0 0 0 0\ngetcell {cell} child 0 0 parent {um(ox)} {um(oy)}\nidentify {inst}\n")
    f.write("\n".join(T) + "\n")
    for net, x in STRIPES:
        f.write(f"box {um(x)} 5um {um(x + 2)} 220.76um\npaint metal4\n"
                f"label {net} FreeSans 0.25u -metal4\nport make\n"
                f"port use {'ground' if net == 'VGND' else 'power'}\nport class bidirectional\n"
                f"port connections n s e w\n")
print("nets:", len(routes), "failed:", failed, "overused:", len(over))
print("wire segments:", len(T))

if over:
    for n in over:
        print("OVERUSED", n, occ[n], "RES", RES.get(n), "m4own", m4_owner.get(n[1:]))

# ---- metrics: per-net routed length (um) and series resistance estimate (0.4 um wires)
RSQ = {2: 0.125, 3: 0.047, 4: 0.047}     # sky130 met2/met3/met4 typical ohm/sq
VIA_R = {2: 4.5, 3: 3.4}                   # via2 / via3 ohm per cut (one cut)
with open(f"{ROOT}/layout/top/route_metrics.txt", "w") as mf:
    tot = {}
    for net in sorted(routes):
        length = {}; vias = 0; r = 0.0
        for path in routes[net]:
            for a, b in zip(path, path[1:]):
                if a[0] != b[0]:
                    vias += 1; r += VIA_R[min(a[0], b[0])]
                else:
                    length[a[0]] = length.get(a[0], 0) + G
                    sh = any(a in run_ and b in run_ for run_ in shadow.get(net, []))
                    rr = RSQ[a[0]] * G / WIRE
                    r += rr / 2 if sh else rr
        for k, v in length.items():
            tot[k] = tot.get(k, 0) + v
        mf.write(f"{net:16s} len={sum(length.values()):7.1f} " +
                 " ".join(f"m{k}={v:.0f}" for k, v in sorted(length.items())) + f" vias={vias} R~{r:.1f}ohm\n")
    mf.write("TOTAL " + " ".join(f"m{k}={v:.0f}" for k, v in sorted(tot.items())) +
             f" all={sum(tot.values()):.0f}um\n")
for inst, b_ in sorted(inst_box.items(), key=lambda t: (t[1][1], t[1][0])):
    print(f"BOX {inst:10s} x {b_[0]:7.2f}-{b_[2]:7.2f}  y {b_[1]:7.2f}-{b_[3]:7.2f}")

# ---- stub check: every leaf of every routed net must be a pin access node or a stripe node
_stubs = 0
for _net, _paths in routes.items():
    _adj = {}
    for _p in _paths:
        for _a, _b in zip(_p, _p[1:]):
            _adj.setdefault(_a, set()).add(_b); _adj.setdefault(_b, set()).add(_a)
    _term = set(map(tuple, acc_nodes.get(_net, []))) | set(map(tuple, stripe_nodes.get(_net, [])))
    _stubs += sum(1 for _n, _s in _adj.items() if len(_s) == 1 and tuple(_n) not in _term)
print("dangling route ends:", _stubs)
print("supply segments drawn wide (0.8 um):", WIDE_STATS[0], "of", WIDE_STATS[1])
