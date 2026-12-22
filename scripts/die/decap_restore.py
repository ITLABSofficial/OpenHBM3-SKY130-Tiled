#!/usr/bin/env python3
"""Undo a second decap_thin pass (die27: signoff_a.sh thinned 1 in 3, the run script ran it again,
FOM 0.29 under the 0.33 limit in the standard-cell band). decap_thin is deterministic: per call
the region's decap fillers sorted by (y, x), every <every>-th replaced by fill cells named
<decap>_t0, _t1. The first pass's set is rebuilt from the decaps left plus the fill groups (their
original decap from the fill masters), and every group outside it is put back to its decap.
  python scripts/die/decap_restore.py <pnr dir> <every> x0,y0,x1,y1 [...]   (the same calls)"""
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location('flow', os.path.join(REPO, 'scripts', 'sky130_flow.py'))
flow = importlib.util.module_from_spec(spec)
argv = sys.argv[1:]
sys.argv = [sys.argv[0]]
spec.loader.exec_module(flow)
JOIN = {('fill_4', 'fill_8'): 'decap_12', ('fill_8',): 'decap_8', ('fill_2', 'fill_4'): 'decap_6',
        ('fill_4',): 'decap_4', ('fill_1', 'fill_2'): 'decap_3'}
DECAPS = set(JOIN.values())


def main():
    d_, every = argv[0], int(argv[1])
    boxes = [tuple(float(v) for v in b.split(',')) for b in argv[2:]]
    import openroadpy as o
    B = flow.BLOCKS['dram_die']
    d = flow.load(o, 'tt', odb=os.path.join(d_, 'dram_die.odb'), macros=B['macros'])
    t = flow.tcl_logger(d)
    odb = sys.modules['src.odb.odb']
    blk = d.getBlock()
    db = blk.getDataBase()
    um = d.micronToDBU
    total = 0
    for b in boxes:
        # (scanned per region: the instances of the previous region's groups are destroyed)
        groups, decaps = {}, []
        for i in blk.getInsts():
            n = i.getName()
            if not n.startswith('FILLER_'):
                continue
            m = i.getMaster().getName().replace('sky130_fd_sc_hd__', '')
            g = re.match(r'(.*)_t(\d)$', n)
            if g:
                groups.setdefault(g.group(1), []).append((int(g.group(2)), i))
            elif m in DECAPS:
                decaps.append(i)
        inb = lambda xy: um(b[0]) <= xy[0] < um(b[2]) and um(b[1]) <= xy[1] < um(b[3])
        cand = [(i.getLocation()[1], i.getLocation()[0], None, i) for i in decaps if inb(i.getLocation())]
        for base, parts in groups.items():
            parts.sort(key=lambda p: p[0])
            first = parts[0][1]
            if inb(first.getLocation()):
                cand.append((first.getLocation()[1], first.getLocation()[0], base, parts))
        cand.sort(key=lambda c: (c[0], c[1]))
        n = 0
        for k, c in enumerate(cand):
            if k % every == 0 or c[2] is None:
                continue                       # thinned by the first pass, or still a decap
            parts = c[3]
            key = tuple(sorted(p[1].getMaster().getName().replace('sky130_fd_sc_hd__', '') for p in parts))
            dm = db.findMaster('sky130_fd_sc_hd__' + JOIN[key])
            x, y = parts[0][1].getLocation()
            orient = parts[0][1].getOrient()
            for _, p in parts:
                odb.dbInst_destroy(p)
            ni = odb.dbInst_create(blk, dm, c[2])
            ni.setOrient(orient)
            ni.setLocation(x, y)
            ni.setPlacementStatus('PLACED')
            n += 1
        print('decap_restore: region %s: %d candidates, %d fill groups put back to decaps' % (b, len(cand), n))
        total += n
    t('check_placement')
    t('source %s' % os.path.join(flow.PLAT, 'global_connect.tcl'))
    t('global_connect')
    d.writeDb(os.path.join(d_, 'dram_die.odb'))
    d.writeDef(os.path.join(d_, 'dram_die.def'))
    t('write_verilog %s' % os.path.join(d_, 'dram_die_pnr.vg'))
    print('decap_restore: %d decaps restored' % total)


if __name__ == '__main__':
    main()
