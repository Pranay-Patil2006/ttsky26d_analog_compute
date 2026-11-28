# Stability analysis and fix (2026-11-28)

Scripts (all ngspice, sky130A):

| Script | What it does |
|---|---|
| `stab.py TAG [k=v ...]` | AC loop gain of the I->V (TIA) loop, broken at the OTA's non-inverting input with a 1 GH / 1 F DC-preserving break; a replica OTA follower keeps the input-capacitance load on `i_in`. Options add the compensation parts as ideal (`rz`, `cc`, `cf`, `riso`, `ib`) or real PDK devices (`rzL`, `cfW`, `risoL`, `coW`, `ibW`/`ibL`), and set `corner`, `temp`, `vin`, `load` (pF on ua[2]), `codes` (a,b,c; 1 = off). Reports DC gain, UGF, phase margin, gain margin. `mode=tran` instead runs the 5 ns transient with a 10 mV Vin step at 10 us. |
| `core_var.py` | Same transient on a netlist copy with compensation variants for the core input loops (`pcap`, `mim`, `mill`, `tcap`). |
| `final_tran.py` | Final check on the *unmodified* netlists: the xschem schematic or the full-chip PEX-RC (`layout/top/pex/tt_um_pex_rc.spice`). |

## Root causes (two independent oscillators)

1. **I->V TIA loop** (OTA -> output PMOS XM27 -> R_f -> OTA input): phase margin -34 deg, UGF 12.6 MHz.
   The Miller MIM alone puts a right-half-plane zero inside the loop bandwidth; R_f (29.6 kOhm) with the OTA input
   capacitance adds a feedback pole near 3 MHz; any load capacitance on the pin moves the output pole in; and at low
   core output current (e.g. code_a off, Vin 0.1 V; ~1 uA through R_f) XM27 goes subthreshold and its gm collapses.
2. **Translinear-core input loops** (x1_ix_sq, x1_iz_sq, x1_ix_lin, x1_iz_lin): each input is a flipped-voltage-
   follower-type local loop (cascode XM1, gate vt0 -> high-impedance input node fed by an L=7 PMOS -> foot XM18 ->
   shared source node net1 -> XM1) with two slow poles and no compensation. It oscillates at 0.4-4.4 MHz, up to
   1.6 V p-p internally, **even with the TIA loop broken** (that is why every earlier TIA-only fix "almost" worked).

## Fix (in the schematic and the layout)

| Part | Value | Where | Purpose |
|---|---|---|---|
| R2 (I_V_conv) | xhigh_po L=32 (~47 kOhm) | series with the Miller MIM C2 | nulling resistor: LHP zero instead of RHP zero |
| C3 (I_V_conv) | MIM 16x16 (~0.5 pF) | across R_f | cancels the R_f x C_in feedback pole |
| R3 (I_V_conv) | xhigh_po L=7 (~10 kOhm) | internal node vo_i -> pin ua[2] | isolates pin/board capacitance from the loop |
| C4 (I_V_conv) | MIM 22x22 (~1 pF) | ua[2] to GND | guarantees a minimum load (0 pF external is the worst case otherwise) |
| M28 (I_V_conv) | nfet W10 L1 x20, gate MN_TAIL_BIAS (~5 uA) | vo_i to GND | class-A bias: XM27 never runs out of current/gm |
| MCC0-3 (top) | pfet W16 L4 x8 each (~4.4 pF) | gate on each core input net, S/D/well VDPWR | dominant pole for the four input loops |

DC transfer is unchanged: the OTA still holds i_in at vref, so Vout = vref + I*R_f; R3 carries only the pin current
(high-impedance measurement assumed: a 1 MOhm scope adds 1 % error through R3).

## Final verification (unmodified netlists, final_tran.py)

```
sch_aoff_v01 sch tt 27 vin 0.1 codes 1111,0000,1111 load 0p | Vout 0.5074 -> 0.5107 V | p-p before step 0.0 mV, 20-30us 0.271 mV
sch_boff_v07 sch tt 27 vin 0.7 codes 0000,1111,0000 load 0p | Vout 1.5823 -> 1.5821 V | p-p before step 0.0 mV, 20-30us 0.0 mV
sch_ff-40_v07 sch ff -40 vin 0.7 codes 0000,0000,1111 load 0p | Vout 1.4377 -> 1.4548 V | p-p before step 0.0 mV, 20-30us 0.0 mV
sch_l20_v03 sch tt 27 vin 0.3 codes 0000,0000,1111 load 20p | Vout 0.8532 -> 0.8669 V | p-p before step 0.0 mV, 20-30us 0.0 mV
sch_ss85_v01 sch ss 85 vin 0.1 codes 0000,0000,1111 load 0p | Vout 0.5842 -> 0.5968 V | p-p before step 0.0 mV, 20-30us 0.147 mV
sch_tt_v01 sch tt 27 vin 0.1 codes 0000,0000,1111 load 0p | Vout 0.6000 -> 0.6116 V | p-p before step 0.0 mV, 20-30us 0.129 mV
sch_tt_v03 sch tt 27 vin 0.3 codes 0000,0000,1111 load 0p | Vout 0.8532 -> 0.8669 V | p-p before step 0.0 mV, 20-30us 0.0 mV
sch_tt_v07 sch tt 27 vin 0.7 codes 0000,0000,1111 load 0p | Vout 1.4816 -> 1.4992 V | p-p before step 0.0 mV, 20-30us 0.0 mV
pexrc_aoff_v01 pexrc tt 27 vin 0.1 codes 1111,0000,1111 load 0p | Vout 0.5156 -> 0.5107 V | p-p before step 4.659 mV, 20-30us 0.283 mV
pexrc_ff-40_v07 pexrc ff -40 vin 0.7 codes 0000,0000,1111 load 0p | Vout 1.4354 -> 1.4524 V | p-p before step 0.326 mV, 20-30us 0.0 mV
pexrc_l20_v03 pexrc tt 27 vin 0.3 codes 0000,0000,1111 load 20p | Vout 0.8529 -> 0.8667 V | p-p before step 1.302 mV, 20-30us 0.001 mV
pexrc_ss85_v01 pexrc ss 85 vin 0.1 codes 0000,0000,1111 load 0p | Vout 0.5903 -> 0.5962 V | p-p before step 5.782 mV, 20-30us 0.295 mV
pexrc_tt_v01 pexrc tt 27 vin 0.1 codes 0000,0000,1111 load 0p | Vout 0.6030 -> 0.6117 V | p-p before step 4.496 mV, 20-30us 0.198 mV
pexrc_tt_v03 pexrc tt 27 vin 0.3 codes 0000,0000,1111 load 0p | Vout 0.8530 -> 0.8667 V | p-p before step 1.253 mV, 20-30us 0.001 mV
pexrc_tt_v07 pexrc tt 27 vin 0.7 codes 0000,0000,1111 load 0p | Vout 1.4794 -> 1.4968 V | p-p before step 0.63 mV, 20-30us 0.001 mV
```
