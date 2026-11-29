#!/bin/bash
# KLayout sign-off on the submitted GDS:
#  1. PDK KLayout DRC deck   $PDK_ROOT/sky130A/libs.tech/klayout/drc/sky130A_mr.drc  (feol + beol + offgrid)
#  2. Tiny Tapeout precheck  (tt-support-tools precheck.py: magic DRC + KLayout feol/beol/offgrid/lvtn/hvtp/urpm/...)
#  3. PDK KLayout LVS deck   $PDK_ROOT/sky130A/libs.tech/klayout/lvs/sky130.lvs via run_lvs.py
ROOT=$(cd "$(dirname "$0")/../.." && pwd); TOP=tt_um_ttsky26d_analog_compute; PDK_ROOT=${PDK_ROOT:-/foss/pdks}
O=$ROOT/layout/klayout; mkdir -p $O; GDS=$ROOT/gds/$TOP.gds
KD=$PDK_ROOT/sky130A/libs.tech/klayout
echo "== 1. KLayout DRC (PDK deck sky130A_mr.drc, feol+beol+offgrid)"
klayout -b -r $KD/drc/sky130A_mr.drc -rd input=$GDS -rd top_cell=$TOP -rd report=$O/drc_pdk.lyrdb \
        -rd feol=true -rd beol=true -rd offgrid=true -rd thr=16 > $O/drc_pdk.log 2>&1
python3 - $O/drc_pdk.lyrdb <<'PY'
import sys, xml.etree.ElementTree as ET, collections
t = ET.parse(sys.argv[1]).getroot(); c = collections.Counter(i.findtext("category").strip("'") for i in t.iter("item"))
print("   violations:", sum(c.values()), dict(c))
PY
echo "== 2. Tiny Tapeout precheck"
TT_TOOLS=${TT_TOOLS:-/tmp/tt-new} bash $ROOT/layout/scripts/precheck_local.sh > $O/precheck.log 2>&1; grep -E "Precheck (passed|failed)|FAIL|ERROR" $O/precheck.log | head
echo "== 3. KLayout LVS (PDK deck sky130.lvs)"
python3 $ROOT/layout/scripts/klvs_ref.py $ROOT/layout/top/lvs/ref.spice $O/ref_klayout.spice
# run the PDK deck directly (the PDK's run_lvs.py wrapper resolves the deck path wrongly in this install)
(cd $O && klayout -b -r $KD/lvs/sky130.lvs -rd input=$GDS -rd top_cell=$TOP -rd schematic=$O/ref_klayout.spice \
   -rd report=$O/lvs.lvsdb -rd target_netlist=$O/extracted.cir -rd lvs_sub=VGND -rd convert_subckts=true -rd thr=16 -rd run_mode=deep \
   -rd spice_net_names=true -rd spice_comments=false -rd scale=false -rd verbose=false -rd schematic_simplify=true \
   -rd net_only=false -rd top_lvl_pins=false -rd combine=false -rd purge=false -rd purge_nets=false > $O/lvs.log 2>&1)
grep -i -E "Congratulations|ERROR|don't match|do not match|netlists match|mismatch" $O/lvs.log | tail -5
