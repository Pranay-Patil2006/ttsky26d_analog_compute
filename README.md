![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg)

# Analog polynomial compute core — `tt_um_ttsky26d_analog_compute`

| Name | Institution | Email |
| :--- | :--- | :--- |
| [**Pranay Arvind Patil**](https://www.linkedin.com/in/pranay-arvind-patil/) | IIT Gandhinagar | [pranay.patil@iitgn.ac.in](mailto:pranay.patil@iitgn.ac.in) |
| **Aditya Baderia** | IIT Gandhinagar | [aditya.baderia@iitgn](mailto:aditya.baderia@iitgn) |
| [**Nithin P**](https://www.linkedin.com/in/nithin-purushothama-70664727b/) | IIT Gandhinagar | [nithinpurushothama@gmail.com](mailto:nithinpurushothama@gmail.com) |
| [**Prof. Madhav Pathak**](https://iitgn.ac.in/faculty/ee/fac-madhav) | IIT Gandhinagar | [madhav.pathak@iitgn.ac.in](mailto:madhav.pathak@iitgn.ac.in) |

---

A continuous-time analog circuit that evaluates a programmable quadratic

$$V_{out} \approx k_0 + k_1 V_{in} + k_2 V_{in}^2$$

on a Tiny Tapeout **ttsky26d** 2x2 analog tile (SkyWater sky130A, 1.8 V). There is no clock and no ADC: the
input voltage is turned into a current, squared and scaled by MOS translinear loops, and turned back into a voltage.
Three 4-bit current DACs set k0, k1 and k2.

## How it works

| Block | Schematic | What it does |
|---|---|---|
| V→I converter | `xschem/blocks/V_I_complete.sch` | OTA + degenerated PMOS pair, Vin (0.1–0.7 V) → current Ix |
| Translinear core | `xschem/blocks/combined.sch` | linear branch (Ix) and squarer (Ix²/Iy), biased from vt0 ≈ 0.7 V |
| IDACs (×3) | `xschem/blocks/idac_universal.sch` | 4-bit active-low binary PMOS DACs for k1 (code_a), k2 (code_b), k0 (code_c) |
| I→V converter | `xschem/blocks/I_V_conv.sch` | transimpedance amplifier, R_IV = 28.3 kΩ, reference = on-chip 0.48 V |

The OTAs are the rail-to-rail OTA in `xschem/ip/rail_to_rail_ota` (with its own layout and verification).

## Pins

| Pin | Use |
|---|---|
| `ua[0]` | 1.8 V supply of the three IDACs only — I(ua[0]) is the IDAC current |
| `ua[1]` | 1.8 V supply of the translinear core only — I(ua[1]) is the core current |
| `ua[2]` | Vout |
| `ua[3]` | Vin, 0.1–0.7 V |
| `ua[4]` | ground return of the translinear loops only |
| `ua[5]` | vt0, ~0.7 V external bias |
| `ui_in[3:0]` | code_a (k1), active low |
| `ui_in[7:4]` | code_b (k2), active low |
| `uio_in[3:0]` | code_c (k0), active low, 1111 = off |
| `VDPWR` / `VGND` | 1.8 V / ground for the OTAs, bias and output stage |
| `uo_out`, `uio_out`, `uio_oe` | unused, tied to VGND |

The supplies are split so the core power can be measured on its own: P_core = 1.8 V × I(ua[1]).
Bring VDPWR up before or together with ua[0]/ua[1], and keep ua[4] at or above 0 V.

## Results (simulation, tt, 27 °C, 1.8 V, codes a=b=0000, c=1111)

| | Vout @ 0.1 / 0.4 / 0.7 V | k0 | k1 | k2 |
|---|---|---|---|---|
| schematic | 0.600 / 0.995 / 1.481 | 0.485 | 1.073 | 0.501 |
| post-layout (RC) | 0.600 / 0.994 / 1.478 | 0.485 | 1.075 | 0.493 |

* Core power 9–77 µW over the input range; IDACs ~15 µA; VDPWR ~50–115 µA.
* Stable: TIA phase margin ≥ 69° over corners, −40…85 °C, 0–100 pF load.
* Starts up correctly from 0 V for every supply order and ramp tested.
* −40…125 °C: k1 changes by about +50 % and k2 by −40 % — calibrate at the operating temperature.
* Output saturates at ~1.61–1.64 V for strong code_b/code_c settings.

## Layout and sign-off

Every block is generated from Python (`layout/blocks/<block>/gen.py`, on `layout/lib`), placed and routed by
`layout/top/route.py`, and assembled in magic. `layout/scripts/build_all.sh` rebuilds everything.

| Check | Deck | Result |
|---|---|---|
| DRC, KLayout | PDK `sky130A_mr.drc` (FEOL+BEOL+off-grid) | 0 |
| DRC, magic | PDK `sky130A.tech`, `drc(full)` | 0 |
| LVS, KLayout | PDK `sky130.lvs` on the GDS | match |
| LVS, netgen | PDK `sky130A_setup.tcl` (.mag and GDS) | match |
| Antenna | magic | 0 |
| Tiny Tapeout precheck | tt-support-tools | pass |

```bash
layout/scripts/build_all.sh        # blocks -> top route -> GDS
layout/scripts/klayout_checks.sh   # KLayout DRC, TT precheck, KLayout LVS
layout/top/lvs_top.sh              # netgen LVS
```

## Documents

* [docs/LAYOUT_VERIFICATION_REPORT.md](docs/LAYOUT_VERIFICATION_REPORT.md) — circuit, layout, pre/post-layout tables
* [docs/VERIFICATION_2026-11-29.md](docs/VERIFICATION_2026-11-29.md) — rule decks, power-up, temperature, EM, vias
* [layout/top/stab/README.md](layout/top/stab/README.md) — stability analysis and compensation
* [docs/info.md](docs/info.md) — Tiny Tapeout datasheet page
* [docs/TAPEOUT_DESIGN_DOC.md](docs/TAPEOUT_DESIGN_DOC.md) — original design notes

## License

Apache-2.0, see [LICENSE](LICENSE).
