#!/usr/bin/env python3
"""Order of the array macro's column controls at the macro pins (CSL / DSEL / GSAE, the die's data
line drivers), from the routed database with extracted parasitics. macro_pins.py checks the row
controls of each bank (EQ / IN / SAE); this checks the column side, which it did not
(docs/SEAM_AUDIT.md F24).

Sequencer edges (rtl/dram/hbm3_dram_macro_seq.sv; h0 = P1 rising, odd h = falling edges,
wck 5 ns, so h(k+1) - h(k) = 2.5 ns; m_csl = csl_p & csl_n, m_dsel = dsel_p & dsel_n):
  write  h0 data and drivers on (wd, we_g)    h1 CSL on (csl_n), DSEL on (dsel_n)   h2 csl_p on
         h5 CSL off (csl_n)                    h6 DSEL off (dsel_p), drivers off (we_g)
  read   h0 drivers on, precharge (rp_g)       h1 CSL on (csl_n)                     h2 drivers off
         h3 GSAE on, DSEL on (dsel_n)          h4 CSL off (csl_p), DSEL on (dsel_p)  h7 capture
The macro model (rtl/dram/hbm3_dram_macro_model.sv) writes DL into the bank at the falling CSL
only while DSEL is high and GSAE low, and latches the bank whose CSL is high at the rising GSAE.

Checks (arrivals after the launching wck edge, clock latency included; margin > 0 required):
  W1  write latched: CSL fall (h5) before DSEL fall and the drivers' release (h6)
  W2  write data on DL (h0) before the CSL fall (h5)
  R1  CSL high (h1) before the GSAE rise (h3)
  R2  GSAE rise (h3) before the CSL fall (h4)
  R3  precharge released (h2) before DSEL rises (h4)
  R4  DSEL and GSAE high (h4 / h3) before the read capture (h7, capture clock latency of the
      rd_data flops), minus T_DL (DL discharge through DSEL, SPICE; env MACRO_TDL_NS, default 1.0)

  python scripts/die/macro_col_check.py <pnr dir> <corner>   -> <pnr dir>/macro_col_<corner>.txt"""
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
H = 2.5   # half a wck at the sign-off rate


