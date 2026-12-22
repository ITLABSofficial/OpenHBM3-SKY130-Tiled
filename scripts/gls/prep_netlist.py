#!/usr/bin/env python3
"""Gate-level simulation netlist from the routed die netlist: the fill, tap, decap and antenna-diode
instances (no logic, about 340 000 of the 370 000 instances) removed.
  python scripts/gls/prep_netlist.py <dram_die_pnr.vg> <out.v>
"""
import re
import sys

# instance names: the flat netlist's escaped names (\u_core.u_dig.x ) carry the hierarchy dots,
# which the SDF annotation of the simulator reads as hierarchy; '.', '[' and ']' -> '_' in the
# instance names here and in the SDF (scripts/gls/sdf_names.py), nets unchanged
INST = re.compile(r'^(\s*\w+\s+)\\(\S+)(\s*\()')


def flat(n):
    return re.sub(r'[.\[\]]', '_', n)


DROP = re.compile(r'^\s*sky130_fd_sc_hd__(fill|tapvpwrvgnd|decap|diode)_\d+\s')


def main():
    src, dst = sys.argv[1], sys.argv[2]
    out, skip, n_drop, n_keep = [], False, 0, 0
    for ln in open(src):
        if skip:
            if ln.rstrip().endswith(';'):
                skip = False
            continue
        if DROP.match(ln):
            n_drop += 1
            skip = not ln.rstrip().endswith(';')
            continue
        if re.match(r'^\s*sky130_fd_sc_hd__\w+\s', ln):
            n_keep += 1
        m = INST.match(ln)
        if m and not ln.lstrip().startswith(('input', 'output', 'inout', 'wire', 'module')):
            ln = m.group(1) + flat(m.group(2)) + ln[m.end(2):]
        out.append(ln)
    open(dst, 'w').write(''.join(out))
    print('%s: %d logic cells kept, %d fill / tap / decap / diode removed' % (dst, n_keep, n_drop))


if __name__ == '__main__':
    main()
