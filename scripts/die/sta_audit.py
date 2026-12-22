#!/usr/bin/env python3
"""Timing-constraint audit of the routed die block (one corner), with the extracted parasitics:
  * worst setup and hold slack per launch -> capture clock pair, with the clock edges STA used
    (shows what each multicycle path really checks),
  * recovery / removal (asynchronous reset release) worst slack,
  * paths that an exception removes: the worst path under every set_false_path (re-timed with
    the exception's paths reported unconstrained) -- there must be none that is a real
    single-cycle path,
  * check_setup: unconstrained endpoints, unclocked flops, combinational loops.
  python scripts/die/sta_audit.py <pnr dir> <corner>     -> <pnr dir>/sta_audit_<corner>.txt"""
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


def main():
    pdir, corner = argv
    import openroadpy as o
    B = flow.BLOCKS['dram_die']
    d = flow.load(o, corner, odb=os.path.join(pdir, 'dram_die.odb'), macros=B.get('macros', ()))
    t = flow.tcl_logger(d)
    t('read_sdc %s' % os.path.join(pdir, 'design_%s.sdc' % corner))
    clocks = t('join [lmap c [all_clocks] {get_name $c}] " "').split()
    flow.margins(t, clocks)
    t('set_propagated_clock [all_clocks]')
    t('read_spef %s' % os.path.join(pdir, 'dram_die.spef'))
    cap = lambda c: flow._capture(d, c) or ''
    out = ['STA audit %s corner %s' % (pdir, corner)]

    def path_summary(rep):
        st = re.search(r'Startpoint: (\S+)', rep)
        en = re.search(r'Endpoint: (\S+)', rep)
        sl = re.search(r'(-?\d+\.\d+)\s+slack', rep)
        edges = re.findall(r'(\d+\.\d+)\s+\d+\.\d+\s+clock (\S+) \((rise|fall) edge\)', rep)
        typ = re.search(r'Path Type: (\S+)', rep)
        return '%s slack %s  %s -> %s  edges %s' % (typ.group(1) if typ else '?', sl.group(1) if sl else 'none',
                                                    st.group(1) if st else '-', en.group(1) if en else '-',
                                                    ['%s %s@%s' % (c, rf, tm) for tm, c, rf in edges])
    for a in clocks:
        for b in clocks:
            for k in ('max', 'min'):
                r = cap('report_checks -path_delay %s -from [get_clocks %s] -to [get_clocks %s] -format full_clock -digits 3' % (k, a, b))
                if 'No paths' in r or not r.strip():
                    continue
                out.append('%-4s -> %-4s %s' % (a, b, path_summary(r)))
    for k in ('max', 'min'):
        r = cap('report_checks -path_delay %s -to [get_pins -hierarchical {*/RESET_B */SET_B}] -format full_clock -digits 3' % k)
        out.append('reset pins (%s): %s' % ('recovery' if k == 'max' else 'removal', path_summary(r)))
    # under the exceptions: the same pairs with the false paths lifted, worst case
    r = cap('report_checks -path_delay max -from [get_clocks ck] -to [get_clocks wck] -unconstrained -format end -group_path_count 5')
    out.append('ck -> wck (false path) as unconstrained paths:\n' + '\n'.join(r.strip().splitlines()[-8:]))
    r = cap('report_checks -path_delay max -from [get_ports reset_n] -unconstrained -format end -group_path_count 5')
    out.append('from reset_n (false path):\n' + '\n'.join(r.strip().splitlines()[-8:]))
    r = cap('check_setup -verbose')
    # warning headers only (the lists of ports without input delays are the pad I/O, timed by
    # scripts/die/io_timing.py)
    out.append('check_setup: ' + ('; '.join(l.strip() for l in r.splitlines() if l.startswith(('Warning', 'Error'))) or 'clean'))
    for k in ('max', 'min'):
        out.append('worst %s slack (all): %s' % (k, t('sta::format_time [sta::worst_slack_cmd %s] 4' % k)))
    txt = '\n'.join(out) + '\n'
    open(os.path.join(pdir, 'sta_audit_%s.txt' % corner), 'w').write(txt)
    print(txt)


if __name__ == '__main__':
    main()
