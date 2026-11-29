# Verification update — 2026-11-29

This covers power-up, temperature/supply sweeps, current density (EM), redundant vias, unused digital outputs
tied low, and DRC/LVS re-run with the standard SkyWater sky130A rule decks (magic + netgen **and** KLayout).
All results are for the GDS in this commit (`gds/tt_um_ttsky26d_analog_compute.gds`).

## 1. Rule decks used (all from the installed sky130A PDK, open_pdks `7b70722e33c0`)

| Check | Tool | Rule deck (path under `$PDK_ROOT/sky130A/libs.tech/`) | sha256 (first 12) | Result |
|---|---|---|---|---|
| DRC (KLayout, foundry rules: FEOL + BEOL + off-grid) | KLayout 0.30.8 | `klayout/drc/sky130A_mr.drc` (`-rd feol=true beol=true offgrid=true`) | `caf4a6b08cb1` | **0 violations** |
| DRC (magic, `drc(full)` style) | magic 8.3.642 | `magic/sky130A.tech` | `167407611230` | **0** |
| TT precheck (magic DRC + KLayout feol/beol/offgrid/lvtn/hvtp/urpm/pin-label/zero-area, pins, layers, Verilog) | tt-support-tools `21568ef` (contains the lvtn check `7d2d2ef`) | `precheck/tech-files/sky130A_mr.drc` (TT copy, `86e259de63a3`) + the nwell_* decks | — | **pass** |
| LVS (KLayout, from the submitted GDS) | KLayout 0.30.8 | `klayout/lvs/sky130.lvs` (`-rd lvs_sub=VGND convert_subckts=true schematic_simplify=true`) | `5b4ede4bdb47` | **"Congratulations! Netlists match."** — OTA 64/64, combined 24/24, idac 13/13, top 37/37 devices |
| LVS (netgen, magic extraction of the .mag database) | netgen 1.5.319 | `netgen/sky130A_setup.tcl` | `7a33f3f54fab` | **Circuits match uniquely** |
| LVS (netgen, magic extraction of the submitted GDS) | netgen 1.5.319 | `netgen/sky130A_setup.tcl` | `7a33f3f54fab` | **Circuits match uniquely** |

Scripts: `layout/scripts/klayout_checks.sh` (KLayout DRC, TT precheck, KLayout LVS),
`layout/top/lvs_top.sh` (netgen on the .mag), `layout/top/lvs_gds.sh` (netgen on the GDS).

**Reference netlist preparation (what is *not* plain "GDS in, netlist in").** The reference is the xschem
netlist of the top schematic. These documented, mechanical edits are applied (`lvs_top.sh`, `klvs_ref.py`):
1. 0 V ammeter sources (`Vmeas`) in the schematic are shorted (they have no layout).
2. The OTA IP's NMOS/resistor bodies, drawn to a global `GND` in its schematic, are written as its `GNDA`
   port (the p-substrate) — the same mapping the IP's own LVS uses.
3. Pin names: `ui[]→ui_in[]`, `uio[]→uio_in[]`, `uo[]→uo_out[]`.
4. The 24 unused outputs (`uo_out`, `uio_out`, `uio_oe`) are tied to VGND in the layout, so extraction merges
   them into VGND; they are removed from the reference port list and **the extractor's shorted-port list is
   asserted to be exactly these 24 pins to VGND** (any other port short fails LVS).
5. KLayout only: unit suffixes on W/L/AD/AS/PD/PS (xschem writes µm numbers, KLayout reads SI), and MIM caps
   written as the deck's `sky130_fd_pr__model__cap_mim` with A/P (the deck compares A and P), terminal order
   (bottom met3, top capm).

LVS caught a real defect during this work: the new VGND tie of `uo_out[0]` crossed the route of `uio_in[2]`
(code_c bit 2), shorting it to ground. DRC cannot see this (merged metal is legal). Fixed by reserving the
tie-pin drop columns in the router; LVS is clean afterwards.

## 2. Why CI was green while the submission precheck reported a DRC error

`.github/workflows/gds.yaml` runs `TinyTapeout/tt-gds-action/precheck@ttsky26d`, which checks out
**tt-support-tools `main` at run time**. The `nwell_lvtn` check (lvtn must be enclosed by nwell ≥ 0.38 µm) was
added to tt-support-tools on **2026-11-23** (`7d2d2ef`). Our CI runs of 2026-11-18 used the older tools and do
not run it (their logs list feol/beol/offgrid/urpm/pin-label/zero-area only), so they passed. A precheck made
after 2026-11-23 (the submission) ran the new check and found the 5 lvtn violations in `results.md`.
They were fixed on 2026-11-27 (`a380a3b`); every CI run since then includes `nwell_lvtn` and passes. The only
failed run after that (`46095355693`) failed in the `viewer` job (timeout), not in precheck.

## 3. Unused digital outputs tied to ground

