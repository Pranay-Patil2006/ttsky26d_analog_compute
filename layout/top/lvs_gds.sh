#!/bin/bash
# Independent full-chip LVS from the submitted GDS (gds/<top>.gds), not from the magic .mag database.
# Reference netlist = layout/top/lvs/ref.spice written by lvs_top.sh (run that first).
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd); D=$ROOT/layout/top/lvs_gds; TOP=tt_um_ttsky26d_analog_compute
PDK_ROOT=${PDK_ROOT:-/foss/pdks}
mkdir -p $D; cd $D; rm -f *.ext
cat > ext.tcl <<TCL
gds flatglob *__example_*
gds read $ROOT/gds/$TOP.gds
load $TOP
select top cell
extract path $D
extract all
ext2spice lvs
ext2spice -p $D -o $D/layout.spice
quit -noprompt
TCL
magic -dnull -noconsole -rcfile $PDK_ROOT/sky130A/libs.tech/magic/sky130A.magicrc ext.tcl > extract.log 2>&1
grep -c "electrically shorted" extract.log | sed 's/^/shorted-port lines: /'
netgen -batch lvs "layout.spice $TOP" "$ROOT/layout/top/lvs/ref.spice $TOP" $PDK_ROOT/sky130A/libs.tech/netgen/sky130A_setup.tcl lvs_report.txt > netgen.log 2>&1 || true
grep -E "Final result" lvs_report.txt | tail -1
