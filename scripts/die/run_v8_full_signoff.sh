#!/bin/bash
# Full Tape-Out Sign-Off Suite for build/die_2tile_v8_tapeout
# Runs:
#   1) 3-corner Post-Route OpenSTA (SS/TT/FF) + 12/12 CK->WCK + Dual-Tile macro_pins + macro_tie_check
#   2) GDS stream + enhanced klayout_minarea.py (incl. met3 m3.1 corner bridge)
#   3) Independent silicon_redteam_audit.py (floating/undriven/multi-driven pins, 5nm grid, T21c jumper DRC)
#   4) 136-pad Chip Assembly + implant_close + Top-Level Chip LVS + pad_check
#   5) KLayout zeroarea.rb.drc + pin_label_purposes_overlapping_drawing.rb.drc
#   6) Full Transistor-Level Block LVS (sky130_lvs.sh -> Netlists match!)
#   7) 3-corner Post-Route SDF cvc64 2-Tile Protocol GLS (SS/TT/FF)
set -euo pipefail
REPO=/home/it/OpenHBM3_sky130_tiled
cd "$REPO"
export PY=/home/it/eda_tools/orvenv/bin/python
export PATH="/home/it/eda_tools/bin:$PATH"
export EXTRA_LEF="netlists/sky130/dram_macro/dram_macro_16x16x576.lef netlists/sky130/phy_analog/sst_out.lef netlists/sky130/phy_analog/ct_rx.lef"
export EXTRA_GDS="netlists/sky130/dram_macro/dram_macro_16x16x576.gds.gz netlists/sky130/phy_analog/sst_out.gds.gz netlists/sky130/phy_analog/ct_rx.gds.gz"

D=build/die_2tile_v8_tapeout
CDIR=build/chip_2tile_v8_tapeout
GDIR=build/gls_2tile_v8_tapeout
mkdir -p "$CDIR" "$GDIR"

echo "=== [1/7] 3-CORNER POST-ROUTE STA + CK->WCK + DUAL-TILE MACRO_PINS + MACRO_TIE ==="
for c in ss tt ff; do
  nice -n 15 "$PY" scripts/sky130_flow.py sta dram_die_2tile "$D" --post --corner "$c" --scale 1.0 --threads 6
  nice -n 15 "$PY" scripts/die/ck_edges.py "$D" "$c" > "$D/ck_edges_${c}.txt" 2>&1
done
nice -n 15 "$PY" scripts/die/macro_pins.py "$D" ss 0 > "$D/macro_pins_ss_t0.txt" 2>&1
nice -n 15 "$PY" scripts/die/macro_pins.py "$D" ss 1 > "$D/macro_pins_ss_t1.txt" 2>&1
nice -n 15 "$PY" scripts/die/macro_tie_check.py "$D/dram_die_2tile_pnr.vg" 2 > "$D/macro_tie_post.txt" 2>&1

echo "=== [2/7] GDS STREAM + ENHANCED KLAYOUT MINAREA (m1/m2/m3 CORNERS) ==="
K="$REPO/synth/sky130/klayout"
XL="<lef-files>$REPO/netlists/sky130/dram_macro/dram_macro_16x16x576.lef</lef-files><lef-files>$REPO/netlists/sky130/phy_analog/sst_out.lef</lef-files><lef-files>$REPO/netlists/sky130/phy_analog/ct_rx.lef</lef-files>"
XG=" $REPO/netlists/sky130/dram_macro/dram_macro_16x16x576.gds.gz $REPO/netlists/sky130/phy_analog/sst_out.gds.gz $REPO/netlists/sky130/phy_analog/ct_rx.gds.gz"
sed "s#<lef-files>merged.lef</lef-files>#<lef-files>$REPO/synth/sky130/lef/sky130_fd_sc_hd.tlef</lef-files><lef-files>$REPO/synth/sky130/lef/sky130_fd_sc_hd_merged.lef</lef-files>$XL#" "$K/sky130hd.lyt" > "$D/klayout_tech.lyt"
python3 scripts/die/def_fix.py "$D/dram_die_2tile.def"
nice -n 15 ionice -c 3 klayout -zz -rd design_name=open_hbm3_dram_die_tiled \
  -rd in_def="$D/dram_die_2tile.def" -rd in_files="$K/sky130_fd_sc_hd.gds$XG" \
  -rd seal_file="" -rd out_file="$D/dram_die_2tile_route.gds" \
  -rd tech_file="$D/klayout_tech.lyt" -rd layer_map="" \
  -r "$K/def2stream.py" > "$D/stream.log" 2>&1