def main():
    pdir, corner = argv
    import openroadpy as o
    B = flow.BLOCKS['dram_die']
    d = flow.load(o, corner, odb=os.path.join(pdir, 'dram_die.odb'), macros=B.get('macros', ()))
    t = flow.tcl_logger(d)
    # the design's SDC without its false paths: the one through the tristate writers (*/Z) hides
    # every path to the macro's DL / DLB pins, also from -unconstrained queries (die31 in the chain:
    # run before sta_exceptions.py had written its no-false-path SDC, W1 / W2 / R3 found no path)
    src = open(os.path.join(pdir, 'design_%s.sdc' % corner)).read()
    sdc = os.path.join(pdir, 'design_%s_colcheck.sdc' % corner)
    open(sdc, 'w').write('\n'.join(ln for ln in src.splitlines()
                                   if not ln.strip().startswith('set_false_path')) + '\n')
    t('read_sdc %s' % sdc)
    t('set_propagated_clock [all_clocks]')
    t('read_spef %s' % os.path.join(pdir, 'dram_die.spef'))
    cap = lambda c: flow._capture(d, c) or ''
    blk = d.getBlock()
    mac = [i.getName() for i in blk.getInsts() if i.getMaster().getName().startswith('dram_macro_')][0]

    def edge0(rep, launch):
        # the launching edge's time in the path: a constrained path prints it (rise 0 / 5, fall 2.5);
        # an unconstrained one starts at the flop's clock pin, from the first edge (rise 0, fall 2.5)
        m = re.search(r'^\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+clock wck \((rise|fall) edge\)', rep, re.M)
        return float(m.group(2)) if m else (H if launch == 'f' else 0.0)

    def arr(kind, pins, launch, edge, thru=None):
        """min / max arrival at any of pins, paths launched by the wck rise / fall, pin rising / falling;
        with thru: paths through those pins (rising / falling there) to pins"""
        frm = {'r': '-rise_from', 'f': '-fall_from'}[launch]
        if thru:
            to = '%s [get_pins {%s}] -to' % ({'r': '-rise_through', 'f': '-fall_through'}[edge], thru)
        else:
            to = {'r': '-rise_to', 'f': '-fall_to'}[edge]
        rep = cap('report_checks -unconstrained -path_delay %s %s [get_clocks wck] %s [get_pins {%s}] -digits 3'
                  % (kind, frm, to, pins))
        m = re.search(r'(-?\d+\.\d+)\s+data arrival time', rep)
        e = re.search(r'Endpoint:\s+(\S+)', rep)
        return (float(m.group(1)) - edge0(rep, launch) if m else None), (e.group(1) if e else '-')

    def teb_arr(kind):
        # TE_B is not a path end: take the paths through a rising TE_B (driver released) on to the
        # rd_data flops (the reads' capture, the path of the */Z exception) and read the arrival at the
        # macro's DL pin (TE_B -> Z disable included)
        rep = cap('report_checks -unconstrained -path_delay %s -rise_from [get_clocks wck] -rise_through [get_pins {%s}] '
                  '-to [get_pins {%s/DL*}] -digits 3' % (kind, teb, mac))
        m = re.search(r'^\s+-?\d+\.\d+\s+(-?\d+\.\d+)\s+[\^v]\s+(\S+/DLB?\d+)\s', rep, re.M)
        if not m and os.environ.get('MCC_DEBUG'):
            print('TEB_DEBUG len %d' % len(rep), repr(rep[:300]), 'report_checks -unconstrained -path_delay %s -rise_from [get_clocks wck] -rise_through [get_pins {%s}] -to [get_pins {%s/DL*}] -digits 3' % (kind, teb, mac))
        return (float(m.group(1)) - edge0(rep, 'r'), m.group(2)) if m else (None, '-')

    out = ['macro %s, corner %s, sdc %s: column control order at the macro pins (ns after the launching edge, clock latency included)' % (mac, corner, os.path.basename(sdc))]
    tdl = float(os.environ.get('MACRO_TDL_NS', '1.0'))
    csl = ' '.join('%s/CSL%d' % (mac, b) for b in range(16))
    dl = '%s/DL* %s/DLB*' % (mac, mac)
    teb = '*g_drv*/TE_B'
    cap('set ::mcc_d {}; foreach c [get_cells -of_objects [get_pins -of_objects [get_nets {u_core.rd_data*}] '
        '-filter "direction==output"]] {lappend ::mcc_d [get_pins [get_full_name $c]/D]}')
    v = {}
    # first: OpenSTA finds no path through TE_B once other path queries ran in the session
    v['teb_r_h6_min'] = teb_arr('min')          # TE_B rising = driver released
    v['teb_r_h2_max'] = teb_arr('max')
    v['csl_f_h5_max'] = arr('max', csl, 'f', 'f')
    v['dsel_f_h6_min'] = arr('min', mac + '/DSEL', 'r', 'f')
    v['dl_h0_max_r'] = arr('max', dl, 'r', 'r')
    v['dl_h0_max_f'] = arr('max', dl, 'r', 'f')
    v['csl_f_h5_min'] = arr('min', csl, 'f', 'f')
    v['csl_r_h1_max'] = arr('max', csl, 'f', 'r')
    v['gsae_r_h3_min'] = arr('min', mac + '/GSAE', 'f', 'r')
    v['gsae_r_h3_max'] = arr('max', mac + '/GSAE', 'f', 'r')
    v['csl_f_h4_min'] = arr('min', csl, 'r', 'f')
    v['dsel_r_h4_min'] = arr('min', mac + '/DSEL', 'r', 'r')
    v['dsel_r_h4_max'] = arr('max', mac + '/DSEL', 'r', 'r')
    v['dsel_r_h3_max'] = arr('max', mac + '/DSEL', 'f', 'r')
    # capture clock latency of the rd_data flops (falling-edge flops; earliest clock = least time)
    rep = cap('report_checks -path_delay max -fall_to $::mcc_d -digits 3')
    rep += cap('report_checks -path_delay min -to $::mcc_d -digits 3')
    # capture clock latency: the clock network delay of the capture side (the second one in each
    # path), smallest of the worst setup and the worst hold path of the rd_data flops
    lats = []
    for blk_ in rep.split('Startpoint:')[1:]:
        cl = re.findall(r'^\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+clock network delay', blk_, re.M)
        if len(cl) >= 2:
            lats.append(float(cl[1][0]))
    v['cap_lat'] = (min(lats) if lats else None, 'rd_data flops, capture clock network delay (min of %d paths)' % len(lats))
    for k, (a, e) in v.items():
        out.append('  %-14s %8s  %s' % (k, '%.3f' % a if a is not None else '-', e))
    g = lambda k: v[k][0]
    chk = []
    if None not in (g('csl_f_h5_max'), g('dsel_f_h6_min'), g('teb_r_h6_min')):
        chk.append(('W1', H + min(g('dsel_f_h6_min'), g('teb_r_h6_min')) - g('csl_f_h5_max'),
                    'write: CSL off (h5) before DSEL off / drivers released (h6)'))
    dlx = max(x for x in (g('dl_h0_max_r'), g('dl_h0_max_f')) if x is not None) if (g('dl_h0_max_r') or g('dl_h0_max_f')) else None
    if None not in (dlx, g('csl_f_h5_min')):
        chk.append(('W2', 5 * H + g('csl_f_h5_min') - dlx, 'write: data on DL (h0) before CSL off (h5)'))
    if None not in (g('csl_r_h1_max'), g('gsae_r_h3_min')):
        chk.append(('R1', 2 * H + g('gsae_r_h3_min') - g('csl_r_h1_max'), 'read: CSL on (h1) before GSAE on (h3)'))
    if None not in (g('gsae_r_h3_max'), g('csl_f_h4_min')):
        chk.append(('R2', H + g('csl_f_h4_min') - g('gsae_r_h3_max'), 'read: GSAE on (h3) before CSL off (h4)'))
    if None not in (g('teb_r_h2_max'), g('dsel_r_h4_min')):
        chk.append(('R3', 2 * H + g('dsel_r_h4_min') - g('teb_r_h2_max'), 'read: precharge released (h2) before DSEL on (h4)'))
    if None not in (g('dsel_r_h4_max'), g('cap_lat')):
        drv = max(g('dsel_r_h4_max'), (g('dsel_r_h3_max') or -1e9) - H, g('gsae_r_h3_max') - H)
        chk.append(('R4', 3 * H + g('cap_lat') - drv - tdl,
                    'read: DSEL and GSAE on (h4) + T_DL %.1f ns before the capture (h7)' % tdl))
    for n, m, txt in chk:
        out.append('%s %-4s margin %7.3f ns  %s' % ('ok  ' if m > 0 else 'FAIL', n, m, txt))
    ok = len(chk) == 6 and all(m > 0 for _, m, _ in chk)
    out.append('COL_CHECK %s: %d checks, worst %s' % ('PASS' if ok else 'FAIL', len(chk),
                                                     min(chk, key=lambda c: c[1])[0] if chk else '-'))
    txt = '\n'.join(out) + '\n'
    open(os.path.join(pdir, 'macro_col_%s.txt' % corner), 'w').write(txt)
    print(txt)


if __name__ == '__main__':
    main()
