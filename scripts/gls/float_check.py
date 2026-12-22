#!/usr/bin/env python3
"""Floating / undriven inputs of the routed die netlist: every input pin of every instance (standard
cells from the Liberty, the array macro, sst_out, ct_rx from their LEF) must be connected to a
net with exactly one driver (a cell or macro output, or a die input port); every output net must
have at most one driver (no two outputs shorted); tie cells (conb) count as drivers.

  python scripts/gls/float_check.py <dram_die_pnr.vg> <liberty> <lef> [<lef> ...]
"""
import collections
import re
import sys


def lib_dirs(path):
    dirs, cell, pin = {}, None, None
    for ln in open(path):
        m = re.match(r'\s*cell\s*\(\s*"?([\w]+)"?\s*\)', ln)
        if m:
            cell = m.group(1); dirs[cell] = {}
            continue
        m = re.match(r'\s*pin\s*\(\s*"?([\w]+)"?\s*\)', ln)
        if m and cell:
            pin = m.group(1)
            continue
        m = re.match(r'\s*direction\s*:\s*"?(\w+)"?', ln)
        if m and cell and pin:
            dirs[cell][pin] = m.group(1)
            pin = None
    return dirs


def lef_dirs(path, dirs):
    macro, pin = None, None
    for ln in open(path):
        t = ln.split()
        if not t:
            continue
        if t[0] == 'MACRO':
            macro = t[1]; dirs.setdefault(macro, {})
        elif t[0] == 'PIN' and macro:
            pin = t[1]
        elif t[0] == 'DIRECTION' and macro and pin:
            dirs[macro][pin] = t[1].lower()
        elif t[0] == 'USE' and macro and pin and t[1] in ('POWER', 'GROUND'):
            dirs[macro].pop(pin, None); pin = None


def main():
    net_path, lib = sys.argv[1], sys.argv[2]
    dirs = lib_dirs(lib)
    for lef in sys.argv[3:]:
        lef_dirs(lef, dirs)
    txt = open(net_path).read()
    body = txt[txt.index('module open_hbm3_dram_die'):]
    ports = {}
    for kind, rng, names in re.findall(r'^\s*(input|output|inout)\s*(\[\d+:\d+\])?\s*([^;]+);', body, re.M):
        for n in names.split(','):
            n = n.strip()
            if rng:
                hi, lo = map(int, rng[1:-1].split(':'))
                for i in range(min(hi, lo), max(hi, lo) + 1):
                    ports['%s[%d]' % (n, i)] = kind
            else:
                ports[n] = kind
    drivers = collections.defaultdict(list)
    loads = collections.defaultdict(list)
    for p, k in ports.items():
        if k in ('input', 'inout'):
            drivers[p].append('PORT')
        if k in ('output', 'inout'):
            loads[p].append('PORT')
    inst_re = re.compile(r'^\s*(\w+)\s+(\\\S+\s|\w+)\s*\((.*?)\);', re.M | re.S)
    unknown = collections.Counter()
    unconnected_in = []
    n_inst = 0
    for cell, inst, conns in inst_re.findall(body):
        if cell in ('module', 'input', 'output', 'inout', 'wire', 'assign'):
            continue
        d = dirs.get(cell)
        if d is None:
            unknown[cell] += 1
            continue
        n_inst += 1
        seen = set()
        for pin, net in re.findall(r'\.(\w+)\s*\(\s*([^()]*?)\s*\)', conns):
            seen.add(pin)
            net = net.strip()
            dr = d.get(pin)
            if dr is None:
                continue
            if not net:
                if dr == 'input':
                    unconnected_in.append('%s %s.%s' % (cell, inst.strip(), pin))
                continue
            if net.startswith("1'b"):
                drivers[net].append('CONST')
            if dr == 'output':
                drivers[net].append('%s.%s' % (inst.strip(), pin))
            elif dr == 'input':
                loads[net].append('%s.%s' % (inst.strip(), pin))
            else:      # inout: both
                drivers[net].append('%s.%s' % (inst.strip(), pin))
                loads[net].append('%s.%s' % (inst.strip(), pin))
        for pin, dr in d.items():
            if dr == 'input' and pin not in seen:
                unconnected_in.append('%s %s.%s' % (cell, inst.strip(), pin))
    undriven = {n: l for n, l in loads.items() if n not in drivers and not n.startswith("1'b")}
    # a bus is legal when all but one of its drivers are three-state outputs (Z) or inout pins
    # (the macro's data lines DL / DLB with the sequencer's write drivers)
    def hard(x):
        return x not in ('PORT', 'CONST') and not x.endswith('.Z') and not re.search(r'\.(DL|DLB)\d+$', x) \
            and not x.endswith('.PAD')
    multi = {n: dv for n, dv in drivers.items() if sum(1 for x in dv if hard(x)) > 1}
    tri = sum(1 for dv in drivers.values() if len(dv) > 1)
    print('instances checked: %d (cells without a model: %s)' % (n_inst, dict(unknown) or 'none'))
    print('unconnected input pins: %d %s' % (len(unconnected_in), unconnected_in[:10]))
    print('undriven nets with loads: %d %s' % (len(undriven), list(undriven.items())[:10]))
    print('three-state / inout buses: %d; nets with more than one hard driver: %d %s' % (tri, len(multi), list(multi.items())[:5]))
    ok = not unconnected_in and not undriven and not multi
    print('FLOAT_CHECK: %s' % ('PASS' if ok else 'FAIL'))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
