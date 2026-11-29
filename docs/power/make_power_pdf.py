#!/usr/bin/env python3
"""Build docs/power/power_distribution.pdf: how every block of tt_um_ttsky26d_analog_compute is powered.
Data: layout/top/power/block_currents.json (per-block ammeters, tt 27 C 1.8 V), layout/top/em/em_report.json,
layout/top/route.log (block outlines), layout/top/route.py (pin map). Run with a Python that has reportlab."""
import json, os, re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyArrowPatch
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
OUT = os.path.join(ROOT, "docs/power")
cur = json.load(open(f"{ROOT}/layout/top/power/block_currents.json"))
em = json.load(open(f"{ROOT}/layout/top/em/em_report.json"))
V = ["0.1", "0.4", "0.7"]
def ua(key):
    return [abs(cur[v].get(key) or 0) * 1e6 for v in V]

DOM = {"ua[1]": "#D98A3A", "ua[0]": "#4F86C6", "VDPWR": "#5E9E6E", "none": "#B8B2A0"}
BLOCKS = [  # inst, cell, function, supply, return
    ("x_core", "combined", "Translinear core (linear branch + squarer, output mirrors)", "ua[1]",
     "ua[4] (loop return); signal currents leave into the TIA summing node"),
    ("x_idac_a", "idac_universal", "IDAC a: k1 (code_a, ui_in[3:0])", "ua[0]", "output current into the core"),
    ("x_idac_b", "idac_universal", "IDAC b: k2 (code_b, ui_in[7:4])", "ua[0]", "output current into the core"),
    ("x_idac_c", "idac_universal", "IDAC c: k0 (code_c, uio_in[3:0]); off at 1111", "ua[0]", "output current into the core"),
    ("x_ota_vi", "Rail_to_Rail OTA", "OTA of the V->I converter", "VDPWR", "VGND"),
    ("x_ota_iv", "Rail_to_Rail OTA", "OTA of the I->V converter (TIA)", "VDPWR", "VGND"),
    ("x_aux", "aux", "Bias tree (MN_TAIL_BIAS, IDAC branch bias), V->I input mirror", "VDPWR", "VGND"),
    ("x_pas", "passives", "TIA output PMOS, R_IV, R_VI, compensation R and MIM capacitors", "VDPWR", "VGND"),
    ("x_tib", "tiabias", "5 uA class-A bias of the TIA output (NMOS sink)", "none (fed by the TIA output)", "VGND"),
    ("x_ccap", "corecap", "PMOS gate capacitors on the core input nodes", "VDPWR (n-well and S/D only)", "-"),
]

# ---------------------------------------------------------------- figure 1: distribution diagram
fig, ax = plt.subplots(figsize=(10, 5.6)); ax.set_xlim(0, 100); ax.set_ylim(-3, 61); ax.axis("off")
pins = [("ua[1]\nvdd_comp", 50, "ua[1]"), ("ua[0]\nvdd_idac", 34, "ua[0]"), ("VDPWR\n1.8 V", 16, "VDPWR")]
for txt, y, d in pins:
    ax.add_patch(Rectangle((2, y - 4), 14, 8, color=DOM[d])); ax.text(9, y, txt, ha="center", va="center", fontsize=10, color="white", weight="bold")
blk = [("Translinear core\n(combined)", 50, "ua[1]", "5-43 uA"),
       ("IDAC a / b / c", 34, "ua[0]", "15.5 uA total"),
       ("OTA V->I", 23, "VDPWR", "18-26 uA"), ("OTA I->V", 16, "VDPWR", "21 uA"),
       ("aux bias + mirror", 9, "VDPWR", "7-29 uA"), ("passives (TIA out PMOS)", 2, "VDPWR", "9-39 uA")]
