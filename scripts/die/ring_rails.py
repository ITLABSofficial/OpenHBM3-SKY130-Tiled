# Pad-ring bus audit (run inside KLayout from the repository root):
#   klayout -b -rd gds=<chip gds> -rd report=<txt> -r scripts/die/ring_rails.py
# The SkyWater ring (sky130_ef_io) carries 12 buses through every pad, corner and bus slice:
# VCCHIB VCCD VDDA VDDIO VSSIO VSWITCH VSSA VSSD AMUXBUS_A / _B VSSIO_Q VDDIO_Q. Here every bus is
# probed (metal 4, at its band in the cell's own coordinates, mapped through the instance's
# transformation) in every ring cell; the extracted nets (interconnect only, li .. metal 5, as the
# top-level LVS) show
#   * continuity: one net per bus all around the ring,
#   * shorts: two buses on one net,
#   * supply: which supply pad drives each bus (the pad's bond metal on the same net); a bus with no
#     pad is floating.
import collections
import os
import sys

import pya

gds = globals()['gds']
report = globals().get('report', 'build/chip/ring_rails.txt')
sys.path.insert(0, os.path.join(os.getcwd(), 'scripts', 'die'))
import floorplan as fpl  # noqa: E402

# met4 band centres (um, cell coordinates; sky130_ef_io__com_bus_slice_*.lef, the same in every
# ring cell)
BUS = dict(VCCHIB=2.7, VCCD=9.2, VDDA=14.6, VDDIO=20.1, VSSIO=26.1, VSWITCH=31.6, VSSA=36.4, VSSD=41.9,
           AMUXBUS_B=47.8, AMUXBUS_A=52.6, VSSIO_Q=58.4, VDDIO_Q=64.3)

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
l2n.extract_netlist()

# every ring cell at any depth (the pads sit in the pad-ring cell), with its transformation to the
# top; the cells inside the SkyWater cells (sky130_fd_io__*) are not ring cells of their own
ring = []
it = top.begin_instances_rec()
while not it.at_end():
    c = ly.cell(it.inst_cell().cell_index())
    if c.name.startswith('sky130_ef_io__') and 'corner' not in c.name:
        ring.append((c, it.trans() * it.inst_trans(), it.inst_dtrans() if hasattr(it, 'inst_dtrans') else None))
    it.next()
bus_nets = collections.defaultdict(collections.Counter)
cells_of = collections.defaultdict(set)
miss = collections.Counter()
for c, tr, _ in ring:
    bb = c.dbbox()
    x = bb.left + min(1.0, bb.width() / 2)
    for b, y in BUS.items():
        q = tr * pya.Point(int(round(x / ly.dbu)), int(round(y / ly.dbu)))
        p = pya.DPoint(q.x * ly.dbu, q.y * ly.dbu)
        n = l2n.probe_net(L['met4'], p)
        if n is None:
            miss[b] += 1
            continue
        bus_nets[b][n.cluster_id] += 1
        cells_of[b].add(c.name.replace('sky130_ef_io__', ''))

# supply pads: their bond metal (metal 5 near the outer die edge), as the top-level LVS
W, H, OFFB = fpl.RING_W, fpl.RING_H, fpl.OFF
pad_net = collections.defaultdict(set)
for nm, kind, e, a_blk in fpl.pads():
    a = a_blk + OFFB
    n = l2n.probe_net(L['met5'], pya.DPoint(*dict(N=(a, H - 40.0), S=(a, 40.0), E=(W - 40.0, a), W=(40.0, a))[e]))
    if kind not in ('sig', 'ana', 'noesd') and n is not None:
        pad_net[n.cluster_id].add(kind)

lines = ['pad-ring buses of %s: %d ring cells probed' % (top.name, len(ring))]
fails = []
main_net = {}
for b in BUS:
    c = bus_nets[b]
    if not c:
        lines.append('%-9s not found' % b)
        fails.append(b)
        continue
    nid, cnt = c.most_common(1)[0]
    main_net[b] = nid
    sup = sorted(pad_net.get(nid, ()))
    cont = 'continuous' if len(c) == 1 and miss[b] == 0 else 'SPLIT into %d nets (%s), %d probes off metal' % (len(c), dict(c), miss[b])
    lines.append('%-9s net %-6s %s; supplied by pads: %s' % (b, nid, cont, ','.join(sup) or 'NONE (floating)'))
    if len(c) != 1 or miss[b]:
        fails.append(b + ':split')
by_net = collections.defaultdict(list)
for b, nid in main_net.items():
    by_net[nid].append(b)
for nid, bs in by_net.items():
    if len(bs) > 1:
        lines.append('buses on one net: %s' % bs)
floating = [b for b, nid in main_net.items() if nid not in pad_net]
lines.append('floating buses (no supply pad): %s' % (floating or 'none'))
lines.insert(1, 'RESULT: %s' % ('continuous, no shorts' if not fails and all(len(v) == 1 for v in by_net.values())
                                else 'see below'))
os.makedirs(os.path.dirname(report) or '.', exist_ok=True)
open(report, 'w').write('\n'.join(lines) + '\n')
print('\n'.join(lines))
