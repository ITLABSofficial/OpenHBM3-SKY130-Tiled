#!/usr/bin/env python3
"""Surgical 6-cell master-swap ECO on routed build/sky_die35/dram_die.odb (keeps all 547 placed
antenna diodes intact so --from-grt converges in ~1-2 DRT passes with 0 antennas & 0 DRV):
  - wire79, wire83: buf_1 -> buf_8 (eliminates all 25 SS + 8 TT max_slew & max_cap violations)
  - _37031_: buf_1 -> buf_6, _35044_: inv_1 -> inv_4, hold157: clkdlybuf4s50_1 -> clkdlybuf4s25_1
    (lifts SS wck setup from -0.064 ns to ~+0.15 ns while keeping FF hold >= +0.19 ns)
  - u_core.u_dig.u_wctl.u_ckd.gb[3].ub: clkbuf_16 -> clkdlybuf4s25_1 (matches sky130_shim.v;
    centres all 4 SS CK->WCK edges symmetrically to +1.11..+1.48 ns).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import sky130_flow as f  # noqa: E402
import openroadpy as o  # noqa: E402

D = sys.argv[1]
B = f.BLOCKS['dram_die']
d = f.load(o, 'all', odb=os.path.join(D, 'dram_die.odb'), macros=B.get('macros', ()))
t = f.tcl_logger(d)
t('set_thread_count %s' % os.environ.get('SKY_THREADS', '8'))
t('unset_dont_touch [get_cells -hierarchical {*u_ckd.*}]')

SWAPS = [
    ('wire79', 'sky130_fd_sc_hd__buf_8'),
    ('wire83', 'sky130_fd_sc_hd__buf_8'),
    ('_37031_', 'sky130_fd_sc_hd__buf_6'),
    ('_35044_', 'sky130_fd_sc_hd__inv_4'),
    ('hold157', 'sky130_fd_sc_hd__clkdlybuf4s25_1'),
    (r'u_core.u_dig.u_wctl.u_ckd.gb\[3\].ub', 'sky130_fd_sc_hd__clkdlybuf4s25_1'),
]
blk = d.getBlock()
for inst_name, new_m in SWAPS:
    inst = blk.findInst(inst_name)
    if inst is None:
        sys.exit('swap6_eco: missing instance %r' % inst_name)
    old_m = inst.getMaster().getName()
    t('replace_cell %s %s' % (inst_name, new_m))
    print('swap6_eco: %s : %s -> %s' % (inst_name, old_m, inst.getMaster().getName()), flush=True)

t('set_dont_touch [get_cells -hierarchical {*u_ckd.g*.u? *u_ckd.ui?}]')
f._remove_all_fillers(d, t)
t('detailed_placement -max_displacement {500 500}')
f._checked(d, 'check_placement')

odb_ = sys.modules['src.odb.odb']
nw = 0
for n in blk.getNets():
    if n.isSpecial():
        continue
    w = n.getWire()
    if w is not None:
        odb_.dbWire_destroy(w)
        nw += 1
print('swap6_eco: cleared %d signal nets, writing %s/dram_die_grt.odb' % (nw, D), flush=True)
d.writeDb(os.path.join(D, 'dram_die_grt.odb'))
print('SWAP6_ECO_DONE', flush=True)
