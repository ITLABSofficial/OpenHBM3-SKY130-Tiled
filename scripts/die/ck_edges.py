#!/usr/bin/env python3
"""CK -> WCK phase-sampler slack per CK edge (docs/SEAM_AUDIT.md F18), extracted parasitics.
The sampler (_34773_, dfrtn) takes the delayed CK on the falling wck edge; each CK edge has its
own setup / hold window, and the die STA (sta_<corner>_post.json ck_to_wck) gives only the worst
of the two. This splits it by the launching CK edge.
  python scripts/die/ck_edges.py <pnr dir> <corner>   -> <pnr dir>/ck_edges_<corner>.txt"""
import importlib.util
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
pdir, corner = sys.argv[1:3]
blk_name = sys.argv[3] if len(sys.argv) > 3 else (
    'dram_die_2tile' if os.path.exists(os.path.join(pdir, 'dram_die_2tile.odb')) else 'dram_die'
)
sys.argv = [sys.argv[0]]
spec = importlib.util.spec_from_file_location('flow', os.path.join(REPO, 'scripts', 'sky130_flow.py'))
flow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flow)
import openroadpy as o  # noqa: E402

B = flow.BLOCKS[blk_name]
d = flow.load(o, corner, odb=os.path.join(pdir, '%s.odb' % blk_name), macros=B.get('macros', ()))
t = flow.tcl_logger(d)
t('read_sdc %s' % os.path.join(pdir, 'design_%s.sdc' % corner))
t('set_propagated_clock [all_clocks]')
flow.margins(t, ['wck', 'ck', 'dclk'])
t('read_spef %s' % os.path.join(pdir, '%s.spef' % blk_name))
out = []
for e in ('rise', 'fall'):
    for mm, k in (('max', 'setup'), ('min', 'hold')):
        s = t('set p [find_timing_paths -path_delay %s -%s_from [get_clocks ck] -to [get_clocks wck]]; '
              'sta::format_time [[lindex $p 0] slack] 4' % (mm, e))
        out.append('CKWCK %s %s %s %s' % (corner, e, k, s))
open(os.path.join(pdir, 'ck_edges_%s.txt' % corner), 'w').write('\n'.join(out) + '\n')
print('\n'.join(out))
