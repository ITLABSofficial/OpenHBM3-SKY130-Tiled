#!/usr/bin/env python3
"""Arrival times at the DRAM array macro's input pins (the macro Liberty has no timing arcs, so STA
does not check these paths: the sequencer's WCK phases set the order of IN / EQ / SAE / CSL /
GSAE / DSEL). Reported per pin group: the latest arrival (max path) and the earliest (min path)
after the launching clock edge, with extracted parasitics, so that the spacing the sequencer
gives (in WCK cycles) can be compared with the skew of the group.

  python scripts/die/macro_pins.py <pnr dir> <corner>      -> <pnr dir>/macro_pins_<corner>.txt"""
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

GROUPS = [('IN', r'^IN\d+_\d+$'), ('INB', r'^INB\d+_\d+$'), ('EQ', r'^EQ\d+$'), ('SAE', r'^SAE\d+$'),
          ('SAEB', r'^SAEB\d+$'), ('CSL', r'^CSL\d+$'), ('GEQ', r'^GEQ$'), ('GSAE', r'^GSAE$'),
          ('GSAEB', r'^GSAEB$'), ('DSEL', r'^DSEL$')]


def main():
    pdir, corner = argv[0], argv[1]
    tile_filter = argv[2] if len(argv) > 2 else ''
    import openroadpy as o
    blk_name = 'dram_die_2tile' if os.path.exists(os.path.join(pdir, 'dram_die_2tile.odb')) else 'dram_die'
    B = flow.BLOCKS[blk_name]
    d = flow.load(o, corner, odb=os.path.join(pdir, '%s.odb' % blk_name), macros=B.get('macros', ()))
    t = flow.tcl_logger(d)
    t('read_sdc %s' % os.path.join(pdir, 'design_%s.sdc' % corner))
    t('set_propagated_clock [all_clocks]')
    t('read_spef %s' % os.path.join(pdir, '%s.spef' % blk_name))
    cap = lambda c: flow._capture(d, c) or ''
    blk = d.getBlock()
    inst = None
    for i in (blk.getInsts() if blk else []):
        if i.getMaster().getName().startswith('dram_macro_'):
            if not tile_filter or tile_filter in i.getName().replace('\\', ''):
                inst = i.getName()
    pins = collections.defaultdict(list)
    for i in blk.getInsts():
        if i.getName() != inst:
            continue
        for it in i.getITerms():
            nm = it.getMTerm().getName()
            if it.getNet() is None or not it.isInputSignal():
                continue
            for g, rx in GROUPS:
                if re.match(rx, nm):
                    pins[g].append(nm)
    out = ['macro %s, corner %s: arrival after the launching clock edge (ns), clock latency included' % (inst, corner)]

    slews = {}

    def arrival(kind, pin, frm='', edge=None):
        to = {'rise': '-rise_to', 'fall': '-fall_to'}.get(edge, '-to')
        rep = cap('report_checks -unconstrained -path_delay %s %s %s [get_pins {%s/%s}] -digits 3 -fields {slew}'
                  % (kind, frm, to, inst, pin))
        # the slew at the macro pin (the last line of the path before the arrival)
        sm = re.findall(r'^\s+(\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+[\^v]\s+\S+/%s\b' % pin, rep, re.M)
        if sm and kind == 'max':
            slews[pin] = max(slews.get(pin, 0.0), float(sm[-1][0]))
        m = re.search(r'(-?\d+\.\d+)\s+data arrival time', rep)
        ck = re.search(r'clock (\w+) \((rise|fall) edge\)', rep)
        return (float(m.group(1)) if m else None), (ck.group(1) + ' ' + ck.group(2) if ck else '-')
    for g, _ in GROUPS:
        ps = sorted(pins.get(g, []))
        if not ps:
            continue
        mx = [(arrival('max', p), p) for p in ps]
        mn = [(arrival('min', p), p) for p in ps]
        mx = [(a, c, p) for (a, c), p in mx if a is not None]
        mn = [(a, c, p) for (a, c), p in mn if a is not None]
        if not mx:
            out.append('%-6s %3d pins: no timed path (constant or unclocked)' % (g, len(ps)))
            continue
        hi = max(mx)
        lo = min(mn) if mn else (None, '-', '-')
        out.append('%-6s %3d pins: latest %.3f (%s, %s), earliest %s (%s, %s), spread of the latest %.3f'
                   % (g, len(ps), hi[0], hi[2], hi[1], '%.3f' % lo[0] if lo[0] is not None else '-', lo[2], lo[1],
                      hi[0] - min(a for a, _, _ in mx)))
    # order of the row controls of each bank, paths from wck registers only (the latest arrival
    # above also has the asynchronous reset paths): the sequencer turns EQ off at P1 and the row
    # select on at P2 (one wck later), SAE on at P0 (two wck after IN); so per bank
    #   EQ max  <  IN min + WCK     (the equaliser is off before the word line rises)
    #   IN max + 2 WCK  >  ... SAE min  (word line -> SAE spacing, reported)
    wck = float(os.environ.get('WCK_NS', '5'))
    frm = '-from [get_clocks wck]'
    # order of the row controls of each bank, per edge, paths from wck registers only (the latest
    # arrival above also has the asynchronous reset paths). The sequencer's schedule
    # (rtl/dram/hbm3_dram_macro_seq.sv): ACT  P1 EQ off, P2 IN on, P0 SAE on;
    #                                     PRE  P1 IN off, P3 SAE off, next P1 EQ on. So per bank
    #   open   EQ fall max      <  IN rise min + 1 wck        (equaliser off before the word line)
    #   sense  IN rise max + 1 wck  <=  SAE rise min + 2 wck   (at least 1 wck of charge sharing)
    #   close  IN fall max      <  EQ rise min + 4 wck        (word line off before the equaliser)
    #   latch  SAE fall max, SAEB rise max  <  EQ rise min + 2 wck  (latch off before equalising)
    worst = {}
    for b in range(16):
        ins = [p for p in pins.get('IN', []) if re.match(r'^IN%d_\d+$' % b, p)]
        if not ins:
            continue
        eqf = arrival('max', 'EQ%d' % b, frm, 'fall')[0]
        eqr = arrival('min', 'EQ%d' % b, frm, 'rise')[0]
        irn = [arrival('min', p, frm, 'rise')[0] for p in ins]
        irx = [arrival('max', p, frm, 'rise')[0] for p in ins]
        ifx = [arrival('max', p, frm, 'fall')[0] for p in ins]
        sar = arrival('min', 'SAE%d' % b, frm, 'rise')[0]
        saf = arrival('max', 'SAE%d' % b, frm, 'fall')[0]
        sbr = arrival('max', 'SAEB%d' % b, frm, 'rise')[0]
        irn, irx, ifx = [[a for a in v if a is not None] for v in (irn, irx, ifx)]
        if None in (eqf, eqr, sar, saf, sbr) or not (irn and irx and ifx):
            out.append('bank %2d: an untimed EQ / IN / SAE edge' % b)
            for k in ('open', 'sense', 'close', 'latch'):
                worst[k] = -1e9
            continue
        mg = dict(open=min(irn) + wck - eqf, sense=sar + 2 * wck - max(irx) - wck,
                  close=eqr + 4 * wck - max(ifx), latch=eqr + 2 * wck - max(saf, sbr))
        out.append('bank %2d: open %.3f, sense %.3f, close %.3f, latch %.3f ns '
                   '(EQ fall %.3f / rise %.3f, IN rise %.3f .. %.3f / fall <= %.3f, SAE rise %.3f / fall %.3f, SAEB rise %.3f)'
                   % (b, mg['open'], mg['sense'], mg['close'], mg['latch'], eqf, eqr, min(irn), max(irx), max(ifx), sar, saf, sbr))
        for k, v in mg.items():
            worst[k] = min(worst.get(k, 1e9), v)
    ok = bool(worst) and all(v > 0 for v in worst.values())
    out.append('ORDER_CHECK %s: row open / sense / close / latch order in every bank, worst margins %s'
               % ('PASS' if ok else 'FAIL', ', '.join('%s %.3f ns' % (k, worst[k]) for k in ('open', 'sense', 'close', 'latch') if k in worst)))
    # slew at every control pin (the macro's SPICE runs drive them with edges of 0.1 ns; the cell
    # library's limit is 1.5 ns). The STA's max-slew report has no limit on these pins (die25:
    # 37 ns at EQ9, SS, not in drv_ss_post.rpt; docs/SEAM_AUDIT.md F12)
    lim = float(os.environ.get('MACRO_SLEW_NS', '1.5'))
    if slews:
        wp = max(slews, key=slews.get)
        nbad = sum(1 for v in slews.values() if v > lim)
        out.append('slew by group: ' + ', '.join('%s %.3f' % (g, max(v for k, v in slews.items() if re.match(rx, k)))
                                                  for g, rx in (('IN', r'IN\d'), ('INB', r'INB'), ('EQ', r'EQ\d'), ('SAE', r'SAE\d'),
                                                                ('SAEB', r'SAEB'), ('CSL', r'CSL'), ('G*/DSEL', r'G|DSEL'))
                                                  if any(re.match(rx, k) for k in slews)))
        out.append('SLEW_CHECK %s: %d control pins, worst %.3f ns at %s, %d above %.2f ns'
                   % ('PASS' if nbad == 0 else 'FAIL', len(slews), slews[wp], wp, nbad, lim))
    else:
        out.append('SLEW_CHECK FAIL: no slew read')
    txt = '\n'.join(out) + '\n'
    open(os.path.join(pdir, 'macro_pins_%s.txt' % corner), 'w').write(txt)
    print(txt)


if __name__ == '__main__':
    main()
