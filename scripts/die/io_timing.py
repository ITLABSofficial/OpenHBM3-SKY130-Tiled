#!/usr/bin/env python3
"""Pad-level I/O timing of the routed die block (OpenROAD, extracted parasitics of the database):

  python scripts/die/io_timing.py <pnr dir> <tt|ss|ff>   -> <pnr dir>/io_timing_<corner>.json

The clocks of the block are defined at the receiver outputs (u_rx_wck/Q, u_rx_ck/Q); the CK / WCK
pads are their sources, so the receiver delay (Liberty of ct_rx, this corner) is the clocks' source
latency. With an input delay of 0 at the R / C pads (relative to CK, both edges: DDR) and the DQ
pads (relative to WCK, both edges), the setup and hold slacks of those paths are the window the host
must keep: a data edge may come up to <setup slack> after the clock edge at the pad and must stay
until <-hold slack> before... (positive hold slack: the data may change that much before the edge).
Outputs (DQ, read data; dclk_o / locked_o are test outputs): the delay from the WCK pad edge to the
DQ pad (clock-to-out), min and max, at an output load of 2 pF (bond wire + tester).
"""
import json
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts'))
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location('flow', os.path.join(REPO, 'scripts', 'sky130_flow.py'))
flow = importlib.util.module_from_spec(spec)
sys.argv = [sys.argv[0]] + sys.argv[1:]
spec.loader.exec_module(flow)


def rx_delay(corner):
    txt = open(os.path.join(REPO, 'netlists', 'sky130', 'phy_analog', 'ct_rx_%s.lib' % corner)).read()
    return float(re.search(r'cell_rise \(scalar\) \{ values \("([\d.]+)"\)', txt).group(1))


