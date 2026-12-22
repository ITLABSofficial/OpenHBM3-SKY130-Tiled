#!/usr/bin/env python3
"""Wire delays of an SDF into the gate-level netlist, for Icarus Verilog.

Icarus 12 annotates IOPATH delays and ignores INTERCONNECT entries without a warning (a two-buffer
test: the 0.1 ns IOPATHs applied, a 0.7 ns INTERCONNECT between them did not), so every timed GLS ran
without wire delays (docs/SEAM_AUDIT.md F30; die34 SS: up to 2.25 ns per wire, 0.7 ns on a DQ capture
path). This inserts, in front of every cell input pin that has an INTERCONNECT entry of at least
--min ps, a buf primitive with that entry's rise / fall delay (the typical field, which
scripts/gls/sdf_names.py sets to the corner's max or min), and rewrites the pin to the delayed net.
A buf is an inertial delay: it passes the value at time 0 like any net and drops pulses shorter than
the wire (die34: every wire other than VREF's < 0.9 ns, against 2.5 ns half periods of WCK).
A pin with several sources (three-state nets) takes the top-level port's entry if it has one, else the
largest (scripts/gls/sdf_lib.read_wires; die34: they differ by 19 ps at most).
Left out: entries whose sink is a top-level port (the bench's pad models take those), and the array
macro's inout data-line pins DL / DLB (a one-way delay would cut the macro's read drive).

  python scripts/gls/sdf_wires.py <die_gl.v> <die_<c>_n.sdf> <out.v> [--min 1]"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sdf_lib import read_wires  # noqa: E402

args = sys.argv[1:]
mn = 1.0
if '--min' in args:
    i = args.index('--min')
    mn = float(args[i + 1])
    del args[i:i + 2]
gl, sdf, out = args

wires, n_ent, n_multi = read_wires(sdf, mn)
by_inst = {}
for (inst, pin), d in wires.items():
    if not re.match(r'DLB?\d+$', pin):
        by_inst.setdefault(inst, {})[pin] = d

src = open(gl).read()
inst_re = re.compile(r'^(\s*)(\w+)\s+(\\?\S+)\s*\((.*?)\);', re.M | re.S)
pin_re = re.compile(r'\.(\w+)\s*\(\s*(.*?)\s*\)(?=\s*[,)]|\s*$)', re.S)
wire_decls = []
buf_insts = []


def fix(m):
    ind, cell, name, body = m.group(1), m.group(2), m.group(3), m.group(4)
    want = by_inst.get(name.lstrip('\\').strip())
    if not want:
        return m.group(0)

    def pfix(pm):
        pin, net = pm.group(1), pm.group(2)
        if pin not in want or not net:
            return pm.group(0)
        r, f = want[pin]
        dn = 'sdfw_%d' % len(wire_decls)
        wire_decls.append('  wire %s;\n' % dn)
        buf_insts.append('  buf #(%.3f, %.3f) %s_i (%s, %s );\n' % (r, f, dn, dn, net))
        return '.%s(%s)' % (pin, dn)
    return '%s%s %s (%s);' % (ind, cell, name, pin_re.sub(pfix, body))


txt = inst_re.sub(fix, src)
# Declare all sdfw_* wires at the top of the module (before instances) for iverilog 14+ strict decl-before-use
mh = re.search(r'^\s*module\b.*?;', txt, re.M | re.S)
ins_pos = mh.end() if mh else 0
txt = txt[:ins_pos] + '\n' + ''.join(wire_decls) + txt[ins_pos:]
k = txt.rfind('endmodule')
hdr = '// wire delays from %s inserted by scripts/gls/sdf_wires.py (delays in ns)\n`timescale 1ns/1ps\n' % os.path.basename(sdf)
open(out, 'w').write(hdr + txt[:k] + ''.join(buf_insts) + txt[k:])
print('sdf_wires: %d INTERCONNECT entries (%d sink pins with several sources), %d >= %.1f ps, %d pins delayed'
      % (n_ent, n_multi, len(wires), mn, len(wire_decls)))
