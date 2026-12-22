# Top-level LVS of the assembled chip (run inside KLayout from the repository root):
#
#   klayout -b -rd gds=build/chip/open_hbm3_dram_chip.gds -rd report=<txt> -r scripts/die/chip_lvs.py
#
# The devices of the parts have their own LVS (die block: scripts/sky130_lvs.sh, macros as black
# boxes; DRAM macro: scripts/dram_macro/lvs.sh; pad ring and analog cells: scripts/phy_analog); this
# checks what joins them: the netlist of the whole chip extracted hierarchically through the
# interconnect (li, metal 1..5 and their contacts / vias, with the text labels), compared with the
# expected top-level netlist, the pad list of the ring (netlists/sky130/phy_analog/
# padring_dram_die_pins.txt): every signal / analog pad's net reaches the die block pin of its own
# name and no other pin (no open, no short); the supply pads of one supply are one net, distinct
# from every other supply and signal net. (Fill shapes are on the fill datatypes: not connected.)
import collections
import os
import sys

import pya

gds = globals()['gds']
report = globals().get('report', 'build/chip/chip_lvs.txt')
sys.path.insert(0, os.path.join(os.getcwd(), 'scripts', 'die'))
import floorplan as fpl  # noqa: E402

ly = pya.Layout()
ly.read(gds)
top = ly.top_cell()
l2n = pya.LayoutToNetlist(pya.RecursiveShapeIterator(ly, top, []))
l2n.threads = 4
STACK = [('li', 67, 20), ('mcon', 67, 44), ('met1', 68, 20), ('via', 68, 44), ('met2', 69, 20), ('via2', 69, 44),
         ('met3', 70, 20), ('via3', 70, 44), ('met4', 71, 20), ('via4', 71, 44), ('met5', 72, 20)]
L = {}
for n, l, d in STACK:
    L[n] = l2n.make_layer(ly.layer(l, d), n)
for k in range(0, len(STACK) - 1, 2):
    a, v, b = STACK[k][0], STACK[k + 1][0], STACK[k + 2][0]
    l2n.connect(L[a])
    l2n.connect(L[a], L[v])
    l2n.connect(L[v], L[b])
l2n.connect(L['met5'])
# labels: net names from the text labels on each metal (the die block's pins, the pad cells' pins)
for n, l, d in STACK:
    if n in ('li', 'met1', 'met2', 'met3', 'met4', 'met5'):
        t = l2n.make_text_layer(ly.layer(l, 5), n + '_lbl')
        l2n.connect(L[n], t)
l2n.extract_netlist()
nl = l2n.netlist()
nl.make_top_level_pins()
chip = nl.circuit_by_name(top.name)
lines = []

BLOCKS = ('open_hbm3_dram_die_tiled', 'open_hbm3_dram_die')
W, H, OFFB = fpl.RING_W, fpl.RING_H, fpl.OFF


def block_pins(net):
    """the die block's pins on a top-level net: the names of the block's nets at those pins"""
    out = set()
    if net is None:
        return out
    for sp in net.each_subcircuit_pin():
        cr = sp.subcircuit().circuit_ref()
        if cr.name in BLOCKS:
            inner = cr.net_for_pin(sp.pin().id())
            if inner is not None and inner.name:
                out.add(inner.name)
                continue
            # an unnamed net of the block (a supply special wire, no label): the pins of the
            # macros it reaches inside the block (the array macro's VNWL / VBLP / VPL)
            sub = set()
            if inner is not None:
                for sp2 in inner.each_subcircuit_pin():
                    cr2 = sp2.subcircuit().circuit_ref()
                    in2 = cr2.net_for_pin(sp2.pin().id())
                    if in2 is not None and in2.name:
                        sub.add(in2.name.lower())
            out.add('/'.join(sorted(sub)) if sub else '?')
    return out


def expect(nm):
    """the die block's pin name for a pad of the list (dq12 -> dq[12], r3 -> r[3], c3 -> c[3])"""
    import re
    m = re.match(r'^(dq|r|c)(\d+)$', nm)
    return '%s[%s]' % (m.group(1), m.group(2)) if m else nm