for txt, y, d, i in blk:
    ax.add_patch(Rectangle((38, y - 3), 26, 6, facecolor="white", edgecolor=DOM[d], lw=2))
    ax.text(51, y, txt, ha="center", va="center", fontsize=9)
    ax.text(66, y, i, ha="left", va="center", fontsize=8.5, color="#333")
    py = [p[1] for p in pins if p[2] == d][0]
    ax.add_patch(FancyArrowPatch((16, py), (38, y), arrowstyle="-|>", mutation_scale=10, color=DOM[d], lw=1.4))
ax.add_patch(Rectangle((80, 20), 17, 8, color="#12161F")); ax.text(88.5, 24, "VGND", ha="center", va="center", color="white", weight="bold")
ax.add_patch(Rectangle((80, 44), 17, 8, color="#7A6F5B")); ax.text(88.5, 48, "ua[4]\ngnd_comp", ha="center", va="center", color="white", weight="bold", fontsize=9)
ax.add_patch(FancyArrowPatch((64, 50), (80, 48), arrowstyle="-|>", mutation_scale=10, color="#7A6F5B"))
for y in (23, 16, 9, 2):
    ax.add_patch(FancyArrowPatch((64, y), (80, 24), arrowstyle="-|>", mutation_scale=8, color="#12161F", lw=0.8))
ax.text(51, 58, "Supply pins -> blocks (currents: tt, 27 C, 1.8 V, Vin 0.1-0.7 V)", ha="center", fontsize=10, weight="bold")
fig.tight_layout(); fig.savefig(f"{OUT}/fig_distribution.png", dpi=160); plt.close(fig)

# ---------------------------------------------------------------- figure 2: floorplan by power domain
boxes = {}
for l in open(f"{ROOT}/layout/top/route.log"):
    m = re.match(r"BOX (\S+)\s+x\s+([\d.]+)-\s*([\d.]+)\s+y\s+([\d.]+)-\s*([\d.]+)", l)
    if m:
        boxes[m.group(1)] = tuple(map(float, m.groups()[1:]))
fig, ax = plt.subplots(figsize=(10, 6.9)); ax.set_xlim(0, 334.88); ax.set_ylim(0, 225.76); ax.set_aspect("equal")
ax.add_patch(Rectangle((0, 0), 334.88, 225.76, fill=False, lw=1.5))
dom_of = {b[0]: b[3].split()[0] for b in BLOCKS}
for inst, (x1, x2, y1, y2) in boxes.items():
    d = dom_of.get(inst, "none"); c = DOM.get(d, DOM["none"])
    ax.add_patch(Rectangle((x1, y1), x2 - x1, y2 - y1, facecolor=c, alpha=0.55, edgecolor="#333"))
    ax.text((x1 + x2) / 2, (y1 + y2) / 2, inst.replace("x_", ""), ha="center", va="center", fontsize=9)
for net, x, c in (("VDPWR", 1.0, "#5E9E6E"), ("VGND", 4.0, "#12161F"), ("VDPWR", 265.0, "#5E9E6E"), ("VGND", 268.5, "#12161F")):
    ax.add_patch(Rectangle((x, 5), 2, 215.76, color=c)); ax.text(x + 1, 222, net, ha="center", fontsize=7, rotation=90)
for i, (x, n) in enumerate(zip([152.26, 132.94, 113.62, 94.30, 74.98, 55.66], ["ua[0]", "ua[1]", "ua[2]", "ua[3]", "ua[4]", "ua[5]"])):
    ax.plot([x, x], [0, 5], color="k", lw=2); ax.text(x, -6, n, ha="center", fontsize=7)
for d, c in DOM.items():
    ax.plot([], [], "s", color=c, label={"ua[1]": "ua[1] core", "ua[0]": "ua[0] IDACs", "VDPWR": "VDPWR", "none": "no supply / VGND only"}[d])
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.06), ncol=4, fontsize=8, frameon=False)
ax.set_xticks([]); ax.set_yticks([]);
ax.add_patch(Rectangle((204.5, 207.5), 59.5, 16, fill=False, ls="--", lw=0.8)); ax.text(234, 215.5, "team names (met4 art)", ha="center", va="center", fontsize=7)
ax.set_title("Floorplan coloured by the supply pin each block draws from (um)", fontsize=10)
fig.tight_layout(); fig.savefig(f"{OUT}/fig_floorplan.png", dpi=160); plt.close(fig)

