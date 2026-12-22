#!/bin/bash
# Sign-off part A of a routed die (after scripts/sky130_flow.py pnr): STA in every corner at the
# release clock and the speed bins, constraint audit, pad-level I/O timing, supply IR drop and
# EM with the real pad sources, coupling of the sensitive nets, floating-input scan, then the
# decap thinning for the density limit.  D=build/sky_dieN bash scripts/die/signoff_a.sh
set -u
cd "$(dirname "$0")/../.."
D=${D:?D=build/sky_dieN}; PY=${PY:-/tmp/claude-0/orvenv/bin/python}; O=$D/signoff; mkdir -p $O
for sc in 0.9 0.8; do
  for c in ss tt ff; do
    $PY scripts/sky130_flow.py sta dram_die $D --corner $c --post --scale $sc > $O/sta_${c}_x$sc.log 2>&1 &
  done
  wait
done
# the release clock (WCK 5 ns) last: sta_*_post.json hold it
for c in ss tt ff; do $PY scripts/sky130_flow.py sta dram_die $D --corner $c --post > $O/sta_${c}.log 2>&1 & done
wait
for c in ss tt ff; do $PY scripts/die/sta_audit.py $D $c > $O/sta_audit_$c.log 2>&1 & done
wait
for c in tt ss ff; do $PY scripts/die/io_timing.py $D $c > $O/io_$c.log 2>&1 & done
wait
for c in tt ss ff; do IO_SCALE=0.8 $PY scripts/die/io_timing.py $D $c > $O/io_${c}_x0.8.log 2>&1 & done
wait
# IR / EM: 2.5 mA per output stage (nominal) and 5 mA (every lane driving a 1). Run tt and ss in parallel.
(
  ODT_MA=0 $PY scripts/die/ir_pads.py $D tt 0.2 2.5 > $O/ir_tt_2p5.log 2>&1
  cp $D/irpads_tt.json $O/irpads_tt_2p5mA.json
  for n in VDD VSS VDDQ VPP VNWL VBLP VPL; do python3 scripts/die/em_vias.py $D/dram_die.def $n $D/irpads_${n}_tt.em; done > $O/em_tt.txt 2>&1
) &
(
  ODT_MA=${ODT_WC:-3.9} $PY scripts/die/ir_pads.py $D ss 0.2 5.0 > $O/ir_ss_term.log 2>&1
  cp $D/irpads_ss.json $O/irpads_ss_term.json
  python3 scripts/die/em_vias.py $D/dram_die.def VSS $D/irpads_VSS_ss.em > $O/em_ss_term.txt 2>&1
  ODT_MA=0 $PY scripts/die/ir_pads.py $D ss 0.2 5.0 > $O/ir_ss_5.log 2>&1
  cp $D/irpads_ss.json $O/irpads_ss_5mA.json
  for n in VDD VSS VDDQ; do python3 scripts/die/em_vias.py $D/dram_die.def $n $D/irpads_${n}_ss.em; done > $O/em_ss.txt 2>&1
) &
(
  python3 scripts/die/coupling.py $D/dram_die.spef '^vref$' '^u_core\.ck$' '^u_core\.u_dig\.g_lane\[0\]\.u_en\.wck$' > $O/coupling.txt 2>&1
  python3 scripts/die/elmore.py $D/dram_die.spef vref >> $O/coupling.txt 2>&1
) &
(
  python3 scripts/gls/prep_netlist.py $D/dram_die_pnr.vg $O/gl.v > $O/float.txt
  python3 scripts/gls/float_check.py $O/gl.v synth/sky130/lib/sky130_fd_sc_hd__tt_025C_1v80.lib \
    netlists/sky130/dram_macro/dram_macro_16x16x576.lef netlists/sky130/phy_analog/sst_out.lef netlists/sky130/phy_analog/ct_rx.lef >> $O/float.txt 2>&1
) &
for c in ss ff; do $PY scripts/gls/write_sdf.py $D $c $O/die_$c.sdf > $O/sdf_$c.log 2>&1 & done
wait
$PY scripts/die/decap_thin.py $D 3 400,0,3800,815 > $O/decap.log 2>&1 && $PY scripts/die/decap_thin.py $D 3 0,0,400,2790 >> $O/decap.log 2>&1
echo SIGNOFF_A_DONE
