#!/usr/bin/env python3
"""Antenna gate areas of a hard macro's input pins, from its LVS netlist, into a copy of its LEF.

The macro LEFs of the die (array macro, SST output stage, CT_RX receiver) carry no ANTENNAGATEAREA,
so OpenROAD's check_antennas does not check a net whose only gates are inside a macro (every row
select into the array's word-line drivers, every SST leg gate). This sums, for each top-level port
of the macro's subcircuit, the gate area W x L of every transistor whose gate is on that port
(through the subcircuit hierarchy), and writes the LEF with `ANTENNAGATEAREA <um2> ;` in each pin
that has gates. Diffusion areas are not added: a net driven only by a macro output then counts as
unprotected, which keeps the check conservative.

  python scripts/die/macro_antenna_lef.py <netlist.spice[.gz]> <top subckt> <in.lef> <out.lef>"""
import gzip
import re
import sys
from collections import defaultdict

sp, top, lef_in, lef_out = sys.argv[1:5]
op = gzip.open if sp.endswith('.gz') else open
subs, cur, last = {}, None, None
for raw in op(sp, 'rt'):
    line = raw.rstrip('\n')
    if line.startswith('+') and last is not None:           # continuation line
        last.extend(line[1:].split())
        continue
    a = line.split()
    if not a or a[0].startswith('*'):
        last = None
        continue
    k = a[0].lower()
    if k == '.subckt':
        cur = subs[a[1]] = dict(ports=[p for p in a[2:] if '=' not in p], dev=[])
        last = cur['ports']
    elif k == '.ends':
        cur, last = None, None
    elif cur is not None and k[0] in 'mx':
        cur['dev'].append(a)
        last = a


def num(v):
    v = v.lower().rstrip('m') if v.lower().endswith('um') else v.lower()
    sc = {'u': 1.0, 'n': 1e-3, 'p': 1e-6, 'm': 1e3}
    if v[-1] in sc:
        return float(v[:-1]) * sc[v[-1]]
    return float(v) * 1e6                                   # plain number: metres


memo = {}


def gate_area(name):
    """gate area (um2) on each port of subckt 'name'"""
    if name in memo:
        return memo[name]
    s = subs[name]
    ports = set(s['ports'])
    res = defaultdict(float)
    for a in s['dev']:
        if a[0][0] in 'mM':
            p = {kv.split('=')[0].lower(): kv.split('=')[1] for kv in a[5:] if '=' in kv}
            g = a[2]
            if g in ports and 'w' in p and 'l' in p:
                mult = float(p.get('m', 1)) * float(p.get('mult', 1))
                res[g] += num(p['w']) * num(p['l']) * mult
        else:
            pos = [t for t in a[1:] if '=' not in t]
            child, nets = pos[-1], pos[:-1]
            if child not in subs:
                continue
            ca = gate_area(child)
            for cp, n in zip(subs[child]['ports'], nets):
                if n in ports and ca.get(cp):
                    res[n] += ca[cp]
    memo[name] = res
    return res


area = gate_area(top)
out, pin, n = [], None, 0
for line in open(lef_in):
    out.append(line)
    a = line.split()
    if a[:1] == ['PIN']:
        pin = a[1]
    elif a[:1] == ['END'] and len(a) > 1 and a[1] == pin:
        pin = None
    elif pin and a[:1] == ['DIRECTION'] and area.get(pin, 0) > 0:
        ind = line[:len(line) - len(line.lstrip())]
        out.append('%sANTENNAGATEAREA %.4f ;\n' % (ind, area[pin]))
        n += 1
open(lef_out, 'w').writelines(out)
big = sorted(area.items(), key=lambda kv: -kv[1])[:5]
print('macro_antenna_lef: %s: %d pins with gate area; largest %s' % (
    top, n, ', '.join('%s %.2f um2' % kv for kv in big)))