`uo_out[7:0]`, `uio_out[7:0]`, `uio_oe[7:0]` are routed to VGND on met4 (router `TIE_LOW`, drop columns reserved).
This matches `src/project.v` (`assign ... = 0`) and the TT recommendation. `uio_oe = 0` keeps the bidirectional
pads as inputs. Verified by the LVS shorted-port assertion above.

## 4. Power-up (`layout/top/stab/powerup.py`, results `powerup/results.txt`)

Every node starts at 0 V (`uic`, no nodeset). 20 cases: ramps 0.1/1/10/100 µs; simultaneous, VDPWR first,
ua[0]/ua[1] first, vt0 and Vin late; corners tt/ss/ff/sf/fs; −40/27/85 °C; Vin 0.1/0.4/0.7; two code sets;
0/10/100 pF load; schematic and PEX-C.

* Every case settles to the **same operating point as the seeded DC solution** (all 12 with a reference agree to
  ≤ 0.2 mV); no latch-up, no wrong state, no residual oscillation (p-p ≤ 0.06 mV).
* Peak inrush (1 µs ramp): VDPWR ≤ 415 µA, ua[1] ≤ 326 µA, ua[0] ≤ 26 µA (100 µs ramp: 131 / 70 / 22 µA).
* Reverse supply current during sequencing ≤ 4.2 µA (ua[0] when VDPWR comes up first) — junction/charge
  transients, harmless.

## 5. Temperature / supply sweep (`layout/top/pex/temp_sweep.py`, table `pex/results/temp_sweep.md`)

Same testbench as report table T4 (codes a=b=0000, c=1111). 37 runs, none failed. Summary (tt, 1.8 V):

| T (°C) | Vout @0.1 / 0.4 / 0.7 V | k1 | k2 | P(ua[1]) @0.7 V | I(ua[0]) | I(VDPWR) @0.7 V |
|---|---|---|---|---|---|---|
| −40 | 0.631 / 0.978 / 1.431 | 0.870 | 0.587 | 69.8 µW | 11.9 µA | 100.7 µA |
| 27 | 0.600 / 0.995 / 1.481 | 1.073 | 0.501 | 76.8 µW | 15.5 µA | 115.1 µA |
| 125 | 0.562 / 1.003 / 1.508 | 1.302 | 0.352 | 84.3 µW | 21.2 µA | 136.1 µA |

* PEX-RC tracks the schematic within 2.6 mV at every temperature (and at ss/−40, ff/125).
* **Temperature dependence of the coefficients is large**: k1 +50 %, k2 −40 % from −40 to 125 °C (translinear
  core: the IDAC currents and V_T-scaled loops are not temperature compensated). Calibrate at the operating
  temperature or characterise over T on silicon.
* At VDD = 1.62 V the output compresses (Vout@0.7 = 1.26 V at −40 °C, k2 = 0.17): low-supply headroom limit.

## 6. Current density / electromigration

Limits: sky130 tech LEF (`sky130_fd_sc_hd__nom.tlef`, Tj = 90 °C): met1/met2 2.8 mA/µm, met3/met4 6.8 mA/µm,
mcon 0.36 mA, via1 0.29 mA, via2/via3 0.48 mA per cut. Derated to 125 °C by ×1/3.5 (Black, n = 2, Ea = 0.9 eV —
an assumption, the PDK gives no derating). No li1/licon limit is published in the PDK.

