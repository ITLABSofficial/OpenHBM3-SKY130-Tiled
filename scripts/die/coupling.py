#!/usr/bin/env python3
"""Coupling capacitance of sensitive nets of the routed die block, from its SPEF (OpenROAD RCX):
for every victim net, its total ground capacitance, its coupling to each aggressor group (the DQ
pad nets and the DQ output-path nets, the DQ input nets, the command nets, everything else), and
the worst coupling ratio Cc / Ctotal. A full-swing aggressor moves a victim by about
dV = Vagg * Cc / Ctotal (no driver holding it); with its driver holding it, less.

  python scripts/die/coupling.py <dram_die.spef> [victim regex ...]
"""
import collections
import re
import sys


def main():
    spef = sys.argv[1]
    vict = [re.compile(v) for v in (sys.argv[2:] or [r'^vref$', r'^wck$', r'^ck$', r'^r\[\d\]$', r'^c\[\d\]$'])]
    names = {}
    cg = collections.Counter()
    cc = collections.defaultdict(collections.Counter)
    net = None
    sect = None
    with open(spef) as f:
        for ln in f:
            if ln.startswith('*NAME_MAP'):
                sect = 'map'; continue
            if sect == 'map':
                m = re.match(r'^\*(\d+)\s+(\S+)', ln)
                if m:
                    names['*' + m.group(1)] = m.group(2).replace('\\', '')
                    continue
                if ln.strip() and not ln.startswith('*'):
                    pass
                if ln.startswith('*D_NET') or ln.startswith('*PORTS'):
                    sect = None
            if ln.startswith('*D_NET'):
                t = ln.split()
                net = names.get(t[1], t[1])
                sect = 'net'; continue
            if ln.startswith('*CAP'):
                sect = 'cap'; continue
            if ln.startswith('*RES') or ln.startswith('*END'):
                sect = 'net' if ln.startswith('*RES') else None
                continue
            if sect == 'cap' and net:
                t = ln.split()
                if len(t) == 3:
                    cg[net] += float(t[2])
                elif len(t) == 4:
                    other = names.get(t[2].split(':')[0], t[2].split(':')[0])
                    if other != net:          # coupling between two nodes of the net itself: ground-like
                        cc[net][other] += float(t[3])
                    cg[net] += float(t[3])

    def group(n):
        if re.match(r'^dq\[\d+\]$', n):
            return 'DQ pad'
        if 'u_tx' in n or 'u_ddrmux' in n or 'dqrep' in n or 'u_o.' in n:
            return 'DQ output path'
        if 'dq_in' in n or 'u_rx' in n:
            return 'DQ input'
        if re.match(r'^(r|c)\[\d\]$', n):
            return 'command'
        return 'other'
    print('%-12s %9s  %s' % ('victim', 'C total', 'coupling by aggressor group (ratio of C total), worst single aggressor'))
    for v in sorted(cg):
        if not any(p.search(v) for p in vict):
            continue
        tot = cg[v]
        by = collections.Counter()
        for a, c in cc[v].items():
            by[group(a)] += c
        worst = max(cc[v].items(), key=lambda x: x[1]) if cc[v] else ('-', 0.0)
        print('%-12s %7.3f pF  %s;  worst %s %.4f pF (%.2f %%)' % (
            v, tot, ', '.join('%s %.4f (%.1f %%)' % (g, c, 100 * c / tot) for g, c in by.most_common()),
            worst[0], worst[1], 100 * worst[1] / tot if tot else 0))


if __name__ == '__main__':
    main()
