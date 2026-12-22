#!/usr/bin/env python3
"""What the SDC exceptions of the routed die hide (one corner, extracted parasitics).

The die's SDC (scripts/sky130_flow.py, dram_die) has four set_false_path lines. Two silicon bugs
(docs/SEAM_AUDIT.md F15: -hold ck -> dclk, F18: ck -> wck) sat under such lines. This script
loads the design with every set_false_path removed and reports, for each one, the paths it covers
under the plain single-cycle relationship STA then assumes:
  ck -> dclk hold     the CA words (rw_q / cw_q) from the CK-edge latches into dclk
  -through */Z        the macro's tristate data-line writers
  u_sst/PAD -> u_rx   the die's own driver back into its own receiver through the pad
  from reset_n        the external reset into the reset synchronisers
For each: path count, the worst setup / hold slack STA computes, and every endpoint by cell type
(a false path is only acceptable when its endpoints are the ones the comment in the SDC names).
  python scripts/die/sta_exceptions.py <pnr dir> <corner>   -> <pnr dir>/sta_exceptions_<corner>.txt"""
import collections
import importlib.util
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
argv = sys.argv[1:]
sys.argv = [sys.argv[0]]
spec = importlib.util.spec_from_file_location('flow', os.path.join(REPO, 'scripts', 'sky130_flow.py'))
flow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flow)

CASES = (
    ('ck -> dclk (hold false path)', '-from [get_clocks ck] -to [get_clocks dclk]'),
    ('through the tristate writers (*/Z)', '-through [get_pins -hierarchical */Z]'),
    ('own driver -> own receiver (u_sst/PAD -> u_rx/INP)',
     '-through [get_pins -hierarchical {*u_sst/PAD}] -through [get_pins -hierarchical {*u_rx/INP}]'),
    ('from reset_n', '-from [get_ports reset_n]'),
)


def main():
    pdir, corner = argv
    import openroadpy as o
    B = flow.BLOCKS['dram_die']
    src = open(os.path.join(pdir, 'design_%s.sdc' % corner)).read()
    kept = [ln for ln in src.splitlines() if not ln.strip().startswith('set_false_path')]
    lifted = [ln for ln in src.splitlines() if ln.strip().startswith('set_false_path')]
    sdc = os.path.join(pdir, 'design_%s_nofalse.sdc' % corner)
    # reset_n has no input delay in the die's SDC, so without one its paths are not timed at all:
    # taken here as changing with the wck edge, to see every endpoint the reset reaches
    kept.append('set_input_delay 0 -clock [get_clocks wck] [get_ports reset_n]')
    open(sdc, 'w').write('\n'.join(kept) + '\n')
    d = flow.load(o, corner, odb=os.path.join(pdir, 'dram_die.odb'), macros=B.get('macros', ()))
    t = flow.tcl_logger(d)
    t('read_sdc %s' % sdc)
    clocks = t('join [lmap c [all_clocks] {get_name $c}] " "').split()
    flow.margins(t, clocks)
    t('set_propagated_clock [all_clocks]')
    t('read_spef %s' % os.path.join(pdir, 'dram_die.spef'))
    out = ['SDC exceptions of %s, corner %s: every set_false_path lifted' % (pdir, corner)]
    out += ['  lifted: ' + ln.strip() for ln in lifted]
    for name, sel in CASES:
        out.append('')
        out.append('== %s' % name)
        for mm, key in (('max', 'setup'), ('min', 'hold')):
            n = t('llength [find_timing_paths -path_delay %s %s -group_path_count 100000 -endpoint_path_count 1]' % (mm, sel))
            if not n or int(n) == 0:
                out.append('  %s: no paths' % key)
                continue
            s = t('sta::format_time [[lindex [find_timing_paths -path_delay %s %s] 0] slack] 4' % (mm, sel))
            ends = t('join [lmap p [find_timing_paths -path_delay %s %s -group_path_count 100000 -endpoint_path_count 1] '
                     '{set q [get_property $p endpoint]; list [get_full_name $q] [get_property [get_cells -of_objects $q] ref_name]}] "\\n"'
                     % (mm, sel))
            byref = collections.Counter()
            for ln in (ends or '').splitlines():
                m = re.match(r'\{?(\S+?)\}?\s+(\S+)$', ln.strip())
                if m:
                    byref['%s/%s' % (m.group(2), m.group(1).rsplit('/', 1)[-1])] += 1
            out.append('  %s: %s endpoints, worst slack %s ns; endpoints by cell/pin: %s'
                       % (key, n, s, ', '.join('%s x%d' % kv for kv in byref.most_common(12))))
        rep = flow._capture(d, 'report_checks -path_delay min_max %s -format full_clock -digits 3 -fields {input_pin}' % sel) or ''
        keep = [ln for ln in rep.splitlines() if re.search(r'Startpoint|Endpoint|clock \S+ \((rise|fall) edge\)|slack|data arrival', ln)]
        out += ['    ' + ln.strip() for ln in keep[:24]]
    p = os.path.join(pdir, 'sta_exceptions_%s.txt' % corner)
    open(p, 'w').write('\n'.join(out) + '\n')
    print('\n'.join(out))


if __name__ == '__main__':
    main()
