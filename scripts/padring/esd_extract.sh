#!/bin/bash
# Magic extraction of the signal pad cell (devices and parasitic C), for spice/sky130/esd_pad.sp:
#   scripts/padring/esd_extract.sh [cell]      (needs build/padring/io.gds from merge_io.py)
C=${1:-sky130_ef_io__analog_esd_pad}; R=$(cd "$(dirname "$0")/../.." && pwd); D=$R/build/esd; mkdir -p "$D"
cat > "$D/x.tcl" <<TCL
crashbackups stop
gds read $R/build/padring/io.gds
load $C
select top cell
flatten esdflat
load esdflat
select top cell
port makeall
extract style ngspice(si)
extract all
ext2spice cthresh 0.01
ext2spice -o $D/$C.spice
quit -noprompt
TCL
cd "$D" && ${MAGIC:-/opt/magic/bin/magic} -dnull -noconsole -T "$R/synth/sky130/magic/sky130A.tech" x.tcl > x.log 2>&1
grep -E "^X|P_PAD" "$D/$C.spice"
