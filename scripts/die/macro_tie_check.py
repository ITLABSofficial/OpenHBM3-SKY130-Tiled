#!/usr/bin/env python3
"""Netlist check: no input pin of the DRAM array macro may be tied to a constant.

die22 r4 shipped with all 256 IN and 256 INB pins of the macro on sky130_fd_sc_hd__conb_1 LO
(yosys reduced the row-select registers to constants, docs/SEAM_AUDIT.md F8). LVS compares the
layout with the same netlist, STA has no arcs into the macro and the RTL simulation is not the
netlist, so none of them saw it. This reads a gate netlist (synthesis or routed) and fails when a
macro input is driven by a tie cell, a literal or an assign from a literal.

  python3 scripts/die/macro_tie_check.py <netlist.v> [report]      -> MACRO_TIE_CHECK: PASS / FAIL"""
import collections
import re
import sys

GROUPS = [('IN', r'^IN\d+_\d+$'), ('INB', r'^INB\d+_\d+$'), ('EQ', r'^EQ\d+$'), ('SAE', r'^SAE\d+$'),
          ('SAEB', r'^SAEB\d+$'), ('CSL', r'^CSL\d+$'), ('GEQ', r'^GEQ$'), ('GSAE', r'^GSAE$'),
          ('GSAEB', r'^GSAEB$'), ('DSEL', r'^DSEL$'), ('DL', r'^DL\d+$'), ('DLB', r'^DLB\d+$')]


def strip(n):
    n = n.strip()
    return n[1:].strip() if n.startswith('\\') else n


def main():
    path = sys.argv[1]
    rep = sys.argv[2] if len(sys.argv) > 2 else None
    txt = open(path).read()
    txt = re.sub(r'//[^\n]*', '', txt)
    const = set()
    # tie cells: conb_1 HI / LO outputs
    for m in re.finditer(r'sky130_fd_sc_hd__conb_1\s+\S+\s*\((.*?)\);', txt, re.S):
        for p, n in re.findall(r'\.(HI|LO)\s*\(\s*([^)]*?)\s*\)', m.group(1)):
            if n:
                const.add(strip(n))
    # assign net = 1'b0 / 1'b1
    for n, v in re.findall(r"assign\s+(\S+(?:\s*\[\d+\])?)\s*=\s*(\d+'[bh][01xz]+)\s*;", txt):
        const.add(strip(n))
    # all macro instances (multi-tile aware!)
    macs = list(re.finditer(r'\b(dram_macro_\w+)\s+(\S+)\s*\((.*?)\);', txt, re.S))
    if not macs:
        print('MACRO_TIE_CHECK: FAIL (no dram_macro_* instance in %s)' % path)
        return 1
    out = []
    bad_all = 0
    for mac in macs:
        tied = collections.Counter()
        total = collections.Counter()
        ex = {}
        for p, n in re.findall(r'\.(\w+)\s*\(\s*([^()]*?)\s*\)', mac.group(3)):
            for g, rx in GROUPS:
                if re.match(rx, p):
                    total[g] += 1
                    nn = strip(n)
                    if not nn or nn in const or re.match(r"^\d+'[bh]", nn):
                        tied[g] += 1
                        ex.setdefault(g, '%s <- %s' % (p, nn or 'open'))
        out.append('macro %s (%s) in %s' % (strip(mac.group(2)), mac.group(1), path))
        for g, _ in GROUPS:
            if total[g]:
                out.append('%-6s %4d pins, %4d tied to a constant%s' % (g, total[g], tied[g],
                                                                        ('  e.g. ' + ex[g]) if g in ex else ''))
        bad_all += sum(tied.values())
    out.append('MACRO_TIE_CHECK (%d tiles): %s' % (len(macs), 'PASS' if bad_all == 0 else 'FAIL (%d pins tied)' % bad_all))
    s = '\n'.join(out) + '\n'
    if rep:
        open(rep, 'w').write(s)
    print(s, end='')
    return 0 if bad_all == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
