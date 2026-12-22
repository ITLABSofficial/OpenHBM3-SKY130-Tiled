#!/bin/bash
# Sign-off part C (after scripts/die/post_pnr.sh has assembled build/chip/open_hbm3_dram_chip.gds):
# top-level LVS, pad-ring bus audit of the assembled chip, metal fill, density in 700 um windows
# inside the pad ring, seal ring, the final DRC of the sealed + filled GDS (KLayout MPW precheck
# deck with the off-grid checks), pad openings and fill keep-outs.  F=build/fillN bash scripts/die/signoff_c.sh
set -u
cd "$(dirname "$0")/../.."
F=${F:?F=build/fillN}; mkdir -p $F
C=build/chip/open_hbm3_dram_chip.gds
klayout -b -rd gds=$C -rd report=$F/chip_lvs_toplevel.txt -r scripts/die/chip_lvs.py > $F/chip_lvs.log 2>&1 &
klayout -b -rd gds=$C -rd report=$F/ring_rails.txt -r scripts/die/ring_rails.py > $F/ring_rails.log 2>&1 &
wait
klayout -b -rd gds=$C -rd out=$F/chip_filled.gds -r scripts/die/fill_klayout.py > $F/fill.log 2>&1
klayout -b -rd gds=$F/chip_filled.gds -rd core=220 -rd report=$F/density_filled_core.txt -r scripts/die/density.py > $F/density.log 2>&1
klayout -b -rd chip=$F/chip_filled.gds -rd seal=netlists/sky130/die/advSeal_6um_gen.gds \
        -rd out=$F/open_hbm3_dram_chip_final.gds -r scripts/die/seal.py > $F/seal.log 2>&1
rm -f $F/chip_filled.gds
THR=2 bash scripts/dram_macro/drc.sh $F/open_hbm3_dram_chip_final.gds open_hbm3_dram_chip_sealed > $F/final_drc_summary.txt 2>&1
klayout -b -rd gds=$F/open_hbm3_dram_chip_final.gds -rd report=$F/pad_check.txt -r scripts/die/pad_check.py > $F/pad_check.log 2>&1
echo SIGNOFF_C_DONE
