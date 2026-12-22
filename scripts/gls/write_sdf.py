#!/usr/bin/env python3
"""SDF of the routed die block (cell and interconnect delays with the extracted parasitics) for the
gate-level simulation.  python scripts/gls/write_sdf.py <pnr dir> <corner> <out.sdf>"""
import importlib.util
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
argv = sys.argv[1:]
sys.argv = [sys.argv[0]]
spec = importlib.util.spec_from_file_location('flow', os.path.join(REPO, 'scripts', 'sky130_flow.py'))
flow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flow)


def main():
    pdir, corner, out = argv
    out = os.path.abspath(out)
    import openroadpy as o
    blk_name = 'dram_die_2tile' if os.path.exists(os.path.join(pdir, 'dram_die_2tile.odb')) else 'dram_die'
    B = flow.BLOCKS[blk_name]
    d = flow.load(o, corner, odb=os.path.join(pdir, '%s.odb' % blk_name), macros=B.get('macros', ()))
    t = flow.tcl_logger(d)
    t('read_sdc %s' % os.path.join(pdir, 'design_%s.sdc' % corner))
    t('set_propagated_clock [all_clocks]')
    t('read_spef %s' % os.path.join(pdir, '%s.spef' % blk_name))
    t('report_clock_skew > /dev/null')
    r = d.evalTclString('catch {write_sdf -divider / %s} e; set e' % out)
    print('write_sdf:', r)
    print('SDF', out, os.path.getsize(out))


if __name__ == '__main__':
    main()