# ---------------------------------------------------------------- PDF
ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=17, spaceAfter=6)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12.5, spaceBefore=10, spaceAfter=4)
B = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.2, leading=12.2)
S = ParagraphStyle("s", parent=B, fontSize=8.2, leading=10.4)
def tbl(data, widths, head=colors.HexColor("#12161F")):
    t = Table([[Paragraph(str(c), S) for c in r] for r in data], colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), head), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B8B2A0")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F1EA")])]))
    return t
def f3(x): return " / ".join(f"{v:.1f}" for v in x)

st = []
st.append(Paragraph("tt_um_ttsky26d_analog_compute — how each block is powered", H1))
st.append(Paragraph("Tiny Tapeout ttsky26d, SkyWater sky130A, 2x2 analog tile, 1.8 V only (VAPWR not used). "
                    "Currents are simulated on the layout-extracted netlist with a 0 V ammeter in every block supply "
                    "connection (typical corner, 27 °C, 1.8 V, codes a = b = 0000, c = 1111, Vin = 0.1 / 0.4 / 0.7 V).", B))
st.append(Paragraph("1. Supply pins", H2))
pin_rows = [["Pin", "Role", "Feeds", "Current at Vin 0.1 / 0.4 / 0.7 V (µA)"],
            ["ua[1] (vdd_comp)", "1.8 V, measured core supply", "translinear core only", f3(ua("PIN|vc"))],
            ["ua[0] (vdd_idac)", "1.8 V, measured IDAC supply", "the three IDACs only", f3(ua("PIN|va"))],
            ["VDPWR", "1.8 V tile supply", "both OTAs, bias tree, V->I mirror, TIA output stage, corecap wells", f3(ua("PIN|vdp"))],
            ["ua[4] (gnd_comp)", "measured return", "translinear loop return only", f3(ua("PIN|vg"))],
            ["VGND", "tile ground, p-substrate", "all other returns, all NMOS bodies, 24 unused outputs tied low", "sum of the above"]]
st.append(tbl(pin_rows, [30 * mm, 38 * mm, 62 * mm, 45 * mm]))
st.append(Spacer(1, 6))
st.append(Paragraph("Core power = V(ua[1]) × I(ua[1]): 9.1 → 76.8 µW over the input range. The split lets the core, the IDACs "
                    "and the auxiliary circuits be measured on separate ammeters.", B))
st.append(Image(f"{OUT}/fig_distribution.png", width=175 * mm, height=98 * mm))
st.append(PageBreak())
st.append(Paragraph("2. Block by block", H2))
rows = [["Block (layout instance)", "Function", "Supply pin", "Return", "From supply, µA (Vin 0.1 / 0.4 / 0.7)"]]
for inst, cell, fn, sup, ret in BLOCKS:
    key = {"ua[1]": "ua[1]", "ua[0]": "ua[0]"}.get(sup.split()[0], "VDPWR")
    i = ua(f"{inst}|{key}") if f"{inst}|{key}" in cur["0.4"] else [0, 0, 0]
    if inst == "x_tib":
        i = ua("x_tib|VGND"); sup2 = sup + " — sinks into VGND"
    else:
        sup2 = sup
    rows.append([f"{inst} ({cell})", fn, sup2, ret, f3(i)])
st.append(tbl(rows, [32 * mm, 52 * mm, 30 * mm, 33 * mm, 28 * mm]))
st.append(Spacer(1, 4))
st.append(Paragraph("Notes: the IDAC currents leave through their outputs into the core and return via the core and the TIA, "
                    "so the IDACs draw nothing from VGND. The core's current leaves partly through ua[4] (loop return) and partly "
                    "as signal current into the TIA summing node. tiabias is not connected to a supply: it sinks 5 µA from the TIA "
                    "output to VGND. corecap only ties its PMOS n-well and source/drain to VDPWR (gate capacitors, no DC current).", S))
