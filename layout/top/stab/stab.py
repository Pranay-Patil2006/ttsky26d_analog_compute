#!/usr/bin/env python3
"""I->V (I_V_conv) loop stability: AC loop gain (break at OTA VINP, replica-OTA input load) + 5 ns transient kick.
usage: stab.py TAG [key=val ...]   keys: rz (ohm, nulling R in series with Miller MIM), cc (pF extra Miller),
       cf (pF across R_f), corner (tt/ss/ff/sf/fs), temp, vin, load (pF on ua[2]), mode (ac|tran|both)
"""
import os, re, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(f"{HERE}/../../..")
NET = f"{ROOT}/xschem/netlists/tt_um_ttsky26d_analog_compute.subckt.spice"
LIB = "/foss/pdks/sky130A/libs.tech/combined/sky130.lib.spice"
tag = sys.argv[1]; P = dict(rz=0, cc=0, cf=0, rzL=0, cfW=0, riso=0, risoL=0, coW=0, ibW=0, ib=0, ibL=4, codes="", corner="tt", temp=27, vin=0.3, load=0, mode="both", net=NET)
for a in sys.argv[2:]:
    k, v = a.split("=", 1); P[k] = v if k in ("corner", "mode", "net", "codes") else float(v)
W = f"{HERE}/work"; os.makedirs(W, exist_ok=True)
txt = open(P["net"]).read()
m = re.search(r"\.subckt I_V_conv .*?\.ends", txt, re.S); body = m.group(0)
NS = []
def variant(brk):
    b = body
    if P["rz"]:
        b = b.replace("XC2 v_out net1", "XC2 v_out ncz"); b = b.replace(".ends", f"Rz ncz net1 {P['rz']}\n.ends"); NS.append("v(x1.x6.ncz)=0.67")
    if P["cc"]:
        b = b.replace(".ends", f"Ccx v_out {'ncz' if P['rz'] else 'net1'} {P['cc']}p\n.ends")
    if P["rzL"]:   # real nulling resistor: xhigh_po 1.41 um wide, length rzL um
        b = b.replace("XC2 v_out net1", "XC2 v_out ncz")
        b = b.replace(".ends", f"XRz ncz net1 GND sky130_fd_pr__res_xhigh_po_1p41 L={P['rzL']} mult=1\n.ends"); NS.append("v(x1.x6.ncz)=0.67")
    if P["cfW"]:   # real feedback MIM across R_f, cfW x cfW um
        b = b.replace(".ends", f"XCf v_out i_in sky130_fd_pr__cap_mim_m3_1 W={P['cfW']} L={P['cfW']} MF=1\n.ends")
    if P["cf"]:
        b = b.replace(".ends", f"Cfx v_out i_in {P['cf']}p\n.ends")
    if P["risoL"]:  # real isolation resistor (xhigh_po 1.41 um, length risoL)
        hdr, rest = b.split("\n", 1)
        rest = re.sub(r"\bv_out\b", "vo_i", rest)
        b = hdr + "\n" + rest.replace(".ends", f"XRiso vo_i v_out GND sky130_fd_pr__res_xhigh_po_1p41 L={P['risoL']} mult=1\n.ends"); NS.append("v(x1.x6.vo_i)=0.85")
    if P["riso"]:  # isolation resistor: loop closes on internal node vo_i, pin driven through riso
        hdr, rest = b.split("\n", 1)
        rest = re.sub(r"\bv_out\b", "vo_i", rest)
        b = hdr + "\n" + rest.replace(".ends", f"Riso vo_i v_out {P['riso']}\n.ends"); NS.append("v(x1.x6.vo_i)=0.85")
    if P["ibW"]:   # class-A bias sink on the TIA output node (vo_i if isolated), gate = MN_TAIL_BIAS
        node = "vo_i" if (P["risoL"] or P["riso"]) else "v_out"
        b = b.replace(".ends", f"Vibm {node} ibd 0\nXMb ibd MN_TAIL_BIAS GND GND sky130_fd_pr__nfet_01v8 L={P['ibL']} W={P['ibW']} nf=1 m=1\n.ends")
    if P["ib"]:    # ideal class-A sink (uA)
        node = "vo_i" if (P["risoL"] or P["riso"]) else "v_out"
        b = b.replace(".ends", f"Ib {node} GND {P['ib']}u\n.ends")
    if P["coW"]:   # on-chip output MIM (pin side of Riso) to GND: guarantees a minimum load
        b = b.replace(".ends", f"XCo v_out GND sky130_fd_pr__cap_mim_m3_1 W={P['coW']} L={P['coW']} MF=1\n.ends")
    if brk:   # break the loop at the OTA's non-inverting input; replica OTA follower keeps the i_in load
        b = b.replace("x1 VDD VDD vref net1 i_in MN_TAIL_BIAS GND", "x1 VDD VDD vref net1 xb MN_TAIL_BIAS GND")
        b = b.replace(".ends", "Lbrk i_in xb 1e9\nCinj xb inj 1\nVinj inj 0 dc 0 ac 1\n"
                      "xrep VDD VDD nrep nrep i_in mnrep GND Rail_to_Rail_IP_OP_OTA_with_Intrenal_Bias\n.ends")
        NS.extend(["v(x1.x6.xb)=0.48", "v(x1.x6.nrep)=0.48", "v(x1.x6.mnrep)=0.48"])
    return txt[:m.start()] + b + txt[m.end():]
