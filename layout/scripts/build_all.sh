#!/bin/bash
# Full rebuild: blocks (with redundant vias) -> OTA redundant vias -> top route (+via3 doubling) -> assembly.
# Top-level via3 additions that the full-chip magic DRC flags are written to mag/via3_reject.txt and the
# route is repeated until the chip is DRC clean.
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd $ROOT
for c in tiabias combined idac_universal aux passives corecap; do (cd layout/blocks/$c && python3 gen.py > out/gen.log 2>&1) & done; wait
for c in tiabias combined idac_universal aux passives corecap; do echo "$c: $(tail -1 layout/blocks/$c/out/viadouble.log)"; done
python3 layout/scripts/viadouble_mag.py xschem/ip/rail_to_rail_ota/layout/mag/Rail_to_Rail_IP_OP_OTA_with_Intrenal_Bias.mag | grep -v "^polycont"
rm -f mag/via3_reject.txt; touch mag/via3_reject.txt
for it in 1 2 3 4 5; do
  python3 layout/top/route.py > layout/top/route.log 2>&1
  grep -E "via3 doubling|nets:" layout/top/route.log
  (cd mag && magic -dnull -noconsole -rcfile /foss/pdks/sky130A/libs.tech/magic/sky130A.magicrc build_top_routed.tcl > build.log 2>&1)
  grep DRC_COUNT mag/build.log
  n=$(python3 - <<'PY'
import json, sys
sys.path.insert(0, "layout/lib"); import viadouble
add = [("via3", (a, b), [(g[0], tuple(g[1])) for g in geo]) for a, b, geo in json.load(open("mag/via3_added.json"))]
errs = []
for l in open("mag/top.drc"):
    why, xy = l.split("|", 1); errs.append((why, tuple(float(t) * 1000 for t in xy.split())))
bad = viadouble.blame(errs, add) if errs else set()
with open("mag/via3_reject.txt", "a") as f:
    for c in bad: f.write(f"{c[0]} {c[1]}\n")
print(len(errs) if not bad and errs else len(bad))
PY
)
  c=$(grep DRC_COUNT mag/build.log | awk '{print $2}')
  [ "$c" = "0" ] && break
  echo "rejecting $n top-level via3 additions"
done
