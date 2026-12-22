#!/usr/bin/env python3
"""Static IR drop of the die block with the supply entering where it really does: at the stubs
of the supply pads (4 x VCCD -> VDD, 4 x VSSD -> VSS, 8 x VDDQ), not at an assumed bump array.

PDNSim takes the block's pins of a net as its voltage sources; the die block has none (the pads
are outside it, joined by metal-3 stubs at the block edge: floorplan.power_hook), so without them
it falls back to a 140 um bump grid over the whole die (flip-chip), which is far too optimistic
for a wire-bonded pad ring. Here a 20 um x 2 um pin is put on each supply stub.

Currents: standard cells from report_power (input activity ACT, default 0.2); the SST drivers
(no power in their Liberty) draw IQ mA each from VDDQ (default 5 mA: 40 ohm into the 40 ohm
termination at VDDQ / 2 ... VDDQ, every lane driving at once, DBI ignored = worst case). The
array macro's sense amplifiers draw from the macro's own edge rails (in the grid), their mean
current is < 0.1 mA (one 576-column activation per tRC): not added.

  python scripts/die/ir_pads.py <pnr dir> <corner> [ACT] [IQ_mA]
Writes <pnr dir>/irpads_<corner>.json and irpads_<NET>_<corner>.rpt."""
import json
import os
import re
import sys
import importlib.util

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
argv = sys.argv[1:]
sys.argv = [sys.argv[0]]
spec = importlib.util.spec_from_file_location('flow', os.path.join(REPO, 'scripts', 'sky130_flow.py'))
flow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flow)
sys.path.insert(0, os.path.join(REPO, 'scripts', 'die'))
import floorplan as fpl  # noqa: E402

VDDQ_V = 0.4


# SKY130 average-current limits at Tj = 90 C (tech LEF DCCURRENTDENSITY): mA per um of width,
# mA per via cut
EM_LIM = dict(li1=0.75, met1=2.8, met2=2.8, met3=6.8, met4=6.8, met5=10.17,
              mcon=0.36, via=0.29, via2=0.48, via3=0.48, via4=2.49)


def flow_boxes(net):
    """special-wire rectangles of a net: (layer, x0, y0, x1, y1) in dbu"""
    out = []
    for sw in net.getSWires():
        for b in sw.getWires():
            if not b.isVia():
                out.append((b.getTechLayer().getName(), b.xMin(), b.yMin(), b.xMax(), b.yMax()))
    return out


def em_check(path, boxes, dbu):
    """PDNSim's EM file: one line per element (node0 layer, x, y, node1 layer, x, y, current A).
    A wire element: current / (width x limit), the width the narrowest special-wire rectangle of
    the net on that layer containing the element's midpoint (the standard-cell rails and routed
    pins: 0.48 um); a via element (two layers): its current against the limit of one cut
    (conservative: PDNSim lumps a via array into fewer elements)"""
    if not os.path.exists(path):
        return None
    vias = {('li1', 'met1'): 'mcon', ('met1', 'met2'): 'via', ('met2', 'met3'): 'via2',
            ('met3', 'met4'): 'via3', ('met4', 'met5'): 'via4'}
    by = {}
    for ly, x0, y0, x1, y1 in boxes:
        by.setdefault(ly, []).append((x0, y0, x1, y1))
    worst, n, bad = (0.0, ''), 0, 0
    per = {}
    for i, ln in enumerate(open(path)):
        if i == 0:
            continue
        f = ln.strip().split(',')
        if len(f) < 7:
            continue
        l0, x0, y0, l1, x1, y1 = f[0], float(f[1]), float(f[2]), f[3], float(f[4]), float(f[5])
        cur = abs(float(f[6])) * 1e3
        if l0 != l1:
            key = vias.get(tuple(sorted((l0, l1), key=lambda q: ['li1', 'met1', 'met2', 'met3', 'met4', 'met5'].index(q))))
            if not key:
                continue
            ratio, what = cur / EM_LIM[key], '%s %.2f mA (per cut)' % (key, cur)
        else:
            mx, my = (x0 + x1) / 2 * dbu, (y0 + y1) / 2 * dbu
            w = None
            for bx0, by0, bx1, by1 in by.get(l0, ()):
                if bx0 <= mx <= bx1 and by0 <= my <= by1:
                    ww = min(bx1 - bx0, by1 - by0) / dbu
                    w = ww if w is None else min(w, ww)
            if w is None:
                w = 0.48 if l0 == 'met1' else 1.6
            ratio, what = cur / (w * EM_LIM[l0]), '%s %.2f mA in %.2f um' % (l0, cur, w)
            key = l0
        n += 1
        bad += ratio > 1.0
        per[key] = max(per.get(key, 0.0), round(ratio, 3))
        if ratio > worst[0]:
            worst = (ratio, what + ' at (%.0f, %.0f)' % (x0, y0))
    return dict(elements=n, over_limit=bad, worst_ratio=round(worst[0], 3), worst=worst[1], per_layer=per)