def main():
    d_, corner = sys.argv[1], sys.argv[2]
    import openroadpy as o
    blk_name = 'dram_die_2tile' if os.path.exists(os.path.join(d_, 'dram_die_2tile.odb')) else 'dram_die'
    B = flow.BLOCKS[blk_name]
    d = flow.load(o, corner, odb=os.path.join(d_, '%s.odb' % blk_name), macros=B['macros'])
    t = flow.tcl_logger(d)
    rxd = rx_delay(corner)
    scale = float(os.environ.get('IO_SCALE', '1.0'))   # every clock period and window
    sdc = flow.sdc_text(B, scale) + '''
# pad-level I/O: receiver delay as the clocks' source latency; inputs at 0 at the pads, both edges
set_clock_latency -source %(r).4f [get_clocks {wck ck}]
# (the latency is included: an input delay of 0 is a data edge at the pad with the clock edge at its pad)
set_input_delay 0 -source_latency_included -network_latency_included -clock ck [get_ports {r[*] c[*]}]
set_input_delay 0 -source_latency_included -network_latency_included -clock ck -clock_fall -add_delay [get_ports {r[*] c[*]}]
set_input_delay 0 -source_latency_included -network_latency_included -clock wck [get_ports {dq[*]}]
set_input_delay 0 -source_latency_included -network_latency_included -clock wck -clock_fall -add_delay [get_ports {dq[*]}]
set_output_delay 0 -source_latency_included -network_latency_included -clock wck [get_ports {dq[*]}]
set_output_delay 0 -source_latency_included -network_latency_included -clock wck -clock_fall -add_delay [get_ports {dq[*]}]
set_load 2.0 [get_ports {dq[*] dclk_o locked_o}]
''' % dict(r=rxd)
    sfx = '' if scale == 1.0 else '_x%g' % scale
    p = os.path.join(d_, 'io_%s%s.sdc' % (corner, sfx))
    open(p, 'w').write(sdc)
    t('read_sdc %s' % p)
    t('read_spef %s' % os.path.join(d_, '%s.spef' % blk_name))
    t('set_propagated_clock [all_clocks]')
    res = dict(corner=corner, rx_delay_ns=rxd)

    def worst(kind, frm=None, to=None, thr=None):
        args = ''
        for th in (thr or []):
            args += ' -through [get_pins {%s}]' % th
        if frm:
            args += ' -from [get_ports {%s}]' % frm
        if to:
            args += ' -to [get_ports {%s}]' % to
        rep = flow._capture(d, 'report_checks -path_delay %s%s -digits 3' % (kind, args))
        v = [float(x) for x in re.findall(r'(-?\d+\.\d+)\s+slack \((?:MET|VIOLATED)\)', rep or '')]
        return min(v) if v else None

    res['rc_setup_slack_ns'] = worst('max', frm='r[*] c[*]')
    res['rc_hold_slack_ns'] = worst('min', frm='r[*] c[*]')
    res['dq_in_setup_slack_ns'] = worst('max', frm='dq[*]')
    res['dq_in_hold_slack_ns'] = worst('min', frm='dq[*]')
    res['dq_out_setup_slack_ns'] = worst('max', to='dq[*]')
    res['dq_out_hold_slack_ns'] = worst('min', to='dq[*]')
    open(os.path.join(d_, 'io_out_path_%s%s.rpt' % (corner, sfx)), 'w').write(
        flow._capture(d, 'report_checks -path_delay max -to [get_ports {dq[*]}] -format full_clock_expanded -digits 3') or '')
    # per DQ bit (the host trains the write data per bit): setup + hold slack = the margin left
    # when the bit is placed at its best position against WCK (negative: no position works)
    per = {}
    for i in range(80):
        s_ = worst('max', frm='dq[%d]' % i)
        h_ = worst('min', frm='dq[%d]' % i)
        if s_ is not None and h_ is not None:
            per[i] = (s_, h_, s_ + h_)
    res['dq_in_per_bit_margin_ns'] = dict(min=min(v[2] for v in per.values()), max=max(v[2] for v in per.values()),
                                          worst_bit=min(per, key=lambda k: per[k][2])) if per else None
    res['dq_in_per_bit'] = {str(k): [round(a, 3), round(b, 3)] for k, (a, b, c) in per.items()}
    # per DQ bit, read data: clock-to-out max / min (both WCK edges) through the data input (A)
    # of the pre-driver; the bit's data-valid window is the bit time (WCK / 2) less that spread.
    # The host trains read data per bit, so the spread between bits costs nothing, the spread
    # within a bit does. The output enable (pin B) only turns the stage on before a burst and
    # off after it: reported apart (its clock-to-out against the data's)
    ui = B['wck'] * scale / 2
    outp, enp = {}, {}
    for i in range(80):
        pa = ['g_dq\\[%d\\].u_tx.u_up/A g_dq\\[%d\\].u_tx.u_dn/A' % (i, i)]
        pb = ['g_dq\\[%d\\].u_tx.u_up/B g_dq\\[%d\\].u_tx.u_dn/B' % (i, i)]
        s_, h_ = worst('max', to='dq[%d]' % i, thr=pa), worst('min', to='dq[%d]' % i, thr=pa)
        if s_ is not None and h_ is not None:
            outp[i] = (round(ui - s_, 3), round(h_, 3))
        s_, h_ = worst('max', to='dq[%d]' % i, thr=pb), worst('min', to='dq[%d]' % i, thr=pb)
        if s_ is not None and h_ is not None:
            enp[i] = (round(ui - s_, 3), round(h_, 3))
    if outp:
        res['dq_out_per_bit_c2o_ns'] = {str(k): list(v) for k, v in outp.items()}
        win = {k: ui - (a - b) for k, (a, b) in outp.items()}
        res['dq_out_per_bit_valid_ns'] = dict(min=round(min(win.values()), 3), max=round(max(win.values()), 3),
                                              worst_bit=min(win, key=win.get))
        res['dq_out_c2o_range_ns'] = [min(b for a, b in outp.values()), max(a for a, b in outp.values())]
    # The same per bit, as the pin really switches. The DDR mux (rtl/tech/sky130_shim.v,
    # x = !clk & f | clk & r) passes r while WCK is high and f while it is low; r and f change
    # in the other half (f at the rising, r at the falling edge), so the pin changes at the select
    # edge, not when the data reaches the mux. The STA figure above takes the data's arrival
    # (from the edge before) as the transition, a path the mux masks, and so is pessimistic.
    # Here: sel_r / sel_f = WCK rise / fall through the mux's select pins (B1 / A1_N) to the pad,
    # absolute times from the rise edge at 0; the high-half bit (r) is valid from sel_r max to
    # sel_f min, the low-half bit (f) from sel_f max to sel_r min + WCK. Data setup at the mux:
    # the data through A2_N (f) / B2 (r) to the pad must arrive before its half's select edge.
    T = B['wck'] * scale

    def arr(kind, thr, rf, i):
        r_ = flow._capture(d, 'report_checks -path_delay %s -through [get_pins {%s}] -%s_to [get_ports {dq[%d]}] -digits 3'
                           % (kind, thr, rf, i)) or ''
        m_ = re.findall(r'(-?\d+\.\d+)\s+data arrival time', r_)
        return float(m_[0]) if m_ else None
    sel = {}
    for i in range(80):
        um = 'u_core.u_dig.g_lane\\[%d\\].u_lane.u_o.u_ddrmux.um' % i
        v = {}
        for kind in ('max', 'min'):
            for nm, pin in (('r', 'B1'), ('f', 'A1_N'), ('dr', 'B2'), ('df', 'A2_N')):
                xs = [arr(kind, '%s/%s' % (um, pin), rf, i) for rf in ('rise', 'fall')]
                xs = [x for x in xs if x is not None]
                if xs:
                    v[nm + '_' + kind] = (max if kind == 'max' else min)(xs)
        if all(k in v for k in ('r_max', 'r_min', 'f_max', 'f_min', 'dr_max', 'df_max')):
            # the data of a half is launched an edge before its select: f at the rise before the
            # fall that selects it, r at the fall before the rise (+ WCK) that selects it
            hi = v['f_min'] - v['r_max']
            lo = v['r_min'] + T - v['f_max']
            su_f = v['f_min'] - v['df_max']
            su_r = v['r_min'] + T - v['dr_max']
            sel[i] = dict(high_ns=round(hi, 3), low_ns=round(lo, 3), setup_f_ns=round(su_f, 3), setup_r_ns=round(su_r, 3))
    if sel:
        res['dq_out_per_bit_pin'] = {str(k): v for k, v in sel.items()}
        wv = {k: min(v['high_ns'], v['low_ns']) for k, v in sel.items()}
        sv = {k: min(v['setup_f_ns'], v['setup_r_ns']) for k, v in sel.items()}
        res['dq_out_pin_window_ns'] = dict(min=round(min(wv.values()), 3), max=round(max(wv.values()), 3),
                                           worst_bit=min(wv, key=wv.get))
        res['dq_out_mux_setup_ns'] = dict(min=round(min(sv.values()), 3), worst_bit=min(sv, key=sv.get))
    if enp:
        res['dq_oe_per_bit_c2o_ns'] = {str(k): list(v) for k, v in enp.items()}
        # the enable's latest arrival against the data's earliest of the same bit
        res['dq_oe_minus_data_ns_max'] = round(max(enp[k][0] - outp[k][1] for k in enp if k in outp), 3)
    open(os.path.join(d_, 'io_timing_%s%s.json' % (corner, sfx)), 'w').write(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