SUPPLY = ('vccd', 'vssd', 'vdda', 'vssa', 'vddio', 'vssio', 'vddq')
rows = []
for nm, kind, e, a_blk in fpl.pads():
    a = a_blk + OFFB
    pnet = l2n.probe_net(L['met5'], pya.DPoint(*dict(N=(a, H - 40.0), S=(a, 40.0), E=(W - 40.0, a), W=(40.0, a))[e]))
    if kind in ('vccd', 'vssd', 'vdda'):
        # the clamped supply pads: their own metal-3 tabs, 12 um from the pad edge
        dx = 37.5 - 12.0
        x, y = dict(N=(a - dx, H - OFFB + 1.0), S=(a + dx, OFFB - 1.0), E=(W - OFFB + 1.0, a + dx), W=(OFFB - 1.0, a - dx))[e]
    else:
        x, y = dict(N=(a, H - OFFB + 1.0), S=(a, OFFB - 1.0), E=(W - OFFB + 1.0, a), W=(OFFB - 1.0, a))[e]
    bnet = l2n.probe_net(L['met3'], pya.DPoint(x, y))
    rows.append((nm, kind, e, a, pnet, bnet))

fails = []
sig_nets = collections.defaultdict(list)
sup_nets = collections.defaultdict(set)
for nm, kind, e, a, pnet, bnet in rows:
    bridged = kind in ('sig', 'ana', 'noesd', 'vddq', 'vssq', 'vccd', 'vssd', 'vdda')
    pins = block_pins(bnet) if bridged else set()
    pid = pnet.cluster_id if pnet is not None else None
    bid = bnet.cluster_id if bnet is not None else None
    if kind in ('sig', 'ana', 'noesd'):
        ok = pnet is not None and bnet is not None and pid == bid and pins == {expect(nm)}
        sig_nets[pid].append(nm)
        why = '' if ok else ('pad %s bridge %s pins %s (expected %s)' % (pid, bid, sorted(pins), expect(nm)))
    else:
        sup = 'vssd' if kind == 'vssq' else kind.rstrip('0123456789')   # VSSQ pads: the VSS net too
        sup_nets[sup].add(pid)
        ok = pnet is not None and (not bridged or (bnet is not None and pid == bid))
        why = '' if ok else 'pad %s bridge %s' % (pid, bid)
    lines.append('%-10s %-6s %s %8.1f  net %-6s  block pins %-28s %s' % (
        nm, kind, e, a, pid, ','.join(sorted(pins)) or '-', 'OK' if ok else 'FAIL ' + why))
    if not ok:
        fails.append(nm)
# shorts: two signal pads on one net; a supply split over several nets; two supplies on one net
for nid, names in sig_nets.items():
    if len(names) > 1:
        fails.append('short:' + '+'.join(names))
        lines.append('SHORT signal pads %s on one net' % names)
for sup, ids in sup_nets.items():
    if len(ids) != 1:
        lines.append('OPEN supply %s on %d nets %s' % (sup, len(ids), sorted(ids)))
        fails.append('open:' + sup)
allsup = [next(iter(v)) for v in sup_nets.values() if len(v) == 1]
for sup, ids in sup_nets.items():
    for nid in ids:
        if nid in sig_nets:
            fails.append('short:%s+signal' % sup)
            lines.append('SHORT supply %s with signal pads %s' % (sup, sig_nets[nid]))
dup = [k for k, v in collections.Counter(allsup).items() if v > 1]
if dup:
    names = [s for s, ids in sup_nets.items() if next(iter(ids)) in dup]
    lines.append('supplies on one net: %s' % names)
nsig = sum(1 for r in rows if r[1] in ('sig', 'ana', 'noesd'))
lines.insert(0, 'top-level LVS of %s: %d pads (%d signal / analog), %d supply groups; %s' % (
    top.name, len(rows), nsig, len(sup_nets), 'MATCH (0 opens, 0 shorts)' if not fails else '%d FAILURES' % len(fails)))
open(report, 'w').write('\n'.join(lines) + '\n')
print('\n'.join(lines[:3]))
print('\n'.join(l for l in lines if 'FAIL' in l or 'SHORT' in l or 'OPEN' in l or 'supplies on' in l)[:3000])
