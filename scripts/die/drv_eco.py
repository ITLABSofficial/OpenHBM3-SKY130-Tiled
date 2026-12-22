"""NOT USABLE with this OpenROAD build (kept for the record, docs/SEAM_AUDIT.md F17): the router
cannot continue from its own routes (DRT-1010 on jogged wires it wrote itself), stops in iteration 0,
and the cleared nets stay unrouted; _route_and_finish now aborts on that.

In-place drive ECO on a routed die (<D>/dram_die.odb): a gate whose output slew / load the
extracted parasitics put over its Liberty limit is swapped for a stronger size of the same
function in the row it already stands in, over the filler / decap cells next to it (no other
cell moves). The routes of its nets and of every net with a shape over the new outline on li1 /
mcon / met1 are cleared and routed again; the rest of the routing stays as it is.

    python scripts/die/drv_eco.py <D> <inst>:<new master>:<x um> [...]

x is the new lower left x (the row and orientation are kept). Writes <D>/dram_die.odb, .def,
_pnr.vg, .spef and pnr.json like the PnR (scripts/sky130_flow.py _route_and_finish).
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import sky130_flow as f  # noqa: E402

D = sys.argv[1]
ECOS = [s.split(':') for s in sys.argv[2:]]
import openroadpy as o  # noqa: E402

B = f.BLOCKS['dram_die']
d = f.load(o, 'tt', odb=os.path.join(D, 'dram_die.odb'), macros=B.get('macros', ()))
odb_ = sys.modules['src.odb.odb']
t = f.tcl_logger(d)
blk = d.getBlock()
db = blk.getDataBase()
dbu = blk.getDbUnitsPerMicron()


VIA_LAYERS = {'L1M1': ('li1', 'met1'), 'M1M2': ('met1', 'met2'), 'M2M3': ('met2', 'met3'),
              'M3M4': ('met3', 'met4'), 'M4M5': ('met4', 'met5')}


def def_overlaps(path, boxes, layers=('li1', 'met1'), pad=0.1):
    """nets of the routed DEF with a wire or a via landing on one of the cell layers over a box.
    A route statement (ROUTED / NEW up to the next NEW or ';') runs over several lines and changes
    its layer at every via: the whole chain is followed"""
    import re
    g = int(pad * dbu)
    bx = [(x0 - g, y0 - g, x1 + g, y1 + g) for x0, y0, x1, y1 in boxes]
    tok = re.compile(r'\(\s*(\S+)\s+(\S+)(?:\s+\S+)?\s*\)|(\S+)')

    def inside(x0, y0, x1, y1):
        return any(x0 <= b[2] and x1 >= b[0] and y0 <= b[3] and y1 >= b[1] for b in bx)

    def chain(net, text):
        lay, last, hit = None, None, False
        it = iter(tok.findall(text))
        for x, y, w in it:
            if w in ('+', 'ROUTED', 'NEW', ';', 'RECT', 'VIRTUAL', 'MASK') or w.startswith('+'):
                continue
            if w and lay is None:
                lay = w
                continue
            if x:
                if lay == 'RECT':
                    continue
                p = (last[0] if x == '*' else int(x), last[1] if y == '*' else int(y))
                if last is not None and lay in layers and inside(min(p[0], last[0]), min(p[1], last[1]),
                                                                  max(p[0], last[0]), max(p[1], last[1])):
                    hit = True
                if lay in layers and inside(p[0], p[1], p[0], p[1]):
                    hit = True
                last = p
            elif w and w.isdigit():
                continue                    # wire width / extension values
            elif w:
                pair = VIA_LAYERS.get(w[:4].upper())
                if pair and last is not None:
                    if set(pair) & set(layers) and inside(last[0], last[1], last[0], last[1]):
                        hit = True
                    lay = pair[1] if lay == pair[0] else pair[0]
        return hit

    hit, net, innets, stmt = set(), None, False, []

    def flush():
        if stmt and net is not None and net not in hit and chain(net, ' '.join(stmt)):
            hit.add(net)
    for line in open(path):
        if line.startswith('NETS '):
            innets = True
            continue
        if not innets:
            continue
        if line.startswith('END NETS'):
            break
        s_ = line.strip()
        if s_.startswith('- '):
            flush()
            stmt = []
            net = s_.split()[1]
            continue
        for part in re.split(r'(?=\+ ROUTED |\bNEW )', s_):
            if part.startswith('+ ROUTED') or part.startswith('NEW '):
                flush()
                stmt = [part]
            elif stmt:
                stmt.append(part)
    flush()
    return hit


boxes = []
clear = set()
for name, mname, xs in ECOS:
    inst = blk.findInst(name)
    m = db.findMaster(mname)
    if inst is None or m is None:
        sys.exit('drv_eco: %s or %s not found' % (name, mname))
    old = inst.getBBox()
    x0 = int(round(float(xs) * dbu))
    x1 = x0 + m.getWidth()
    y0, y1 = old.yMin(), old.yMax()
    # the cells in the new outline: only fillers / decaps (FILLER_*) besides the gate itself
    gone = []
    for i in blk.getInsts():
        if i.getName() == name:
            continue
        b = i.getBBox()
        if b.yMin() == y0 and b.xMin() < x1 and b.xMax() > x0:
            if not i.getName().startswith('FILLER_'):
                sys.exit('drv_eco: %s overlaps %s at the new place' % (i.getName(), name))
            gone.append(i)
    for i in gone:
        odb_.dbInst_destroy(i)
    orient = inst.getOrient()
    if not inst.swapMaster(m):
        sys.exit('drv_eco: swapMaster %s -> %s failed' % (name, mname))
    inst.setOrient(orient)
    inst.setLocation(x0, y0)
    inst.setPlacementStatus('PLACED')
    nb = inst.getBBox()
    print('drv_eco: %s -> %s at (%.2f, %.2f)-(%.2f, %.2f) um, %d filler cells removed'
          % (name, mname, nb.xMin() / dbu, nb.yMin() / dbu, nb.xMax() / dbu, nb.yMax() / dbu, len(gone)), flush=True)
    for it in inst.getITerms():
        n = it.getNet()
        if n is not None and not n.isSpecial():
            clear.add(n.getName())
    boxes.append((nb.xMin(), nb.yMin(), nb.xMax(), nb.yMax()))

clear |= def_overlaps(os.path.join(D, os.environ.get('ECO_DEF', 'dram_die.def')), boxes)
for nm in sorted(clear):
    n = blk.findNet(nm) or blk.findNet(nm.replace('\\', ''))
    if n is None:
        sys.exit('drv_eco: net %s not in the database' % nm)
    w = n.getWire()
    if w is not None:
        odb_.dbWire_destroy(w)
print('drv_eco: routes of %d nets cleared: %s' % (len(clear), ' '.join(sorted(clear))), flush=True)

f.set_rc(t)
t('global_route -congestion_iterations 50 -congestion_report_file %s' % os.path.join(D, 'congestion.rpt'))
a = argparse.Namespace(threads=int(os.environ.get('SKY_THREADS', '2')), droute_iter=20, block='dram_die', scale=0.85)
n0 = int(f.num(open(os.path.join(D, 'pnr_cells0.txt')).read()))
t0 = time.time()
f._route_and_finish(a, B, d, t, lambda x: os.path.join(D, x), n0)
print('drv_eco: routed in %.0f s' % (time.time() - t0))
