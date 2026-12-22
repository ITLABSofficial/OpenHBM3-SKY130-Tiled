#!/bin/bash
# After the die place & route (build/sky_die/pnr.json): three-corner STA, the block GDS with its
# macros (scripts/sky130_drc.sh, block DRC), block LVS with the macros as black boxes
# (scripts/sky130_lvs.sh), the chip assembly with the pad ring (scripts/die/assemble.py) and the
# chip DRC (sky130A_mr.drc). Logs in build/rc_logs/die_post_*.log.
set -u
cd "$(dirname "$0")/../.."
D=${DIE_DIR:-${D:-build/sky_die}}; L=build/rc_logs; PY=${PY:-/tmp/claude-0/orvenv/bin/python}
export EXTRA_LEF="netlists/sky130/dram_macro/dram_macro_16x16x576.lef netlists/sky130/phy_analog/sst_out.lef netlists/sky130/phy_analog/ct_rx.lef"
# MACRO_GDS: another build of the DRAM macro with the same LEF (e.g. build/dram_macro/fullst)
export EXTRA_GDS="${MACRO_GDS:-netlists/sky130/dram_macro/dram_macro_16x16x576.gds.gz} netlists/sky130/phy_analog/sst_out.gds.gz netlists/sky130/phy_analog/ct_rx.gds.gz"
# the routed netlist must drive every macro input (die22 r4 had IN / INB on tie cells, SEAM_AUDIT F8)
python3 scripts/die/macro_tie_check.py $D/dram_die_pnr.vg $D/macro_tie_check.txt || { echo "post_pnr: macro inputs tied, stop"; exit 1; }
for c in tt ss ff; do
  # (skipped when this corner's STA of the same routed database is there already)
  [ $D/sta_${c}_post.json -nt $D/pnr.json ] && continue
  $PY scripts/sky130_flow.py sta dram_die $D --corner $c --post > $L/die_post_sta_$c.log 2>&1 &
done
python3 scripts/die/def_fix.py $D/dram_die.def
TILED=1 scripts/sky130_drc.sh dram_die $D > $L/die_post_drc.log 2>&1
wait
[ "${SKIP_CHECKPOINT:-0}" = 1 ] || scripts/checkpoint.sh "(die sta + block drc)"
scripts/sky130_lvs.sh dram_die $D > $L/die_post_lvs.log 2>&1 &
mkdir -p build/chip
klayout -b -rd ring=${RING:-build/padring_die/ring.gds} -rd block=$D/dram_die.gds -rd out=build/chip/open_hbm3_dram_chip.gds \
  -r scripts/die/assemble.py > $L/die_post_assemble.log 2>&1
# implant gaps between abutting macros (sst_out at a 76 um pitch: psdm 0.335 um apart)
klayout -b -rd gds=build/chip/open_hbm3_dram_chip.gds -rd out=build/chip/open_hbm3_dram_chip.gds -r scripts/die/implant_close.py >> $L/die_post_assemble.log 2>&1
scripts/dram_macro/drc.sh build/chip/open_hbm3_dram_chip.gds open_hbm3_dram_chip > $L/die_post_chipdrc.log 2>&1
wait
[ "${SKIP_CHECKPOINT:-0}" = 1 ] || scripts/checkpoint.sh "(die lvs + chip drc)"
echo DONE >> $L/die_post_assemble.log
