#!/bin/bash
# Design-rule check of a routed SKY130 block with KLayout and the SKY130 DRC
# deck of OpenROAD-flow-scripts (platforms/sky130hd/drc/sky130hd.lydrc):
# DEF + cell GDS -> GDS, then the deck on the GDS.
#   scripts/sky130_drc.sh BLOCK PNR_DIR      (PNR_DIR/BLOCK.def from sky130_flow.py pnr)
#   TILED=1 scripts/sky130_drc.sh ch build/sky_ch_p   (large blocks)
# Output: PNR_DIR/BLOCK.gds (with the min-area patches), BLOCK_route.gds (without), drc.lyrdb, drc_summary.txt
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
B=$1; D="$(cd "$2" && pwd)"
K="$REPO/synth/sky130/klayout"
TOP=$(grep -m1 '^DESIGN ' "$D/$B.def" | awk '{print $2}')
# tech file with the LEF files of this flow
# EXTRA_LEF / EXTRA_GDS: abstracts and layouts of hard macros (space-separated, repository paths)
XL=""; for f in ${EXTRA_LEF:-}; do XL="$XL<lef-files>$REPO/$f</lef-files>"; done
XG=""; for f in ${EXTRA_GDS:-}; do XG="$XG $REPO/$f"; done
sed "s#<lef-files>merged.lef</lef-files>#<lef-files>$REPO/synth/sky130/lef/sky130_fd_sc_hd.tlef</lef-files><lef-files>$REPO/synth/sky130/lef/sky130_fd_sc_hd_merged.lef</lef-files>$XL#" \
  "$K/sky130hd.lyt" > "$D/klayout_tech.lyt"
klayout -zz -rd design_name="$TOP" -rd in_def="$D/$B.def" -rd in_files="$K/sky130_fd_sc_hd.gds$XG" -rd seal_file="" \
  -rd out_file="$D/$B.gds" -rd tech_file="$D/klayout_tech.lyt" -rd layer_map="" -r "$K/def2stream.py" > "$D/stream.log" 2>&1
grep -E "ERROR|All LEF cells|orphan" "$D/stream.log" | head -5
# metal pieces below the minimum area (left by the router at stacked vias) completed in the GDS
mv "$D/$B.gds" "$D/${B}_route.gds"
klayout -zz -rd in_gds="$D/${B}_route.gds" -rd out_gds="$D/$B.gds" -rd top="$TOP" -r "$REPO/scripts/klayout_minarea.py" | tee "$D/minarea.log"
# TILED=1: the deck in tiled mode (bounded memory; a full chip in deep mode needed more than 14 GB)
DECK="$K/sky130hd.lydrc"
if [ "${TILED:-0}" = 1 ]; then
  sed -e 's/^tiles(1000.um)/tiles(500.um)/' -e 's/^deep$/# deep (tiled mode)/' -e 's/^threads(4)/threads(2)/' "$K/sky130hd.lydrc" > "$D/sky130hd_tiled.lydrc"
  DECK="$D/sky130hd_tiled.lydrc"
fi
klayout -zz -rd in_gds="$D/$B.gds" -rd report_file="$D/drc.lyrdb" -r "$DECK" > "$D/drc_klayout.log" 2>&1
python3 - "$D/drc.lyrdb" > "$D/drc_summary.txt" <<'PY'
import re, sys, collections
t = open(sys.argv[1]).read()
items = re.findall(r'<item>.*?<category>\'?([^<\']+)\'?</category>', t, re.S)
c = collections.Counter(items)
print('DRC violations: %d' % sum(c.values()))
for k, v in c.most_common():
    print('  %-40s %d' % (k, v))
PY
cat "$D/drc_summary.txt"