Currents: worst case ff, 125 °C, 1.98 V, Vin 0.7 V, flat PEX operating point (every transistor's Id):
* pins: VDPWR 143 µA, ua[1] 51 µA, ua[0] 23 µA, VGND total ≈ 210 µA;
* any signal net ≤ 42.6 µA, any single device ≤ 49 µA;
* any one block draws ≤ 67 µA from one supply (VGND into the TIA OTA).

| Worst element | Current bound | Limit @125 °C | Margin |
|---|---|---|---|
| single via1 into a block (supply) | 67 µA | 83 µA | 1.24× (≥ 2.5× where the via is doubled) |
| min-width met1/met2 (0.14 µm), signal | 49 µA | 112 µA | 2.3× |
| met3/met4 0.4 µm routes, supply | 210 µA | 777 µA | 3.7× |
| 2 µm met4 stripes | 210 µA | 3.9 mA | 18× |

At 90 °C every margin is ×3.5 larger. **Passes**; the conservative bound assumes the full current of a
net flows through one via and one minimum-width segment.

## 7. Redundant vias

`layout/lib/viadouble.py` stretches each single-cut contact by one cut pitch so magic generates a second cut.
A direction is accepted only if the new geometry plus the layer's minimum spacing touches nothing but the
via's own metal, stays ≥ 0.6 µm inside the cell outline and ≥ 1.5 µm from pins; anything the magic DRC still
flags is dropped automatically (`runmagic.build`, `scripts/viadouble_mag.py`, top level in `route.py`).
Applied to all generated blocks, the OTA IP (original kept as `*.mag.orig`) and the top-level via3.

Single-cut connections in the full-chip GDS (`layout/top/via_audit/via_audit.py`):

| layer | before | after |
|---|---|---|
| licon (poly/diff) | 285 | 255 |
| mcon | 289 | 61 |
| via1 | 1106 | 168 |
| via2 | 394 | 122 |
| via3 | 229 | 12 |
| **total** | **2303** | **618 (−73 %)** |

**Stitching of the stacked met3/met4 runs reduced (2026-11-29, later):** the top-level met3 laid under met4 wires
was previously stitched with a via3 on every 1 µm grid node (3183 top-level via3). It is now stitched only at
both ends of each run and every 10 µm (`STITCH` in `route.py`): 983 top-level via3, still ≥ 2 cuts per run.
(The other 8725 via3 cuts in the GDS are the MIM-capacitor top-plate contact arrays inside `passives`.)
Estimated route resistance rises slightly (VGND ≈ 92 Ω, VDPWR ≈ 57 Ω), i.e. < 20 mV at the worst-case
210 µA — negligible. DRC (KLayout + magic), TT precheck, KLayout LVS and both netgen LVS re-run: all clean.

Remaining singles are where a second cut does not fit without a rule violation or touching another net
(dense OTA areas, gate contacts next to diffusion, pin landings). Diffusion contacts were not touched
(extending them would change device S/D geometry).

## 8. Dangling interconnect removed

Each block's met3 port bus used to be drawn over the full block height so the top-level router could tap it
anywhere; most of that metal ran past the last connection. Buses now span only their own connections
(min. 2 µm for the met3 area rule and a via3 landing); where a landing node on the bus is taken, the router
extends the bus to the nearest free node only if the extension clears all other block geometry.
Supporting changes: via3 landing pads on buses are bus-width (no notches), the passives block moved up 1.5 µm
to widen the channel above the TIA OTA, and the code-bit lines split their run between met3 and met4
(antenna ratio is per layer).

* ~3,630 µm of dangling met3 removed; full-chip met3 area 7,597 → 5,931 µm² (−22 %).
* Router check: 0 route ends that are not a pin, block connection or stripe.
* GDS check (`layout/top/via_audit/stub_check.py`): no floating metal; no wire runs more than 2.0 µm past its
  last via on any layer (was up to the full block height, ~137 µm in the core).
* Magic DRC 0, KLayout DRC 0, TT precheck pass, antenna 0, netgen LVS (.mag and GDS) and KLayout LVS match.

## 9. 20 Hz transient, wide supplies, per-net EM, team names

**20 Hz transient** (`layout/top/pex/tran20hz.py`; schematic and the re-extracted PEX-RC; 5 corners at 27 °C,
ss/−40 °C, ff/125 °C; 10 pF load). Large signal Vin = 0.4 ± 0.3 V (full 0.1–0.7 V range), small signal 0.4 ± 10 mV:
* no oscillation: Vout spectral content above 1 kHz is 0 in every case;
* rising vs falling half-cycle (hysteresis) ≤ 0.27 mV post-layout;
* small-signal gain at 20 Hz 1.470 vs static slope 1.471 (PEX-RC, tt);
* the output follows the static transfer curve: fitted k0/k1/k2 of the 20 Hz output (tt, PEX-RC 0.488 / 1.069 /
  0.495) match the DC values; swing 0.60–1.48 V at tt, 0.58–1.53 V at ff/125 °C, 0.64–1.42 V at ss/−40 °C.

**Supply routing widened**: top-level supply nets (VDPWR, VGND, ua[0], ua[1], ua[4]) are drawn 0.8 µm wide wherever
both neighbouring grid tracks are free (1536 of 2464 segments), and the analog supply pin drops are 0.8 µm.

**Electromigration, per net** (`layout/top/em/em_check.py`, report `em_report.txt`): worst case ff/125 °C/1.98 V,
currents from the extracted netlist, widths from KLayout net extraction of the GDS. Smallest margin 1.6× at 125 °C
(single via1 cut at the largest block draw, 51 µA); top-level VGND route 3.5×, VDPWR 5.1×. **PASS.**

**Power distribution** document: `docs/power/power_distribution.pdf` (per-block supply, return and current).

**Team names** "MADHAV LPCAS" / "PRANAY ADITYA" in met4 block capitals (0.75 µm pixels, no corner-only contacts)
in the largest empty rectangle of the die (x 204.5–264, y 207.5–223.5 µm), which is a routing blockage.

All checks after these changes: magic DRC 0, KLayout DRC 0, TT precheck pass, antenna 0, netgen LVS (.mag, GDS)
and KLayout LVS match; no floating metal and no stray wires outside the name box.

## 10. Not done

* PEX was **not** re-extracted after the via additions and output ties (they only lower via resistance and
  add VGND metal; the power-up/temperature PEX runs use the extraction of 2026-11-28).
* Monte Carlo (mismatch) still not run.