TB = f"""
.options method=gear reltol=1e-4 rshunt=1e12 gminsteps=0
.temp {P['temp']}
Vdp VDPWR 0 1.8
Vgn VGND 0 0
Ra ua0 0 dc 1.8
Rc ua1 0 dc 1.8
Vg ua4 0 0
Vvt0 vt0 0 0.7
Cl vout 0 {P['load']}p
.nodeset v(vout)=0.85 v(x1.MN_TAIL_BIAS)=0.48 v(x1.x6.net1)=0.67 v(x1.x1_i_v_out)=0.48
X1 VGND VGND VGND VGND VDPWR VDPWR VDPWR VDPWR n1 n2 n3 n4 o0 o1 o2 o3 o4 o5 o6 o7 nclk nrst nena ua4 vt0 VGND VGND VGND VGND VDPWR vin ua1 ua0 VGND vout tt_um_ttsky26d_analog_compute
""".replace("Ra ua0 0 dc 1.8", "Va ua0 0 1.8").replace("Rc ua1 0 dc 1.8", "Vc ua1 0 1.8")
if P["codes"]:
    a_, b_, c_ = P["codes"].split(",")
    L = lambda x: "VDPWR" if x == "1" else "VGND"
    bb = " ".join(L(x) for x in b_); cc = " ".join(L(x) for x in c_); aa = " ".join(L(a_[i]) for i in (0, 3, 1, 2))
    TB = re.sub(r"X1 .*", f"X1 {bb} {cc} n1 n2 n3 n4 o0 o1 o2 o3 o4 o5 o6 o7 nclk nrst nena ua4 vt0 {aa} VDPWR vin ua1 ua0 VGND vout tt_um_ttsky26d_analog_compute", TB)
res = {}
variant(False); TB = TB.replace(".nodeset v(vout)", ".nodeset " + " ".join(sorted(set(NS))) + " v(vout)")
if P["mode"] in ("ac", "both"):
    f = f"{W}/{tag}_ac.spice"; out = f"{W}/{tag}_ac.txt"
    open(f, "w").write(f".lib {LIB} {P['corner']}\n" + variant(True).split(".end\n")[0] if False else
        f".lib {LIB} {P['corner']}\n.include {W}/{tag}_ac_net.spice\n{TB}Vin vin 0 {P['vin']}\n"
        f".control\nsave all\nop\nprint v(vout) v(x1.x6.net1) v(x1.mn_tail_bias)" + (" i(v.x1.x6.vibm)" if P["ibW"] else "") + "\nac dec 50 1 1G\nlet T = (0 - v(x1.x1_i_v_out))/v(x1.x6.xb)\n"
        f"wrdata {out} mag(T) cph(T)\n.endc\n.end\n")
    open(f"{W}/{tag}_ac_net.spice", "w").write(variant(True))
    subprocess.run(["ngspice", "-b", f], stdout=open(f"{W}/{tag}_ac.log", "w"), stderr=subprocess.STDOUT)
    import math
    rows = [list(map(float, l.split())) for l in open(out) if l.strip() and not l.startswith(" fr")]
    fr = [r[0] for r in rows]; mg = [20 * math.log10(max(r[1], 1e-30)) for r in rows]; ph = [r[3] * 180 / math.pi for r in rows]
    # unwrap phase
    for i in range(1, len(ph)):
        while ph[i] - ph[i - 1] > 180: ph[i] -= 360
        while ph[i] - ph[i - 1] < -180: ph[i] += 360
    ph0 = ph[0]; ph = [p - (round(ph0 / 360) * 360) for p in ph]
    res["A0_dB"] = round(mg[0], 1)
    ugf = next((i for i in range(1, len(mg)) if mg[i - 1] > 0 >= mg[i]), None)
    if ugf:
        res["UGF_MHz"] = round(fr[ugf] / 1e6, 3); res["PM_deg"] = round(180 + ph[ugf], 1)
    pc = next((i for i in range(1, len(ph)) if ph[i - 1] > -180 >= ph[i]), None)
    if pc:
        res["GM_dB"] = round(-mg[pc], 1); res["f180_MHz"] = round(fr[pc] / 1e6, 3)
if P["mode"] in ("tran", "both"):
    f = f"{W}/{tag}_tr.spice"; out = f"{W}/{tag}_tr.txt"
    open(f"{W}/{tag}_tr_net.spice", "w").write(variant(False))
    open(f, "w").write(f".lib {LIB} {P['corner']}\n.include {W}/{tag}_tr_net.spice\n{TB}"
                       f"Vin vin 0 pwl(0 {P['vin']} 10u {P['vin']} 10.05u {P['vin'] + 0.01})\n"
                       f".control\nsave all\ntran 5n 30u\nwrdata {out} v(vout) i(Vdp)\n.endc\n.end\n")
    subprocess.run(["ngspice", "-b", f], stdout=open(f"{W}/{tag}_tr.log", "w"), stderr=subprocess.STDOUT)
    rows = [list(map(float, l.split())) for l in open(out) if l.strip() and not l.startswith(" t")]
    def pp(a, b):
        v = [r[1] for r in rows if a <= r[0] <= b]; return round((max(v) - min(v)) * 1e3, 1), round(sum(v) / len(v), 4)
    res["pp_2_10u_mV"], res["vout_8_10u"] = pp(8e-6, 10e-6)[0], pp(8e-6, 10e-6)[1]
    res["pp_25_30u_mV"], res["vout_25_30u"] = pp(25e-6, 30e-6)
print(tag, P["corner"], P["temp"], "vin", P["vin"], res)
