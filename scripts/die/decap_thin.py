#!/usr/bin/env python3
"""One decap filler in <every> of the die block in the given regions replaced by fill cells of the
same width (decap_12 -> fill_8 + fill_4, decap_8 -> fill_8, decap_6 -> fill_4 + fill_2,
decap_4 -> fill_4, decap_3 -> fill_2 + fill_1): the decaps' li plate (0.64 .. 0.77 of the cell)
put the standard-cell band under the array macro over the li density limit (0.60 in 700 um
windows, die14: up to 0.76); one in two in the west (tried) took the diffusion density under 0.33. Placement and routing unchanged (fillers have no signal pins).

  python scripts/die/decap_thin.py <pnr dir> <every> x0,y0,x1,y1 [...]   (um, block coordinates)
  (every: one decap in <every> replaced)
"""
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location('flow', os.path.join(REPO, 'scripts', 'sky130_flow.py'))
flow = importlib.util.module_from_spec(spec)
argv = sys.argv[1:]
sys.argv = [sys.argv[0]]
spec.loader.exec_module(flow)

SPLIT = {'decap_12': ('fill_8', 'fill_4'), 'decap_8': ('fill_8',), 'decap_6': ('fill_4', 'fill_2'),
         'decap_4': ('fill_4',), 'decap_3': ('fill_2', 'fill_1')}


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
    site_w = None
    cand = []
    # a second pass would thin the same regions again (die27: FOM under 0.33): refuse
    def _inb(i):
        x, y = i.getLocation()
        return any(um(b[0]) <= x < um(b[2]) and um(b[1]) <= y < um(b[3]) for b in boxes)
    if any(i.getName().startswith('FILLER_') and i.getName()[-3:-1] == '_t' and _inb(i) for i in blk.getInsts()):
        print('decap_thin: regions already thinned (fill groups <decap>_tN in them), nothing done')
        return
    for i in blk.getInsts():
        m = i.getMaster().getName().replace('sky130_fd_sc_hd__', '')
        if not i.getName().startswith('FILLER_') or m not in SPLIT:
            continue
        x, y = i.getLocation()
        if any(um(b[0]) <= x < um(b[2]) and um(b[1]) <= y < um(b[3]) for b in boxes):
            cand.append(i)
    cand.sort(key=lambda i: (i.getLocation()[1], i.getLocation()[0]))
    n = 0
    for k, i in enumerate(cand):
        if k % every:
            continue
        m = i.getMaster().getName().replace('sky130_fd_sc_hd__', '')
        x, y = i.getLocation()
        orient = i.getOrient()
        name = i.getName()
        odb.dbInst_destroy(i)
        for j, f in enumerate(SPLIT[m]):
            fm = db.findMaster('sky130_fd_sc_hd__' + f)
            ni = odb.dbInst_create(blk, fm, '%s_t%d' % (name, j))
            ni.setOrient(orient)
            ni.setLocation(x, y)
            ni.setPlacementStatus('PLACED')
            x += fm.getWidth()
        n += 1
    t('check_placement')
    t('source %s' % os.path.join(flow.PLAT, 'global_connect.tcl'))
    t('global_connect')
    d.writeDb(os.path.join(d_, 'dram_die.odb'))
    d.writeDef(os.path.join(d_, 'dram_die.def'))
    t('write_verilog %s' % os.path.join(d_, 'dram_die_pnr.vg'))
    print('decap_thin: %d of %d decaps in the regions replaced by fill cells' % (n, len(cand)))


if __name__ == '__main__':
    main()
