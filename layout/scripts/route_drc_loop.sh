#!/bin/bash
# Top-level route + assembly, repeated until magic DRC is clean (rejecting flagged via3 additions).
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd $ROOT
rm -f mag/via3_reject.txt; touch mag/via3_reject.txt
for it in 1 2 3 4 5; do
  python3 layout/top/route.py > layout/top/route.log 2>&1
  (cd mag && magic -dnull -noconsole -rcfile ${PDK_ROOT:-/foss/pdks}/sky130A/libs.tech/magic/sky130A.magicrc build_top_routed.tcl > build.log 2>&1)
  c=$(grep DRC_COUNT mag/build.log | awk '{print $2}')
  echo "iter $it: $(grep -E 'nets:|dangling|wide' layout/top/route.log | tr '\n' ' ') DRC $c"
  [ "$c" = 0 ] && exit 0
  python3 - <<'PY'
import json, sys
sys.path.insert(0, "layout/lib"); import viadouble
add = [("via3", (a, b), [(g[0], tuple(g[1])) for g in geo]) for a, b, geo in json.load(open("mag/via3_added.json"))]
errs = [(l.split("|",1)[0], tuple(float(t)*1000 for t in l.split("|",1)[1].split())) for l in open("mag/top.drc")]
bad = viadouble.blame(errs, add)
open("mag/via3_reject.txt","a").write("".join(f"{c[0]} {c[1]}\n" for c in bad)); print("reject", len(bad), "errors", len(errs)); [print(" ", e) for e in errs[:6]]
PY
done
exit 1
