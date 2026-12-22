#!/bin/bash
# Layout-versus-schematic of a routed SKY130 block with KLayout and the LVS
# deck of OpenROAD-flow-scripts (platforms/sky130hd/lvs/sky130hd.lylvs):
# transistor netlist extracted from the GDS of scripts/sky130_drc.sh against
# the CDL written by OpenROAD from the routed database.
#   scripts/sky130_lvs.sh BLOCK PNR_DIR
# Output: PNR_DIR/BLOCK.cdl, lvs.lvsdb, lvs.log, lvs_summary.txt
# EXTRA_LEF: hard macros (repository paths, space-separated). They are compared as black boxes
# (pins and connections only; each has its own LVS): a stub circuit per macro with the pins of
# its LEF is written for OpenROAD's CDL and both sides keep the macro as a blank circuit.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
B=$1; D="$(cd "$2" && pwd)"
K="$REPO/synth/sky130/klayout"
PY=${PY:-/tmp/claude-0/orvenv/bin/python}
TOP=$(grep -m1 '^DESIGN ' "$D/$B.def" | awk '{print $2}')
"$PY" - "$REPO" "$D" "$B" "$K" "${EXTRA_LEF:-}" > "$D/cdl.log" 2>&1 <<'PY'
import sys, os, re
repo, d, b, k, xl = sys.argv[1:6]
import openroadpy as o
S = os.path.join(repo, 'synth', 'sky130')
t = o.Tech(); t.readLef(S + '/lef/sky130_fd_sc_hd.tlef'); t.readLef(S + '/lef/sky130_fd_sc_hd_merged.lef')
stubs = []
for f in xl.split():
    t.readLef(os.path.join(repo, f))
    txt = open(os.path.join(repo, f)).read()
    m = re.search(r'^MACRO (\S+)', txt, re.M)
    pins = re.findall(r'^\s*PIN (\S+)', txt, re.M)
    # VNB: the substrate, a pin of every extracted cell (connect_global SUB "VNB" in the deck)
    stubs.append('.SUBCKT %s %s VNB\n.ENDS\n' % (m.group(1), ' '.join(pins)))
open(os.path.join(d, 'macro_stubs.cdl'), 'w').write('\n'.join(stubs))
t.readLiberty(S + '/lib/sky130_fd_sc_hd__tt_025C_1v80.lib')
de = o.Design(t)
de.readDb(os.path.join(d, b + '.odb'))
de.evalTclString('source %s/platform/global_connect.tcl' % S)
de.evalTclString('global_connect')
# Ensure multi-tile hard macro custom supplies (VPP/VNWL/VBLP/VPL) are connected on every macro instance
blk = de.getBlock()
for inst in blk.getInsts():
    if inst.getMaster().isBlock():
        for pname in ('VPP', 'VNWL', 'VBLP', 'VPL', 'VDD', 'VSS', 'VDDQ'):
            it = inst.findITerm(pname)
            net = blk.findNet(pname)
            if it is not None and net is not None and it.getNet() is None:
                it.connect(net)
# (OpenROAD's CDL from stubs without VNB: the instance lines of the macros get VSS for it below)
open(os.path.join(d, 'macro_stubs_novnb.cdl'), 'w').write('\n'.join(x.replace(' VNB\n', '\n', 1) for x in stubs))
de.evalTclString('write_cdl -include_fillers -masters {%s %s} %s' % (os.path.join(k, 'sky130hd.cdl'), os.path.join(d, 'macro_stubs_novnb.cdl'), os.path.join(d, b + '.cdl')))
macros = [re.search(r'^\.SUBCKT (\S+)', x).group(1) for x in stubs]
if macros:
    logical = []                                  # continuation lines (+) joined
    for ln in open(os.path.join(d, b + '.cdl')):
        if ln.startswith('+') and logical:
            logical[-1] += ' ' + ln[1:].strip()
        else:
            logical.append(ln.rstrip('\n'))
    # the substrate on a net of its own, VNB, as the layout extraction has it (the deck has no
    # substrate shape that joins it to VGND through the tap cells): the VNB pin of every cell
    # (from the pin order of sky130hd.cdl) and of every macro
    order = {}
    cur = None
    for ln in open(os.path.join(k, 'sky130hd.cdl')):
        if ln.upper().startswith('.SUBCKT'):
            f = ln.split()
            cur = f[1]
            order[cur] = f[2:]
        elif ln.startswith('+') and cur:          # continuation of the header only
            order[cur] += ln[1:].split()
        else:
            cur = None
    out = []
    for ln in logical:
        f = ln.split()
        if f and f[0].startswith('X') and f[-1] in macros:
            ln = ' '.join(f[:-1] + ['VNB', f[-1]])
        elif f and f[0].startswith('X') and f[-1] in order and 'VNB' in order[f[-1]]:
            i = order[f[-1]].index('VNB')
            if len(f) - 2 == len(order[f[-1]]):
                f[1 + i] = 'VNB'
                ln = ' '.join(f)
        out.append(ln + '\n')
    open(os.path.join(d, b + '.cdl'), 'w').write(''.join(out))
PY
# the CDL of OpenROAD has only the top circuit: append the cell circuits
cat "$D/$B.cdl" "$K/sky130hd.cdl" "$D/macro_stubs.cdl" > "$D/${B}_full.cdl"
BLANK=$(grep -h "^\.SUBCKT" "$D/macro_stubs.cdl" 2>/dev/null | awk '{print $2}' | tr '\n' ' ')
# The deck of OpenROAD-flow-scripts, with one addition: the power-only cells (fill, tap, decap)
# are flattened on both sides before the compare. Fill and tap cells have no devices and
# vanish; the MOS of the decap cells are combined in parallel. Without this the compare of a
# large block stalls on tens of thousands of identical, indistinguishable instances (the
# 174 000-cell channel did not finish in 5 hours).
DECK="$D/sky130hd_lvs.lylvs"
python3 - "$K/sky130hd.lylvs" "$DECK" "$BLANK" <<'PY2'
import sys
s = open(sys.argv[1]).read()
add = """# power-only cells: flattened on both sides (see scripts/sky130_lvs.sh)
["*fill*", "*FILL*", "*tap*", "*TAP*", "*decap*", "*DECAP*"].each do |p|
  netlist.flatten_circuit(p)
  schematic.flatten_circuit(p)
end
"""
for m in sys.argv[3].split():
    # (the CDL reader makes the schematic names upper case)
    add += 'netlist.blank_circuit("%s")\nschematic.blank_circuit("%s")\n' % (m, m.upper())
assert '\nalign\n' in s
s = s.replace('\nalign\n', '\n' + add + 'align\n', 1)
open(sys.argv[2], 'w').write(s)
PY2
klayout -b -rd in_gds="$D/$B.gds" -rd cdl_file="$D/${B}_full.cdl" -rd report_file="$D/lvs.lvsdb" -rd top_cell="$TOP" \
  -rd target_netlist="$D/${B}_extracted.cir" -r "$DECK" > "$D/lvs.log" 2>&1 || true
{ grep -iE "netlists match|don't match|do not match|mismatch|error" "$D/lvs.log" | head -10; } > "$D/lvs_summary.txt"
if [ -f "$REPO/scripts/klayout_lvs_report.py" ]; then
  klayout -b -rd lvsdb="$D/lvs.lvsdb" -r "$REPO/scripts/klayout_lvs_report.py" >> "$D/lvs_summary.txt" 2>&1 || true
fi
grep -q "Congratulations! Netlists match" "$D/lvs.log" && echo "LVS: netlists match" >> "$D/lvs_summary.txt"
cat "$D/lvs_summary.txt"
