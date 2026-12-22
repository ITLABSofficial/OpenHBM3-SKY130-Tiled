#!/bin/bash
# Magic antenna check (antennacheck, sky130A extract style: the antenna rules of the SkyWater
# tech file) of a block GDS with its real cell layouts (standard cells and the macros' own
# transistors, which the LEF-based check of OpenROAD cannot see: the macro LEFs have no antenna
# areas).  As OpenLane's Magic antenna step: extract without parasitics, then antennacheck.
#   scripts/die/magic_antenna.sh <block.gds> <top cell> <work dir>
set -e
G=$(readlink -f "$1"); T=$2; W=$3
TECH=$(cd "$(dirname "$0")/../.." && pwd)/synth/sky130/magic/sky130A.tech
MAGIC=${MAGIC:-/opt/magic/bin/magic}
mkdir -p "$W"; cd "$W"
cat > ant.tcl <<TCL
crashbackups stop
gds flatglob *__via*
gds flatglob VIA_*
gds read $G
load $T
select top cell
extract do local
extract no capacitance
extract no coupling
extract no resistance
extract no adjust
extract all
antennacheck debug
antennacheck
quit -noprompt
TCL
$MAGIC -dnull -noconsole -T "$TECH" ant.tcl > ant.log 2>&1 || echo "magic rc=$?" >> ant.log
grep -c -i 'antenna violation' ant.log > ant_count.txt || true
echo MAGIC_ANT_DONE >> ant.log
