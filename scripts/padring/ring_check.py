# Continuity of the ring buses:  klayout -b -rd gds=ring.gds -r ring_check.py
# Metal 4 / 5 (+ via4) nets of the whole ring: a bus that runs around the die is one net whose
# extent covers the die. Pass: every bus track of a filler slice belongs to a net that spans the
# die in both directions (so no bus is broken at a pad, a filler or a corner).
import pya
ly = pya.Layout(); ly.read(gds)
top = ly.top_cell()
W, H = top.dbbox().width(), top.dbbox().height()
l2n = pya.LayoutToNetlist(pya.RecursiveShapeIterator(ly, top, []))
lay = {n: l2n.make_layer(ly.layer(*ld), n) for n, ld in (('m4', (71, 20)), ('via4', (71, 44)), ('m5', (72, 20)))}
for n in lay.values():
    l2n.connect(n)
l2n.connect(lay['m4'], lay['via4']); l2n.connect(lay['via4'], lay['m5'])
l2n.extract_netlist()
c = l2n.netlist().circuit_by_name(top.name)
ring = []
for net in c.each_net():
    bb = pya.Box()
    for nm in ('m4', 'm5'):
        bb += l2n.shapes_of_net(net, lay[nm], True).bbox()
    # a closed ring reaches into the pad rows of all four edges (rows are ~200 um deep)
    if bb.width() * ly.dbu > W - 2 * 210 and bb.height() * ly.dbu > H - 2 * 210:
        ring.append(net)
# bus tracks of the 10 um slice (metal 5 and metal 4 shapes crossing it)
sl = ly.cell('sky130_ef_io__com_bus_slice_10um')
tracks = {}
for nm, ld in (('m4', (71, 20)), ('m5', (72, 20))):
    r = pya.Region(sl.begin_shapes_rec(ly.layer(*ld))).merged()
    tracks[nm] = len([p for p in r.each() if p.bbox().width() == sl.bbox().width()])
ring_ids = set(n.cluster_id for n in ring)
print('die %.0f x %.0f um; ring nets spanning the die: %d; bus tracks of a filler: m4 %d, m5 %d' % (W, H, len(ring), tracks['m4'], tracks['m5']))
# every bus track must be one net all around: probe it on one filler of each edge (the row a
# filler is on follows from its rotation) and require the same net on all four
probes = {}
for inst in top.each_inst():
    if not inst.cell.name.startswith('sky130_ef_io__com_bus_slice_'):
        continue
    rot = int(round(inst.dcplx_trans.angle)) % 360
    if rot in probes:
        continue
    t = inst.dcplx_trans
    ids = []
    cs = inst.cell                   # any filler width: the same bus tracks
    for nm, ld in (('m4', (71, 20)), ('m5', (72, 20))):
        for p in sorted(pya.Region(cs.begin_shapes_rec(ly.layer(*ld))).merged().each(), key=lambda q: q.bbox().bottom):
            if p.bbox().width() != cs.bbox().width():
                continue
            pt = (t * p.bbox().to_dtype(ly.dbu)).center()
            net = l2n.probe_net(lay[nm], pya.DPoint(pt.x, pt.y))
            ids.append(net.cluster_id if net is not None else None)
    probes[rot] = ids
n_open = sum(1 for ids in probes.values() for i in ids if i is None or i not in ring_ids)
same = len(probes) == 4 and all(v == probes[0] for v in probes.values())
print('edges probed: %d; tracks not on a ring net: %d; same net on all four edges for every track: %s' % (len(probes), n_open, same))
for r, ids in sorted(probes.items()):
    print('  edge rotation %3d: tracks off the ring %s' % (r, [k for k, i in enumerate(ids) if i is None or i not in ring_ids]))
print('RING CHECK: %s' % ('PASS' if n_open == 0 and same and len(ring) == tracks['m4'] else 'FAIL'))
ids0 = probes[sorted(probes)[0]][:tracks['m4']]          # the metal-4 tracks, bottom-up
dup = [k for k, i in enumerate(ids0) if ids0.count(i) > 1]
if dup:
    print('  metal-4 tracks on one net (shorted buses), bottom-up:', dup)