nice -n 15 ionice -c 3 klayout -zz -rd in_gds="$D/dram_die_2tile_route.gds" \
  -rd out_gds="$D/dram_die_2tile.gds" -rd top=open_hbm3_dram_die_tiled \
  -r scripts/klayout_minarea.py

echo "=== [3/7] INDEPENDENT SILICON RED-TEAM AUDIT (PINS + 5nm GRID + T21c JUMPER DRC) ==="
nice -n 15 "$PY" scripts/die/silicon_redteam_audit.py "$D" dram_die_2tile | tee "$D/redteam_audit.txt"

echo "=== [4/7] 136-PAD CHIP ASSEMBLY + IMPLANT_CLOSE + TOP-LEVEL CHIP LVS + PAD_CHECK ==="
nice -n 15 ionice -c 3 klayout -b -rd ring=build/padring_2tile/ring.gds -rd block="$D/dram_die_2tile.gds" -rd out="$CDIR/open_hbm3_dram_chip_2tile.gds" -r scripts/die/assemble.py
nice -n 15 ionice -c 3 klayout -b -rd gds="$CDIR/open_hbm3_dram_chip_2tile.gds" -rd out="$CDIR/open_hbm3_dram_chip_2tile.gds" -r scripts/die/implant_close.py
nice -n 15 ionice -c 3 klayout -b -rd gds="$CDIR/open_hbm3_dram_chip_2tile.gds" -rd report="$CDIR/chip_lvs_toplevel.txt" -r scripts/die/chip_lvs.py
nice -n 15 ionice -c 3 klayout -b -rd gds="$CDIR/open_hbm3_dram_chip_2tile.gds" -rd report="$CDIR/pad_check.txt" -r scripts/die/pad_check.py

echo "=== [5/7] KLAYOUT ZERO-AREA & PIN-LABEL OVERLAP FOUNDRY CHECKS ==="
nice -n 15 ionice -c 3 klayout -zz -rd input="$D/dram_die_2tile.gds" -rd report="$D/zeroarea.lyrdb" -r "$K/zeroarea.rb.drc" > "$D/zeroarea.log" 2>&1 || true
nice -n 15 ionice -c 3 klayout -zz -rd input="$D/dram_die_2tile.gds" -rd report="$D/pin_label.lyrdb" -r "$K/pin_label_purposes_overlapping_drawing.rb.drc" > "$D/pin_label.log" 2>&1 || true

echo "=== [6/7] FULL TRANSISTOR-LEVEL BLOCK LVS (sky130_lvs.sh) ==="
nice -n 15 ionice -c 3 bash scripts/sky130_lvs.sh dram_die_2tile "$D"

echo "=== [7/7] 3-CORNER POST-ROUTE SDF + CVC64 2-TILE PROTOCOL GLS ==="
for c in ss tt ff; do
  nice -n 15 "$PY" scripts/die/write_sdf.py "$D" "$c" "$GDIR/dram_die_2tile_${c}.sdf"
done
nice -n 15 "$PY" scripts/die/cvc64_protocol_2tile.py "$D" "$GDIR"

echo "=== V8_FULL_SIGNOFF_PIPELINE_COMPLETE ==="