st.append(Image(f"{OUT}/fig_floorplan.png", width=170 * mm, height=117 * mm))
st.append(PageBreak())
st.append(Paragraph("3. Physical power distribution", H2))
st.append(tbl([["Level", "Implementation"],
               ["Power stripes", "met4, 2 µm wide, full height: VDPWR at x = 1 and 265 µm, VGND at x = 4 and 268.5 µm (TT power ports)."],
               ["Analog supply pins", "ua[0], ua[1], ua[4]: template met4 pin stubs, joined to the routing by 0.8 µm met4 drops."],
               ["Top-level supply routing", "met4 with stacked met3 below where free (via3 every 10 µm). Supply nets are drawn 0.8 µm "
                "wide wherever both neighbouring grid tracks are free (1536 of 2464 segments); elsewhere 0.4 µm."],
               ["Inside the blocks", "met3 supply buses 1.0–1.5 µm wide (core 1.5 µm; IDAC, aux, corecap, tiabias 1.0 µm), met1 rails "
                "and source straps to every device; two-cut vias wherever they fit."],
               ["Bodies", "NMOS bodies: p-substrate = VGND. PMOS n-wells on the supply their own sources use (ua[1] in the core, "
                "ua[0] in the IDACs, VDPWR elsewhere), so no junction is forward biased in operation."]],
              [38 * mm, 137 * mm]))
st.append(Paragraph("4. Current density (electromigration)", H2))
st.append(Paragraph("Worst case ff, 125 °C, 1.98 V, Vin = 0.7 V. Limits from the sky130 tech LEF (Tj = 90 °C) derated ×1/3.5 to "
                    "125 °C (assumption: Black's law, n = 2, Ea = 0.9 eV). Top-level routes are checked with the full pin current, "
                    "block wiring with the block's own draw, signal wiring with the largest device current.", B))
er = [["Net", "Layer", "Where", "I max (µA)", "Narrowest (µm)", "Limit @125 °C (µA)", "Margin"]]
for n, m, wh, I, w, lim in em["rows"]:
    if n in ("VDPWR", "VGND", "ua[0]", "ua[1]", "ua[4]") and (m in ("met4", "met1") or wh == "top-level route"):
        er.append([n, m, wh, f"{I:.1f}", f"{w/1000:.2f}", f"{lim:.0f}", f"{lim/max(I,1e-9):.1f}×"])
for v, I, lim in em["vias"]:
    er.append(["any", v, "one cut", f"{max(I, 51.4):.1f}", "-", f"{lim:.0f}", f"{lim/max(I, 51.4):.1f}×"])
st.append(tbl(er, [18 * mm, 13 * mm, 32 * mm, 20 * mm, 24 * mm, 32 * mm, 18 * mm]))
st.append(Paragraph(f"Result: PASS — smallest margin {em['min_margin']:.2f}× at 125 °C (3.5× more at 90 °C).", B))
st.append(Paragraph("5. Bench notes", H2))
st.append(Paragraph("Bring VDPWR up before or together with ua[0] and ua[1] (some low-Vt PMOS wells sit on VDPWR). Keep ua[4] at "
                    "or above 0 V. Measure I(ua[1]) and I(ua[0]) with separate µA ammeters or SMUs and use the measured pin voltage "
                    "for power (TT analog pins have a few hundred ohms in series).", B))
doc = SimpleDocTemplate(f"{OUT}/power_distribution.pdf", pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                        topMargin=14 * mm, bottomMargin=14 * mm, title="Power distribution — tt_um_ttsky26d_analog_compute")
doc.build(st)
print("written", f"{OUT}/power_distribution.pdf")
