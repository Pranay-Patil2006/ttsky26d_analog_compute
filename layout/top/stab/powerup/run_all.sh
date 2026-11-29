#!/bin/bash
cd "$(dirname "$0")/.."
run(){ python3 powerup.py "$@" 2>&1 | grep -v "Reference value"; }
export -f run
{
python3 final_tran.py ref_tt sch tt 27 0.4 1000,1000,1000 10
for v in 0.1 0.7; do python3 final_tran.py ref_v$v sch tt 27 $v 1000,1000,1000 10; done
python3 final_tran.py ref_codes sch tt 27 0.4 0110,1011,0101 10
for c in ss ff sf fs; do python3 final_tran.py ref_$c sch $c 27 0.4 1000,1000,1000 10; done
} > powerup/ref.txt &
cat > powerup/jobs.txt <<J
s_fast sch tt 27 0.4 1000,1000,1000 0.1 sim 10
s_1us sch tt 27 0.4 1000,1000,1000 1 sim 10
s_100us sch tt 27 0.4 1000,1000,1000 100 sim 10
s_vdp sch tt 27 0.4 1000,1000,1000 1 vdp_first 10
s_ua sch tt 27 0.4 1000,1000,1000 1 ua_first 10
s_vt0 sch tt 27 0.4 1000,1000,1000 1 vt0_late 10
s_v01 sch tt 27 0.1 1000,1000,1000 1 sim 10
s_v07 sch tt 27 0.7 1000,1000,1000 1 sim 10
s_codes sch tt 27 0.4 0110,1011,0101 1 sim 10
s_ss sch ss 27 0.4 1000,1000,1000 1 sim 10
s_ff sch ff 27 0.4 1000,1000,1000 1 sim 10
s_sf sch sf 27 0.4 1000,1000,1000 1 sim 10
s_fs sch fs 27 0.4 1000,1000,1000 1 sim 10
s_cold sch tt -40 0.4 1000,1000,1000 1 sim 10
s_hot sch tt 85 0.4 1000,1000,1000 1 sim 10
s_ss_cold_ua sch ss -40 0.1 1000,1000,1000 10 ua_first 100
s_noload sch tt 27 0.4 1000,1000,1000 1 sim 0
p_1us pexc tt 27 0.4 1000,1000,1000 1 sim 10
p_ua pexc tt 27 0.4 1000,1000,1000 1 ua_first 10
p_ss_cold sch ss -40 0.7 1000,1000,1000 1 sim 10
J
xargs -P 8 -L 1 bash -c 'run "$@"' _ < powerup/jobs.txt > powerup/results.txt
wait
