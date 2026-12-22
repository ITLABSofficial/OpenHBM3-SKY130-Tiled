#!/bin/bash
# Metal / poly / diffusion density fill of the chip with Magic's SkyWater fill style
# (cif ostyle wafflefill(tiled) of the sky130A tech, as open_pdks scripts/generate_fill.py):
#   scripts/die/fill_magic.sh <chip.gds> <top cell> <out dir>
# The chip is cut into 700 um tiles; every tile is flattened (+1.6 um) and its fill pattern written
# as <top>_fill_pattern_<x>_<y>.gds (fill layers only: 23/28 FOM, 28/28 poly, 56/28 li,
# 36/28 met1, 41/28 met2, 34/28 met3, 51/28 met4, 59/28 met5). scripts/die/merge_fill.py adds them.
set -e
G=$(readlink -f "$1"); T=$2; O=$(readlink -f "$3")
TECH=$(cd "$(dirname "$0")/../.." && pwd)/synth/sky130/magic/sky130A.tech
MAGIC=${MAGIC:-/opt/magic/bin/magic}
mkdir -p "$O"
cat > "$O/fill.tcl" <<TCL
drc off
crashbackups stop
locking disable
tech unlock *
scalegrid 1 2
snap internal
gds rescale false
gds drccheck no
gds read $G
load $T -dereference
select top cell
expand
cif ostyle wafflefill(tiled)
# the tile size after reading the GDS (reading changes the internal grid scale)
box values 0 0 0 0
box size 700um 700um
set stepbox [box values]
set stepwidth [lindex \$stepbox 2]
set stepheight [lindex \$stepbox 3]
select top cell
set fullbox [box values]
set xbase [lindex \$fullbox 0]
set ybase [lindex \$fullbox 1]
set xmax [lindex \$fullbox 2]
set ymax [lindex \$fullbox 3]
set xtiles [expr {int(ceil((\$xmax - \$xbase + 0.0) / \$stepwidth))}]
set ytiles [expr {int(ceil((\$ymax - \$ybase + 0.0) / \$stepheight))}]
cd $O
for {set y 0} {\$y < \$ytiles} {incr y} {
  for {set x 0} {\$x < \$xtiles} {incr x} {
    set xlo [expr \$xbase + \$x * \$stepwidth]
    set ylo [expr \$ybase + \$y * \$stepheight]
    set xhi [expr \$xlo + \$stepwidth]
    set yhi [expr \$ylo + \$stepheight]
    if {\$xhi > \$xmax} {set xhi \$xmax}
    if {\$yhi > \$ymax} {set yhi \$ymax}
    box values \$xlo \$ylo \$xhi \$yhi
    box grow c 1.6um
    puts stdout "tile \$x \$y"
    flush stdout
    flatten -dobox -nolabels ${T}_fill_pattern_\${x}_\$y
    load ${T}_fill_pattern_\${x}_\$y
    property GDS_FILE ""
    select top cell
    erase COMMENT
    box values \$xlo \$ylo \$xhi \$yhi
    paint COMMENT
    gds write ${T}_fill_pattern_\${x}_\$y.gds
    load $T
    cellname delete ${T}_fill_pattern_\${x}_\$y
  }
}
puts stdout "FILL DONE"
quit -noprompt
TCL
"$MAGIC" -dnull -noconsole -T "$TECH" "$O/fill.tcl" > "$O/fill.log" 2>&1
grep -c "^tile" "$O/fill.log"; tail -2 "$O/fill.log"