def main():
    pdir, corner = argv[0], argv[1]
    act = float(argv[2]) if len(argv) > 2 else 0.2
    iq = float(argv[3]) if len(argv) > 3 else 5.0
    import openroadpy as o
    blk_name = 'dram_die_2tile' if os.path.exists(os.path.join(pdir, 'dram_die_2tile.odb')) else 'dram_die'
    B = flow.BLOCKS[blk_name]
    # IR_ODB=<file>: another database of the block (e.g. <pdir>/dram_die_cts.odb, placed, no
    # routing: quick look at a floorplan; no SPEF then)
    odb_path = os.environ.get('IR_ODB') or os.path.join(pdir, '%s.odb' % blk_name)
    d = flow.load(o, corner, odb=odb_path, macros=B.get('macros', ()))
    t = flow.tcl_logger(d)
    sdc = os.path.join(pdir, 'design_%s.sdc' % corner)
    if not os.path.exists(sdc):
        open(sdc, 'w').write(flow.sdc_text(B, 1.0))
    t('read_sdc %s' % sdc)
    clocks = t('join [lmap c [all_clocks] {get_name $c}] " "').split()
    flow.margins(t, clocks)
    t('set_propagated_clock [all_clocks]')
    if os.path.exists(os.path.join(pdir, '%s.spef' % blk_name)) and not os.environ.get('IR_ODB'):
        t('read_spef %s' % os.path.join(pdir, '%s.spef' % blk_name))
    # timing first, in the order of sta --post (report_clock_skew updates the propagated clock
    # network before global_connect; the other way round report_power gave -2e13 W of clock power)
    t('report_clock_skew > %s' % os.path.join(pdir, 'irpads_skew_%s.rpt' % corner))
    t('source %s' % os.path.join(flow.PLAT, 'global_connect.tcl'))
    t('global_connect')
    t('set_power_activity -input -activity %g' % act)
    t('report_power > %s' % os.path.join(pdir, 'irpads_power_%s.rpt' % corner))
    blk = d.getBlock()
    od = sys.modules['src.odb.odb']
    um = d.micronToDBU
    die = blk.getDieArea()
    W, H = die.xMax(), die.yMax()
    tech = blk.getTech() if hasattr(blk, 'getTech') else blk.getDataBase().getTech()
    m3 = tech.findLayer('met3')
    netof = dict(vccd='VDD', vssd='VSS', vddq='VDDQ', vssq='VSS', vdda='VPP', noesd='VNWL')
    byname = dict(vblp='VBLP', vpl='VPL')
    npins = {}
    for nm, kind, e, a in fpl.pads():
        net = byname.get(nm) or netof.get(kind)
        if not net:
            continue
        n = blk.findNet(net)
        bt = od.dbBTerm_create(n, 'SRC_%s' % nm)
        bt.setSigType('GROUND' if net == 'VSS' else 'POWER')
        bt.setIoType('INOUT')
        bp = od.dbBPin_create(bt)
        lo, hi = um(a - 10.0), um(a + 10.0)
        w2 = um(2.0)
        box = {'S': (lo, 0, hi, w2), 'N': (lo, H - w2, hi, H), 'W': (0, lo, w2, hi), 'E': (W - w2, lo, W, hi)}[e]
        od.dbBox_create(bp, m3, *box)
        bp.setPlacementStatus('FIRM')
        npins[net] = npins.get(net, 0) + 1
    res = dict(corner=corner, activity=act, sources=npins, sst_mA=iq)
    m = re.search(r'^Total\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)', open(os.path.join(pdir, 'irpads_power_%s.rpt' % corner)).read(), re.M)
    if m:
        res['std_cell_power_W'] = float(m.group(4))
    nsst = 0
    for inst in blk.getInsts():
        if inst.getMaster().getName() == 'sst_out':
            t('set_pdnsim_inst_power -inst {%s} -power %g' % (inst.getName(), iq * 1e-3 * VDDQ_V))
            nsst += 1
    res['sst_instances'] = nsst
    # the macro's own supplies (no standard cells on them): a load of MACRO_MA on the macro, set
    # after the core nets are done (the instance power applies to every net PDNSim analyses)
    macro_ma = float(os.environ.get('MACRO_MA', '5'))
    nets = [('VDD', flow.VDD[corner]), ('VSS', 0.0), ('VDDQ', VDDQ_V)]
    mac = [('VPP', 3.3), ('VNWL', -0.5), ('VBLP', flow.VDD[corner] / 2), ('VPL', flow.VDD[corner] / 2)]
    # ODT_MA: a die-side termination current into VSS per lane. The die has none since die22
    # (hbm3_die_tx: pull-down legs only while driving a 0, into a host that terminates to ground),
    # so the default is 0; ODT_MA=3.9 gives the bound with the die21 base-leg termination
    odt_ma = float(os.environ.get('ODT_MA', '0'))
    res['vss_odt_mA_per_lane'] = odt_ma
    boxes = {}
    for net, v in nets + mac:
        if net == 'VSS':
            # VSS with a die-side termination (ODT_MA per lane, 0 as built): it would take the
            # host's write current (PDNSim: current on a ground net = instance power / VDD)
            for inst in blk.getInsts():
                if inst.getMaster().getName() == 'sst_out':
                    t('set_pdnsim_inst_power -inst {%s} -power %g' % (inst.getName(), odt_ma * 1e-3 * flow.VDD[corner]))
        if net == 'VDDQ':
            for inst in blk.getInsts():
                if inst.getMaster().getName() == 'sst_out':
                    t('set_pdnsim_inst_power -inst {%s} -power %g' % (inst.getName(), iq * 1e-3 * VDDQ_V))
        nn = blk.findNet(net)
        boxes[net] = flow_boxes(nn) if nn else []
        if net == 'VPP':
            res['macro_supply_load_mA'] = macro_ma
        if (net, v) in mac:
            for inst in blk.getInsts():
                if inst.getMaster().getName().startswith('dram_macro_'):
                    t('set_pdnsim_inst_power -inst {%s} -power %g' % (inst.getName(), macro_ma * 1e-3 * abs(v)))
        t('set_pdnsim_net_voltage -net %s -voltage %g' % (net, v))
        rpt = os.path.join(pdir, 'irpads_%s_%s.rpt' % (net, corner))
        sys.stdout.flush()
        fd, keep = os.open(rpt, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644), os.dup(1)
        os.dup2(fd, 1)
        try:
            d.evalTclString('analyze_power_grid -net %s -voltage_file %s -enable_em -em_outfile %s'
                            % (net, rpt[:-4] + '.volt', rpt[:-4] + '.em'))
        except Exception as ex:  # noqa: BLE001
            print('ERROR', ex)
        finally:
            os.dup2(keep, 1)
            os.close(fd)
            os.close(keep)
        txt = open(rpt).read()
        r = {}
        for k, pat in (('worst_V', r'Worstcase IR drop\s*:\s*(\S+)'), ('average_V', r'Average IR drop\s*:\s*(\S+)'),
                       ('worst_pct', r'Percentage drop\s*:\s*(\S+)')):
            mm = re.search(pat, txt)
            if mm:
                r[k] = float(mm.group(1))
        r['bump_fallback'] = 'bump pattern' in txt
        r['em'] = em_check(rpt[:-4] + '.em', boxes.get(net, []), d.micronToDBU(1.0))
        res[net] = r
    json.dump(res, open(os.path.join(pdir, 'irpads_%s.json' % corner), 'w'), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
