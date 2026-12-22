#!/usr/bin/env python3
"""Remove empty special-wire statements ('+ ROUTED ;' with no shapes) from a DEF: KLayout's DEF
reader then took the next net's name as a coordinate (die22: the VDDQ net, an empty SWire next to
the ring of floorplan.vddq_ring).   python scripts/die/def_fix.py <def>   (in place)"""
import re
import sys

p = sys.argv[1]
lines = open(p).read().split('\n')
out, n = [], 0
for ln in lines:
    if re.match(r'^\s*\+ ROUTED\s*;\s*$', ln):
        out[-1] = out[-1].rstrip() + ' ;'
        n += 1
        continue
    out.append(ln)
open(p, 'w').write('\n'.join(out))
print('def_fix: %d empty special wires removed' % n)
