"""Floorplan of the SKY130 DRAM die block (open_hbm3_dram_die) inside the pad ring of
scripts/padring/padring.py (die=dram_die, pad list netlists/sky130/phy_analog/padring_dram_die_pins.txt).

The place & route block is the inside of the ring: BLK_W x BLK_H at OFF from the ring's lower left
corner (pads end 200 um, the clamped supply pads 208.5 um, from the die edge). Behind every pad:

  output stage sst_out (73.5 x 310 um) in the edge band, its up half (VDDQ strap) towards the edge;
  receiver ct_rx (25.9 x 14.1 um) next to it, towards the core (DQ), or at the edge (input pads);
  a met3 pin at the block edge, centred on the pad's P_CORE.

Edges: N / S rows run along x, E / W along y; orientation of the output stage so that its cell
y = 0 faces the edge: S R0, N MX, E R90, W R270.
Used by scripts/sky130_flow.py (BLOCKS['dram_die']) and the chip assembly."""
import os
import re

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
PINS = os.environ.get('DIE_PINS') or os.path.join(REPO, 'build', 'padring_2tile', 'ring_pins.txt')
RING_W, RING_H = 4480.0, 5760.0
OFF = 220.0
BLK_W, BLK_H = RING_W - 2 * OFF, RING_H - 2 * OFF
MARGIN = 40.0                  # core area inset: the supply rings of the block
SST_W, SST_H = 73.475, 309.92
RX_W, RX_H = 25.86, 32.0
GAP = 4.0
BAND = SST_H + GAP + RX_H + 6.0          # depth of the I/O band (output stage + receiver)
def _macro_size():
    """SIZE of the array macro's LEF (the control-line driver column made it 43.5 um wider, F12)"""
    lef = os.path.join(REPO, 'netlists', 'sky130', 'dram_macro', 'dram_macro_16x16x576.lef')
    m = re.search(r'SIZE\s+([\d.]+)\s+BY\s+([\d.]+)', open(lef).read())
    return float(m.group(1)), float(m.group(2))


MACRO_W, MACRO_H = _macro_size()
SPINE_Y = 440.0                # central face-to-face digital spine between Tile 0 (MX) and Tile 1 (R0) (T12!)
def _snap_row_mid(y):
    return round(40.8 + (int((y - 40.8) / 2.72) + 0.5) * 2.72, 3)

_mx = round(MARGIN + 240.0 + 3256.7 - MACRO_W, 3)
_my1 = _snap_row_mid(BLK_H - MARGIN - BAND - 120.0 - MACRO_H)
_my0 = _snap_row_mid(_my1 - SPINE_Y - MACRO_H)
MACRO_AT = (_mx, _my0)
# Face-to-face mirror spine (T12): Tile 0 = MX (DL/DLB on TOP edge), Tile 1 = R0 (DL/DLB on BOTTOM edge)!
MACROS_AT = [
    ('u_core.g_tile[0].u_macro', (_mx, _my0), 'MX'),
    ('u_core.g_tile[1].u_macro', (_mx, _my1), 'R0'),
]


def pads():
    """[(name, kind, edge, along_in_block)]"""
    out = []
    for ln in open(PINS):
        f = ln.split()
        if len(f) == 4:
            out.append((f[0], f[1], f[2], float(f[3]) - OFF))
    return out


def port_of(name):
    """block port of a signal pad (None for supplies)"""
    m = re.match(r'(dq|r|c)(\d+)$', name)
    if m:
        return '%s[%s]' % m.groups()
    if name in ('wck', 'ck', 'reset_n', 'dclk_o', 'locked_o', 'vref'):
        return name
    return None


def insts_of(name):
    """(output stage instance, receiver instance) behind a pad; names as in the flat netlist"""
    m = re.match(r'dq(\d+)$', name)
    if m:
        i = m.group(1)
        return 'g_dq[%s].u_tx.u_sst' % i, 'g_dq[%s].u_rx' % i
    m = re.match(r'(r|c)(\d+)$', name)
    if m:
        return None, 'g_ca[%s].u_rx_%s' % (m.group(2), m.group(1))
    return dict(wck=(None, 'u_rx_wck'), ck=(None, 'u_rx_ck'), dclk_o=('u_tx_dclk.u_sst', None),
                locked_o=('u_tx_locked.u_sst', None)).get(name, (None, None))


def place_box(edge, along, w, h, depth):
    """lower-left (x, y) and size of a w x h cell (cell frame) whose y = 0 side is 'depth' um from
    the block edge on 'edge', centred on 'along'; with its orientation"""
    if edge == 'S':
        return (along - w / 2, depth), (w, h), 'R0'
    if edge == 'N':
        return (along - w / 2, BLK_H - depth - h), (w, h), 'MX'
    if edge == 'E':
        return (BLK_W - depth - h, along - w / 2), (h, w), 'R90'
    return (depth, along - w / 2), (h, w), 'R270'


def plan():
    """{instance: (x, y, orient)} and [(port, layer, x0, y0, x1, y1)] of the block"""
    inst, pins = {}, []
    for nm, kind, e, a in pads():
        p = port_of(nm)
        if p:
            hw = 5.0
            if e == 'S':
                pins.append((p, 'met3', a - hw, 0.0, a + hw, 2.0))
            elif e == 'N':
                pins.append((p, 'met3', a - hw, BLK_H - 2.0, a + hw, BLK_H))
            elif e == 'E':
                pins.append((p, 'met3', BLK_W - 2.0, a - hw, BLK_W, a + hw))
            else:
                pins.append((p, 'met3', 0.0, a - hw, 2.0, a + hw))
        tx, rx = insts_of(nm)
        if tx:
            (x, y), _, o = place_box(e, a, SST_W, SST_H, MARGIN)
            inst[tx] = (x, y, o)
        if rx:
            # the receiver is placed R0 on every edge (its metal-4 supply straps then cross the
            # metal-5 stripes of the grid); next to the output stage, towards the core, or at the
            # edge for an input pad
            d = MARGIN + (SST_H + GAP if tx or nm.startswith('dq') else 0.0)
            if e in ('S', 'N'):
                x = a - RX_W / 2
                y = d if e == 'S' else BLK_H - d - RX_H
            else:
                y = a - RX_H / 2
                x = d if e == 'W' else BLK_W - d - RX_W
            inst[rx] = (x, y, 'R0')
    return inst, pins


def check_overlaps():
    """pairs of fixed I/O blocks (and the array macro) closer than 2 um: must be none"""
    inst, _ = plan()
    boxes = []
    for n, (x, y, o) in inst.items():
        w, h = (SST_W, SST_H) if 'sst' in n else (RX_W, RX_H)
        if o in ('R90', 'R270'):
            w, h = h, w
        boxes.append((n, x, y, x + w, y + h))
    for mname, (mx, my), _ in MACROS_AT:
        boxes.append((mname, mx, my, mx + MACRO_W, my + MACRO_H))
    return [(a[0], b[0]) for i, a in enumerate(boxes) for b in boxes[i + 1:]
            if a[1] < b[3] + 2 and b[1] < a[3] + 2 and a[2] < b[4] + 2 and b[2] < a[4] + 2]


def _norm(n):
    return n.replace('\\', '')


def fixed_io(d, blk, t):
    """scripts/sky130_flow.py hook: the I/O instances and the pins of the die block"""
    inst, pins = plan()
    ov = check_overlaps()
    if ov:
        raise SystemExit('floorplan: overlapping blocks %s' % ov[:5])
    by = {_norm(i.getName()): i for i in blk.getInsts()}
    miss = [n for n in inst if n not in by]
    if miss:
        raise SystemExit('floorplan: instances not in the netlist: %s' % miss[:5])
    for n, (x, y, o) in inst.items():
        i = by[n]
        i.setOrient(o)
        i.setLocation(0, 0)
        bb = i.getBBox()
        # origin on a 10 nm grid: every pin shape then on the 5 nm manufacturing grid
        ox = (d.micronToDBU(x) - bb.xMin()) // 10 * 10
        oy = (d.micronToDBU(y) - bb.yMin()) // 10 * 10
        i.setLocation(ox, oy)
        i.setPlacementStatus('FIRM')
    # a band above the array macro kept free of metal 3 / 4 (no via3 there): the MiM top plates of
    # the last row are 1.1 um inside its top edge, a via3 just outside was too close (capm.2b)
    odb = _odb()
    tech = blk.getTech() if hasattr(blk, 'getTech') else blk.getDataBase().getTech()
    for mname, _, mor in MACROS_AT:
        mac = by.get(mname)
        if mac is not None:
            mb = mac.getBBox()
            for ln in ('met3', 'met4'):
                if mor == 'MX':
                    odb.dbObstruction_create(blk, tech.findLayer(ln), mb.xMin(), mb.yMin() - d.micronToDBU(0.8), mb.xMax(), mb.yMin())
                else:
                    odb.dbObstruction_create(blk, tech.findLayer(ln), mb.xMin(), mb.yMax(), mb.xMax(), mb.yMax() + d.micronToDBU(0.8))
    for p, layer, x0, y0, x1, y1 in pins:
        t('place_pin -pin_name {%s} -layer %s -location {%g %g} -pin_size {%g %g}' %
          (p, layer, (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0))
    print('floorplan: %d I/O instances and %d pins fixed' % (len(inst), len(pins)))



def _seq(inst):
    m = inst.getMaster().getName()
    return '__df' in m or '__edf' in m or '__dl' in m or '__sdf' in m


def lane_output_stage(blk, i):
    """the cells of DQ lane i that drive its pad: the pre-driver (u_up / u_dn, the drivers of the
    SST macro's inputs), the lane's enable flop, the DDR output mux (uf / um / uc / ub), the
    rise / fall flops r_q / f_q and the output shift register sh_q with its load multiplexers
    (combinational cells all of whose loads are in the set)"""
    by = {_norm(x.getName()): x for x in blk.getInsts()}
    sst = by['g_dq[%d].u_tx.u_sst' % i]
    L = 'u_core.u_dig.g_lane[%d].u_lane' % i
    S = set()
    for it in sst.getITerms():
        n = it.getNet()
        if n is None or not it.isInputSignal():
            continue
        for jt in n.getITerms():
            if jt.isOutputSignal():
                S.add(jt.getInst().getName())
    pre = set(S)
    for nm in ('uf', 'um', 'uc', 'ub'):
        S.add(by['%s.u_o.u_ddrmux.%s' % (L, nm)].getName())
    insts = {x.getName(): x for x in blk.getInsts()}
    no_expand = set()

    def driver(net):
        for jt in net.getITerms():
            if jt.isOutputSignal():
                return jt.getInst()
        return None
    # inputs of the pre-driver: d (from ub, in the set) and en (the lane's enable flop: taken,
    # its D input, the shared enable, not followed)
    for nm in pre:
        for it in insts[nm].getITerms():
            if it.isInputSignal() and it.getNet() is not None:
                dr = driver(it.getNet())
                if dr is not None and dr.getName() not in S and _seq(dr):
                    S.add(dr.getName())
                    no_expand.add(dr.getName())
    for _ in range(12):
        grown = False
        for nm in list(S):
            if nm in no_expand:
                continue
            c = insts[nm]
            for it in c.getITerms():
                if not it.isInputSignal() or it.getNet() is None:
                    continue
                if it.getMTerm().getName() in ('CLK', 'CLK_N', 'GATE', 'GATE_N', 'RESET_B', 'SET_B'):
                    continue
                dr = driver(it.getNet())
                if dr is None or dr.getName() in S or dr.getMaster().getType() != 'CORE':
                    continue
                on = _norm(it.getNet().getName())
                if _seq(dr):
                    ok = on.startswith(L + '.u_o.') or on.startswith(L + '.sh_q')
                else:
                    ok = all(jt.getInst().getName() in S for jt in it.getNet().getITerms()
                             if jt.isInputSignal())
                if ok:
                    S.add(dr.getName())
                    grown = True
        if not grown:
            break
    return sst, [insts[n] for n in sorted(S)]


def pad_side(d, blk, t):
    """NOT USED (die9: tried, failed): with the N / E channels between the macro and the DQ slices
    only 63 / 93 um wide, the ~10 nets per lane that then cross them (tx_i[7:0], load, enable)
    congested global routing (GRT-0116) and detailed placement failed (DPL-0036). Kept for a
    floorplan with wider channels. Better: a full-cycle register stage at the pad (two nets per
    lane), with the read latency compensated one wck earlier (docs/SKY130.md section 13).

    scripts/sky130_flow.py hook after global placement (key post_gpl): the output stage of every DQ lane next
    to the slice of its pad (detailed placement legalises it there). Placed with the lane, its
    clock-selected DDR mux drove a 2 mm net to the pre-driver at the pad (5.2 .. 8.1 ns from the
    wck pad to the DQ pad, 3 ns between the bits); here the long nets are the shift register's
    inputs, full-cycle data paths that the repair buffers"""
    die = blk.getDieArea()
    cx, cy = (die.xMin() + die.xMax()) // 2, (die.yMin() + die.yMax()) // 2
    um = d.micronToDBU
    n_all = 0
    for i in range(80):
        sst, cells = lane_output_stage(blk, i)
        b = sst.getBBox()
        # the macro's edge facing the core: the cells start 12 um beyond it
        dist = dict(W=b.xMin() - die.xMin(), E=die.xMax() - b.xMax(), S=b.yMin() - die.yMin(), N=die.yMax() - b.yMax())
        e = min(dist, key=dist.get)
        mx, my = (b.xMin() + b.xMax()) // 2, (b.yMin() + b.yMax()) // 2
        if e == 'W':
            x0, y0 = b.xMax() + um(12), my
        elif e == 'E':
            x0, y0 = b.xMin() - um(12) - um(24), my
        elif e == 'S':
            x0, y0 = mx - um(12), b.yMax() + um(12)
        else:
            x0, y0 = mx - um(12), b.yMin() - um(12) - um(14)
        for k, c in enumerate(cells):
            c.setLocation(x0 + (k % 8) * um(3.0), y0 + (k // 8) * um(2.72))
            c.setPlacementStatus('PLACED')
        n_all += len(cells)
    print('pad_side: %d cells of 80 lane output stages moved to their pads (%.1f per lane)' % (n_all, n_all / 80.0))


def dq_repeaters(d, blk, t, step=500.0):
    """scripts/sky130_flow.py hook after global placement (key post_gpl): repeaters on the net from
    every lane's DDR output mux to the pre-driver at its pad (about 2 mm). The mux selects with
    wck, so for the repair this net belongs to the clock network (OpenROAD's clock network ignores
    the clock-sense stop of the SDC): repair_design leaves it (die5..die7: a21o_1, 5.6 ns),
    repair_clock_nets with a wire limit after the clock tree also put repeaters into the tree
    (die8 / die10: 1.3 ns hops, hold -0.32 ns), before it, with the roots protected, it stops
    (ODB-1105). Here: the mux's buffer ub next to the mux, then a buf_16 every 'step' um on the
    straight line to the loads; detailed placement legalises them"""
    odb = _odb()
    um = d.micronToDBU
    mbuf = blk.getDataBase().findMaster('sky130_fd_sc_hd__buf_16')
    by = {_norm(x.getName()): x for x in blk.getInsts()}
    mbb = macro_bbox(blk)
    n_rep = 0
    for i in range(80):
        L = 'u_core.u_dig.g_lane[%d].u_lane.u_o.u_ddrmux.' % i
        uc, ub = by[L + 'uc'], by[L + 'ub']
        cx, cy = uc.getLocation()
        ub.setLocation(cx + um(3.0), cy)
        ub.setPlacementStatus('PLACED')
        out = [it for it in ub.getITerms() if it.isOutputSignal()][0]
        net = out.getNet()
        loads = [it for it in net.getITerms() if it.isInputSignal()]
        lx = sum(it.getInst().getLocation()[0] for it in loads) // len(loads)
        ly = sum(it.getInst().getLocation()[1] for it in loads) // len(loads)
        # repeaters every 'step' um on the way to the loads, around the array macro when it lies
        # across the straight line (die25: placed on the line, legalised to the macro's edge, the
        # route went around it, up to 5 mm of metal 1-3 between two repeaters, 3.8 ns slew; F12)
        pts = _along(_waypoints((cx, cy), (lx, ly), mbb, um(MACRO_GAP)), um(step))
        if not pts:
            continue
        # the chain ub -> r1 -> ... -> rk -> loads: the original net keeps ub and r1's input
        prev = net
        for j, (px, py) in enumerate(pts, 1):
            r = odb.dbInst_create(blk, mbuf, 'dqrep_%d_%d' % (i, j))
            r.setLocation(int(px), int(py))
            r.setPlacementStatus('PLACED')
            a = r.findITerm('A')
            x = r.findITerm('X')
            nn = odb.dbNet_create(blk, 'dqrep_n_%d_%d' % (i, j))
            nn.setSigType('SIGNAL')
            a.connect(prev)
            x.connect(nn)
            prev = nn
            n_rep += 1
        for it in loads:
            it.disconnect()
            it.connect(prev)
    n_en = _lane_enables(d, blk, by, um, mbuf, odb, step, mbb)
    print('dq_repeaters: %d repeaters on the 80 DQ output nets, %d on the enables' % (n_rep, n_en))


def _lane_enables(d, blk, by, um, mbuf, odb, step, mbb):
    """the lane's output enable (hbm3_dram_lane_en: flops le, eh, en and eh's multiplexer) next to
    its DDR output mux, and repeaters on en to the pre-driver at the pad: placed at the pad (its one
    load), its input from the lane pair's load strobe crossed the array macro, a register-to-register
    path of ~5 ns wire, the slowest path at SS (die14: -1.34 ns at WCK 5 ns). Here the enable leaves
    the lane like the data, through repeaters to the pre-driver (an output path, as the data)"""
    def driver(net):
        for it in net.getITerms():
            if it.isOutputSignal():
                return it.getInst()
        return None
    nets = {_norm(n.getName()): n for n in blk.getNets()}
    n_rep = 0
    for i in range(80):
        P = 'u_core.u_dig.g_lane[%d].u_en.' % i
        uc = by['u_core.u_dig.g_lane[%d].u_lane.u_o.u_ddrmux.uc' % i]
        cx, cy = uc.getLocation()
        le_n, eh_n = nets.get(P + 'le'), nets.get(P + 'eh')
        if le_n is None or eh_n is None:
            continue
        le_f, eh_f = driver(le_n), driver(eh_n)
        # eh's D: its hold multiplexer (eh <= le ? txen : eh)
        cells = [le_f, eh_f]
        dnet = eh_f.findITerm('D').getNet()
        mx = driver(dnet) if dnet is not None else None
        isff = lambda c: c.getMaster().getName().split('__')[-1].startswith('df')
        if mx is not None and not isff(mx):
            cells.append(mx)
        en_f = None
        ed_n = nets.get(P + 'ed')
        if ed_n is not None:
            # the enable widened by one wck each side (7e9fef0): flop ed (D = eh), the OR of
            # eh_nx / eh / ed, flop en (D = the OR)
            ed_f = driver(ed_n)
            cells.append(ed_f)
            for it in ed_n.getITerms():
                g = it.getInst()
                if not it.isInputSignal() or isff(g):
                    continue
                for o_ in g.getITerms():
                    if o_.isOutputSignal() and o_.getNet() is not None:
                        for it2 in o_.getNet().getITerms():
                            if it2.isInputSignal() and it2.getMTerm().getName() == 'D' and isff(it2.getInst()):
                                en_f = it2.getInst()
                                if g not in cells:
                                    cells.append(g)
        else:
            # en: the flop whose D is eh and whose Q drives the pre-driver
            for it in eh_n.getITerms():
                if it.isInputSignal() and it.getMTerm().getName() == 'D':
                    en_f = it.getInst()
        if en_f is None:
            continue
        cells.append(en_f)
        for k, c in enumerate(cells):
            c.setLocation(cx + um(6.0 + 3.0 * k), cy + um(2.72))
            c.setPlacementStatus('PLACED')
        out = en_f.findITerm('Q').getNet()
        loads = [it for it in out.getITerms() if it.isInputSignal()]
        if not loads:
            continue
        lx = sum(it.getInst().getLocation()[0] for it in loads) // len(loads)
        ly = sum(it.getInst().getLocation()[1] for it in loads) // len(loads)
        pts = _along(_waypoints((cx, cy + um(2.72)), (lx, ly), mbb, um(MACRO_GAP) + um(6)), um(step))
        k = len(pts)
        prev = out
        for j, (px, py) in enumerate(pts, 1):
            r = odb.dbInst_create(blk, mbuf, 'enrep_%d_%d' % (i, j))
            r.setLocation(int(px), int(py))
            r.setPlacementStatus('PLACED')
            nn = odb.dbNet_create(blk, 'enrep_n_%d_%d' % (i, j))
            nn.setSigType('SIGNAL')
            r.findITerm('A').connect(prev)
            r.findITerm('X').connect(nn)
            prev = nn
            n_rep += 1
        if k >= 1:
            for it in loads:
                it.disconnect()
                it.connect(prev)
    return n_rep

MACRO_GAP = 20.0       # um between the array macro's edge and repeaters placed around it


def macro_bboxes(blk):
    """individual placed bounding boxes of all array macro tiles (dbu)"""
    bbs = []
    for x in blk.getInsts():
        if x.getMaster().getName().startswith('dram_macro_'):
            b = x.getBBox()
            bbs.append((b.xMin(), b.yMin(), b.xMax(), b.yMax()))
    if not bbs:
        raise SystemExit('macro_bboxes: no dram_macro_* instance')
    return sorted(bbs, key=lambda b: (b[1], b[0]))


def macro_bbox(blk):
    """combined placed bounding box of all array macro tiles (dbu)"""
    bbs = macro_bboxes(blk)
    return (min(b[0] for b in bbs), min(b[1] for b in bbs), max(b[2] for b in bbs), max(b[3] for b in bbs))


def _waypoints(p0, p1, bb, g):
    """corners of a path from p0 to p1 around the box bb when the box blocks every monotone
    (staircase) route between them: the macro spans their extent in one direction and lies between
    them in the other. The side with the shorter detour; corners g outside the box"""
    (x0, y0), (x1, y1) = p0, p1
    xa, ya, xb, yb = bb
    if xa <= min(x0, x1) and max(x0, x1) <= xb and ((y0 < ya and y1 > yb) or (y1 < ya and y0 > yb)):
        xs = xa - g if (x0 - xa) + (x1 - xa) <= (xb - x0) + (xb - x1) else xb + g
        side = lambda y: ya - g if y < ya else yb + g
        return [p0, (xs, side(y0)), (xs, side(y1)), p1]
    if ya <= min(y0, y1) and max(y0, y1) <= yb and ((x0 < xa and x1 > xb) or (x1 < xa and x0 > xb)):
        ys = ya - g if (y0 - ya) + (y1 - ya) <= (yb - y0) + (yb - y1) else yb + g
        side = lambda x: xa - g if x < xa else xb + g
        return [p0, (side(x0), ys), (side(x1), ys), p1]
    # not blocked, but the straight line may still cross the box: points placed on it (repeater
    # chains) were legalised to both sides of the macro and the route between two of them went
    # around it (die26: dqrep_64_5 -> dqrep_64_6, 4.5 mm). An L that stays outside instead
    if _hits(p0, p1, bb, g):
        for c in ((x1, y0), (x0, y1)):
            if not _hits(p0, c, bb, g) and not _hits(c, p1, bb, g):
                return [p0, c, p1]
    return [p0, p1]


def _hits(p, q, bb, g):
    """the straight segment p-q passes through the box bb grown by g / 2"""
    xa, ya, xb, yb = bb[0] - g / 2, bb[1] - g / 2, bb[2] + g / 2, bb[3] + g / 2
    for k in range(65):
        f = k / 64.0
        x, y = p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1])
        if xa < x < xb and ya < y < yb:
            return True
    return False


def _along(pts, step):
    """points along the Manhattan path through pts (endpoints excluded): every corner, and on each
    leg evenly spaced points no more than 'step' apart"""
    out = []
    for k in range(len(pts) - 1):
        (xa, ya), (xb, yb) = pts[k], pts[k + 1]
        n = int((abs(xb - xa) + abs(yb - ya)) / step)
        for j in range(1, n + 1):
            f = j / float(n + 1)
            out.append((xa + f * (xb - xa), ya + f * (yb - ya)))
        if k < len(pts) - 2:
            out.append((xb, yb))
    return out


def _center(inst):
    b = inst.getBBox()
    return ((b.xMin() + b.xMax()) // 2, (b.yMin() + b.yMax()) // 2)


def macro_drivers(d, blk, t):
    """Multi-tile aware macro_drivers: places each hbm3_macro_drv buf_16 next to its target tile's
    nearest pin shape, supporting both R0 and MX orientations (F12 + T12)."""
    um = d.micronToDBU
    odb = _odb()
    macs = {x.getName(): x for x in blk.getInsts() if x.getMaster().getName().startswith('dram_macro_')}
    n = 0
    far = []
    for x in blk.getInsts():
        if not _norm(x.getName()).endswith('u_mdrv.u'):
            continue
        out = x.findITerm('X').getNet()
        a = x.findITerm('A').getNet()
        mit = [it for it in out.getITerms() if it.getInst().getName() in macs]
        src = [it for it in a.getITerms() if it.isOutputSignal()] if a is not None else []
        if not mit or not src:
            continue
        mac = mit[0].getInst()
        tr = mac.getTransform()
        mb = mac.getBBox()
        sx, sy = _center(src[0].getInst())
        best = None
        for mp in mit[0].getMTerm().getMPins():
            for g in mp.getGeometry():
                pt = odb.Point((g.xMin() + g.xMax()) // 2, (g.yMin() + g.yMax()) // 2)
                tr.apply(pt)
                px, py = pt.x(), pt.y()
                dd = abs(px - sx) + abs(py - sy)
                if best is None or dd < best[0]:
                    best = (dd, px, py)
        _, px, py = best
        w = x.getBBox().xMax() - x.getBBox().xMin()
        if px <= mb.xMin() + um(1):
            nx = mb.xMin() - um(12) - w
        elif px >= mb.xMax() - um(1):
            nx = mb.xMax() + um(12)
        else:
            nx = px - w // 2
        ny = py - um(1.36)
        x.setLocation(int(nx), int(ny))
        x.setPlacementStatus('PLACED')
        far.append(abs(nx - sx) + abs(ny - sy))
        n += 1
    print('macro_drivers: %d control-pin buffers placed at their pins across %d tiles, the farthest %.0f um from its source'
          % (n, len(macs), max(far) / um(1) if far else 0))


def macro_crossings(d, blk, t, gap=MACRO_GAP):
    """scripts/sky130_flow.py hook after global placement: on every signal net with loads the array
    macro separates from the driver (macro across the whole extent, metal 1-4 blocked over it),
    a buf_16 at each corner of the way around the macro, the far loads behind them. Left to the
    repair, the buffers were placed on the straight line, legalised to the macro's edge, and the
    route between two of them went around the macro: 60 nets with 3.4 .. 5.3 mm of metal 1-3,
    up to 5.6 ns slew at SS (die25 drv_ss_post.rpt, F12)"""
    odb = _odb()
    um = d.micronToDBU
    mbbs = macro_bboxes(blk)
    mbuf = blk.getDataBase().findMaster('sky130_fd_sc_hd__buf_16')
    g = um(gap)
    n_net = n_buf = 0
    tag = 0
    while blk.findInst('mxrep%s_0_0' % (tag or '')):
        tag += 1
    tag = tag or ''
    # T20b: Exact graph BFS to collect EVERY net belonging to any clock tree (including multi-hop
    # repair_clock_nets wire* buffer chains where neither driver nor sink is named clkbuf*).
    clock_tree_nets = set()
    q_nets = []
    for n0 in blk.getNets():
        if n0.getSigType() not in ('SIGNAL', 'CLOCK'):
            continue
        its0 = list(n0.getITerms())
        if any(it.getMTerm().getName() in ('CLK', 'CLK_N')
               or _norm(it.getInst().getName()).startswith(('clkbuf', 'clkload', 'dclk_', 'wck_'))
               or 'u_jc' in _norm(it.getInst().getName()) for it in its0):
            if n0.getName() not in clock_tree_nets:
                clock_tree_nets.add(n0.getName())
                q_nets.append(n0)
    # Walk upstream through pure buffers/inverters so multi-hop wire* -> wire* clock trunks are caught
    while q_nets:
        cn = q_nets.pop()
        for it in cn.getITerms():
            if not it.isOutputSignal():
                continue
            inst = it.getInst()
            mname = inst.getMaster().getName()
            if any(k in mname for k in ('__buf_', '__clkbuf_', '__inv_', '__clkinv_', '__dly', '__clkdly')):
                for iin in inst.getITerms():
                    if iin.isInputSignal() and iin.getNet() is not None:
                        pn = iin.getNet()
                        if pn.getName() not in clock_tree_nets:
                            clock_tree_nets.add(pn.getName())
                            q_nets.append(pn)
    for mbb in mbbs:
        for net in list(blk.getNets()):
            # CLOCK too: the DQ data nets after the DDR output mux are typed CLOCK in the database
            # (die26 net501, dqrep_n_64_5: 4.7 mm); the clock tree's own nets are skipped via BFS
            if net.getSigType() not in ('SIGNAL', 'CLOCK') or net.isDoNotTouch() or net.getBTerms():
                continue
            if net.getName() in clock_tree_nets:
                continue
            its = list(net.getITerms())
            if len(its) < 2:
                continue
            drv = [it for it in its if it.isOutputSignal()]
            if len(drv) != 1:
                continue
            dn = _norm(drv[0].getInst().getName())
            # T20: NEVER insert mxrep on any clock-tree branch (even if repair_clock_nets inserted a wire* buffer
            # whose name doesn't start with clkbuf), nor on macro pins or u_ddrmux.uc
            if ('u_jc' in dn or dn.startswith(('dclk_', 'wck_', 'clkbuf', 'clkload')) or dn.endswith('u_ddrmux.uc')
                    or any(it.getMTerm().getName() in ('CLK', 'CLK_N')
                           or _norm(it.getInst().getName()).startswith(('clkbuf', 'clkload', 'dclk_', 'wck_'))
                           or it.getInst().getMaster().getName().startswith('dram_macro_') for it in its)):
                continue
            p0 = _center(drv[0].getInst())
            farl = [it for it in its if it.isInputSignal() and len(_waypoints(p0, _center(it.getInst()), mbb, g)) > 2]
            if not farl:
                continue
            cx = sum(_center(it.getInst())[0] for it in farl) // len(farl)
            cy = sum(_center(it.getInst())[1] for it in farl) // len(farl)
            pts = _waypoints(p0, (cx, cy), mbb, g)
            if len(pts) < 4:
                continue
            prev = net
            for j, (px, py) in enumerate(pts[1:-1]):
                r = odb.dbInst_create(blk, mbuf, 'mxrep%s_%d_%d' % (tag, n_net, j))
                r.setLocation(int(px), int(py))
                r.setPlacementStatus('PLACED')
                nn = odb.dbNet_create(blk, 'mxrep%s_n_%d_%d' % (tag, n_net, j))
                nn.setSigType('SIGNAL')
                r.findITerm('A').connect(prev)
                r.findITerm('X').connect(nn)
                prev = nn
                n_buf += 1
            for it in farl:
                it.disconnect()
                it.connect(prev)
            n_net += 1
    print('macro_crossings: %d nets across %d macros, %d buffers at corners' % (n_net, len(mbbs), n_buf))


DCLK_DIV = 'u_core.u_dig.u_dclk.u_jc.u'
DCLK_STEP = 600.0


def dclk_root(d, blk, t, step=DCLK_STEP):
    """T18 parallel-root clock architecture (exact net-based cell discovery, zero Yosys-name regex):
      1) Identify all u_wctl_pre + u_dclk cells via their exact hierarchical net names
         ('u_core.u_dig.u_wctl_pre.*', 'u_core.u_dig.go_q', 'u_core.u_dig.u_dclk.*').
      2) Place them + wck_root + dclk_root right next to u_rx_wck (~40 um):
         - u_wctl_pre + u_dclk run on wck_pre_root (~0.15 ns -> 0 skew on go_q->u_dclk, +1.7/+1.8 ns CK->WCK).
         - wck_root/X -> wck CTS (~4.2..7.2 ns) and dclk_root/X -> dclk CTS (~5.2..7.4 ns) run in parallel!
      3) Place u_wph.* cells together in the Central Spine so t_dclk_q -> t_w1 sees matched CTS leaves."""
    odb = _odb()
    um = d.micronToDBU
    div = blk.findInst(DCLK_DIV)
    net = div.findITerm('Q_N').getNet()
    loads = [it for it in net.getITerms() if it.getInst().getName() != DCLK_DIV]
    cbuf = blk.getDataBase().findMaster('sky130_fd_sc_hd__clkbuf_16')
    rx = blk.findInst('u_rx_wck')
    rx_x, rx_y = _center(rx)
    base_x, base_y = rx_x, rx_y + um(40)
    # Exact graph-based discovery of ALL u_wctl_pre.* + u_dclk.* cells (including go_q via u_dclk RESET_B/SET_B
    # and internal combinational gates like _55533_ whose outputs have anonymous Yosys net names!)
    pre_set = {}
    for i in blk.getInsts():
        if _norm(i.getName()).startswith(('u_core.u_dig.u_wctl_pre.', 'u_core.u_dig.u_dclk.')):
            pre_set[i.getName()] = i
    # Follow u_dclk's RESET_B / SET_B directly back to go_q flop (zero net-name guessing!)
    for dnm in ('u_core.u_dig.u_dclk.u_ja.u', 'u_core.u_dig.u_dclk.u_jb.u', DCLK_DIV):
        di = blk.findInst(dnm)
        if di is not None:
            for rpin in ('RESET_B', 'SET_B'):
                rt = di.findITerm(rpin)
                if rt is not None and rt.getNet() is not None:
                    for it in rt.getNet().getITerms():
                        if it.isOutputSignal():
                            ci = it.getInst()
                            if not ci.getMaster().getName().startswith(('dram_macro_', 'sst_out', 'ct_rx')):
                                pre_set[ci.getName()] = ci
    # Add ALL drivers AND sinks (combinational gates & flops) of u_wctl_pre.* internal nets
    for n in blk.getNets():
        nn = _norm(n.getName())
        if nn.startswith(('u_core.u_dig.u_wctl_pre.', 'u_core.u_dig.u_dclk.')):
            for it in n.getITerms():
                ci = it.getInst()
                if not ci.getMaster().getName().startswith(('dram_macro_', 'sst_out', 'ct_rx')):
                    pre_set[ci.getName()] = ci
    # Also include any 1-hop combinational gate driving a D input of a pre_set flop (skip tie cells)
    for ci in list(pre_set.values()):
        dp = ci.findITerm('D')
        if dp is not None and dp.getNet() is not None:
            for it in dp.getNet().getITerms():
                if it.isOutputSignal():
                    di = it.getInst()
                    mn = di.getMaster().getName()
                    if not mn.startswith(('dram_macro_', 'sst_out', 'ct_rx')) and 'conb' not in mn:
                        pre_set[di.getName()] = di
    pre_insts = [pre_set[k] for k in sorted(pre_set)]
    for idx, ci in enumerate(pre_insts):
        row = idx // 10
        col = idx % 10
        ci.setLocation(int(base_x - um(25) + col * um(6)), int(base_y + row * um(6)))
        ci.setPlacementStatus('PLACED')
    # Split u_rx_wck/Q onto wck_pre_root driving ONLY u_wctl_pre + u_dclk + wck_root
    wck_q = rx.findITerm('Q')
    wck_net = wck_q.getNet()
    was_dt = wck_net.isDoNotTouch()
    if was_dt:
        wck_net.setDoNotTouch(False)
    wck_pre = odb.dbNet_create(blk, 'wck_pre_root')
    wck_pre.setSigType('CLOCK')
    wck_q.disconnect()
    wck_q.connect(wck_pre)
    n_pre_pins = 0
    wck_net_name = wck_net.getName()
    for ci in pre_insts:
        for pin_nm in ('CLK', 'CLK_N'):
            ckp = ci.findITerm(pin_nm)
            if ckp is not None and ckp.getNet() is not None and ckp.getNet().getName() == wck_net_name:
                ckp.disconnect()
                ckp.connect(wck_pre)
                n_pre_pins += 1
    assert n_pre_pins >= 12, 'dclk_root T18 failed: expected >=12 pre-root wck pins, got %d' % n_pre_pins
    wroot = odb.dbInst_create(blk, cbuf, 'wck_root')
    wroot.setLocation(int(base_x - um(35)), int(base_y))
    wroot.setPlacementStatus('PLACED')
    wroot.findITerm('A').connect(wck_pre)
    wroot.findITerm('X').connect(wck_net)
    if was_dt:
        wck_net.setDoNotTouch(True)
        wck_pre.setDoNotTouch(True)
    # dclk_root right next to u_dclk/Q_N (zero long pre-CTS repeater chain!)
    q = div.findITerm('Q_N')
    q.disconnect()
    prev_d = odb.dbNet_create(blk, 'dclk_div_q')
    prev_d.setSigType('SIGNAL')
    q.connect(prev_d)
    droot = odb.dbInst_create(blk, cbuf, 'dclk_root')
    droot.setLocation(int(base_x + um(40)), int(base_y))
    droot.setPlacementStatus('PLACED')
    droot.findITerm('A').connect(prev_d)
    droot.findITerm('X').connect(net)
    # Place u_wph.* cells together in Central Spine (found by exact net names!)
    wph_set = {}
    for n in blk.getNets():
        if _norm(n.getName()).startswith('u_core.u_dig.u_wph.'):
            for it in n.getITerms():
                if it.isOutputSignal():
                    wph_set[it.getInst().getName()] = it.getInst()
    mbbs = macro_bboxes(blk)
    spine_x = (mbbs[0][0] + mbbs[0][2]) // 2
    spine_y = (mbbs[0][3] + mbbs[1][1]) // 2 if len(mbbs) >= 2 else (mbbs[0][1] - um(100))
    for idx, k in enumerate(sorted(wph_set)):
        wph_set[k].setLocation(int(spine_x + (idx % 8) * um(6)), int(spine_y + (idx // 8) * um(6)))
        wph_set[k].setPlacementStatus('PLACED')
    print('dclk_root (T18 verified): %d pre-root cells (%d wck pins) + %d u_wph cells, %d dclk loads' %
          (len(pre_insts), n_pre_pins, len(wph_set), len(loads)))


def post_gpl(d, blk, t):
    """the die's hook after global placement: DQ output repeaters, the macro's control-pin
    buffers at their pins, buffers around the macro on the nets it separates, the divided clock
    buffered from the divider"""
    dq_repeaters(d, blk, t)
    macro_drivers(d, blk, t)
    macro_crossings(d, blk, t)
    dclk_root(d, blk, t)


def post_rsz(d, blk, t):
    """the die's hook after each repair (legalised): buffers around the macro on the nets the
    repair's own buffers took across it"""
    macro_crossings(d, blk, t)


if __name__ == '__main__':
    i, p = plan()
    print(len(i), 'fixed I/O instances,', len(p), 'pins; macro at', MACRO_AT, '; overlaps:', check_overlaps())


# ---------------------------------------------------------------------------------------------
# special wires of the supplies (after pdngen, before placement)
def _odb():
    import sys
    return sys.modules['src.odb.odb']


def _boxes(net, layer=None):
    """non-via boxes of the special wires of a net: [(layer name, xmin, ymin, xmax, ymax)] (dbu)"""
    out = []
    for sw in net.getSWires():
        for b in sw.getWires():
            if b.isVia():
                continue
            ln = b.getTechLayer().getName()
            if layer is None or ln == layer:
                out.append((ln, b.xMin(), b.yMin(), b.xMax(), b.yMax()))
    return out


def ring_boxes(blk):
    """{net: {edge: (layer, x0, y0, x1, y1)}}: the ring segments (the longest box near each edge)"""
    die = blk.getDieArea()
    W, H = die.xMax(), die.yMax()
    res = {}
    for nm in ('VDD', 'VSS', 'VDDQ'):
        net = blk.findNet(nm)
        seg = {}
        for b in _boxes(net):
            ln, x0, y0, x1, y1 = b
            if x1 - x0 > 0.8 * W:
                e = 'S' if y1 < H / 2 else 'N'
            elif y1 - y0 > 0.8 * H:
                e = 'W' if x1 < W / 2 else 'E'
            else:
                continue
            seg[e] = b
        res[nm] = seg
    return res


def _pin_rects(inst, pin, layer):
    """placed rectangles (dbu) of a master pin of an instance on one layer"""
    it = inst.findITerm(pin)
    o = inst.getOrient()
    f = dict(R0=lambda x, y: (x, y), R90=lambda x, y: (-y, x), R180=lambda x, y: (-x, -y),
             R270=lambda x, y: (y, -x), MX=lambda x, y: (x, -y), MY=lambda x, y: (-x, y),
             MXR90=lambda x, y: (y, x), MYR90=lambda x, y: (-y, -x))[o]
    off = inst.getTransform().getOffset()
    ox, oy = off[0], off[1]
    out = []
    for mp in it.getMTerm().getMPins():
        for g in mp.getGeometry():
            if g.getTechLayer() is None or g.getTechLayer().getName() != layer:
                continue
            a = f(g.xMin(), g.yMin())
            b = f(g.xMax(), g.yMax())
            out.append((min(a[0], b[0]) + ox, min(a[1], b[1]) + oy, max(a[0], b[0]) + ox, max(a[1], b[1]) + oy))
    return out


class _Wires:
    """special wires of one net: rectangles and via arrays (dbu)"""
    def __init__(self, blk, net):
        odb = _odb()
        self.odb, self.blk = odb, blk
        self.net = blk.findNet(net)
        self.sw = odb.dbSWire_create(self.net, 'ROUTED')
        tech = blk.getTech() if hasattr(blk, 'getTech') else blk.getDataBase().getTech()
        self.L = {n: tech.findLayer(n) for n in ('met3', 'met4', 'met5')}
        self.V = {('met3', 'met4'): (tech.findVia('M3M4_PR'), 400, 300),
                  ('met4', 'met5'): (tech.findVia('M4M5_PR'), 1600, 1300)}
        self.n = 0

    @staticmethod
    def g(v):
        return int(round(v / 5.0)) * 5          # 5 nm manufacturing grid

    def rect(self, layer, x0, y0, x1, y1):
        g = self.g
        self.odb.dbSBox_create(self.sw, self.L[layer], g(min(x0, x1)), g(min(y0, y1)),
                               g(max(x0, x1)), g(max(y0, y1)), 'STRIPE')
        self.n += 1

    def vias(self, lo, hi, x0, y0, x1, y1):
        """an array of single-cut vias filling the rectangle (with the enclosure inside it)"""
        via, pitch, size = self.V[(lo, hi)]
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        # both metals over the whole array (else every via's enclosure is a piece of its own:
        # spacing and minimum-area errors)
        self.rect(lo, x0, y0, x1, y1)
        self.rect(hi, x0, y0, x1, y1)
        # at least 0.1 um inside the rectangle on every side (the cut's enclosure on the 5 nm grid
        # stuck out by one grid step: m3.2 / m3.3 slivers, die22 r2)
        nx = max(1, int((x1 - x0 - size - 200) // pitch) + 1)
        ny = max(1, int((y1 - y0 - size - 200) // pitch) + 1)
        cx0 = (x0 + x1) // 2 - (nx - 1) * pitch // 2
        cy0 = (y0 + y1) // 2 - (ny - 1) * pitch // 2
        for i in range(nx):
            for j in range(ny):
                self.odb.dbSBox_create(self.sw, via, self.g(cx0 + i * pitch), self.g(cy0 + j * pitch), 'STRIPE')
                self.n += 1


def _edge_of(orient):
    return dict(R0='S', MX='N', R90='E', R270='W')[orient]


def _avoid(lo, hi, blocks, need, keep):
    """a sub-interval of [lo, hi] at least 'need' long, 'keep' away from every [a, b] in blocks"""
    cuts = sorted((a - keep, b + keep) for a, b in blocks if b + keep > lo and a - keep < hi)
    x = lo
    for a, b in cuts + [(hi, hi)]:
        if a - x >= need:
            return x, a
        x = max(x, b)
    return None


def _gaps(lo, hi, blocks, need, keep):
    """every sub-interval of [lo, hi] at least 'need' long, 'keep' away from every [a, b] in blocks"""
    cuts = sorted((a - keep, b + keep) for a, b in blocks if b + keep > lo and a - keep < hi)
    out, x = [], lo
    for a, b in cuts + [(hi, hi)]:
        if min(a, hi) - x >= need:
            out.append((x, min(a, hi)))
        x = max(x, b)
    return out


# VDDQ ring: distance of its outer edge from the block edge, width (um). 12 um at 9 um until die29
# (PDNSim SS, every DQ = 1: 19.8 mV, 4.95 % of the 5 % limit); 17 um at 4 um from die30 (the band
# 4 .. 9 um held only met3 pins and stubs; scripts/die/vddq_ring_model.py: worst drop x 0.73)
VDDQ_RING = (4.0, 17.0)


def vddq_ring(d, blk):
    """the VDDQ ring, outside the VDD / VSS ring of pdn_die.tcl (whose outer edge is 23 um from the
    block edge): metal 5 on the north / south edges, metal 4 on the east / west edges (as the ring
    of add_pdn_ring), via4 arrays at the four corners"""
    um = d.micronToDBU
    die = blk.getDieArea()
    W, H = die.xMax(), die.yMax()
    o, w = um(VDDQ_RING[0]), um(VDDQ_RING[1])
    r = _Wires(blk, 'VDDQ')
    r.rect('met5', o, o, W - o, o + w)                # S
    r.rect('met5', o, H - o - w, W - o, H - o)        # N
    r.rect('met4', o, o, o + w, H - o)                # W
    r.rect('met4', W - o - w, o, W - o, H - o)        # E
    for x0 in (o, W - o - w):
        for y0 in (o, H - o - w):
            r.vias('met4', 'met5', x0, y0, x0 + w, y0 + w)
    # second layer under / over the ring where nothing else crosses it (die21: 70 mV at the east
    # row's far stages, the met4 ring there 3.9 ohm / mm): metal 4 under the N / S segments, metal 5
    # over the E segment, via4 along them. Not on the W segment: the macro supplies cross it on
    # metal 5
    r.rect('met4', o + w, o, W - o - w, o + w)
    r.rect('met4', o + w, H - o - w, W - o - w, H - o)
    r.rect('met5', W - o - w, o + w, W - o, H - o - w)
    # (the via4 arrays along them: vddq_overlay_vias, after the stubs)


def vddq_overlay_vias(d, blk):
    """via4 arrays along the VDDQ ring's second layer, in the stretches clear (3 um) of every via4
    already on VDDQ (the output stages' and the pads' stubs land there: overlapping arrays merged
    into odd-sized cuts, 2900 via4 errors in die22 r2)"""
    um = d.micronToDBU
    die = blk.getDieArea()
    W, H = die.xMax(), die.yMax()
    o, w = um(VDDQ_RING[0]), um(VDDQ_RING[1])
    net = blk.findNet('VDDQ')
    v4 = []
    for sw in net.getSWires():
        for b in sw.getWires():
            if b.isVia():
                nm = (b.getTechVia() or b.getBlockVia()).getName() if (b.getTechVia() or b.getBlockVia()) else ''
                if 'M4M5' in nm or 'via4' in nm.lower():
                    v4.append((b.xMin(), b.yMin(), b.xMax(), b.yMax()))
    r = _Wires(blk, 'VDDQ')
    k = um(3.0)
    for y0, y1 in ((o, o + w), (H - o - w, H - o)):
        blocks = [(a0, a1) for a0, b0, a1, b1 in v4 if b1 > y0 and b0 < y1]
        for g0, g1 in _gaps(o + w, W - o - w, blocks, um(4.0), k):
            r.vias('met4', 'met5', g0, y0, g1, y1)
    blocks = [(b0, b1) for a0, b0, a1, b1 in v4 if a1 > W - o - w and a0 < W - o]
    for g0, g1 in _gaps(o + w, H - o - w, blocks, um(4.0), k):
        r.vias('met4', 'met5', W - o - w, g0, W - o, g1)


# the via stack (metal 3 -> 4 -> 5) of the macro supply stubs from the west pads: metal 4 from
# x0 to x1 um from the block edge, in the band outside the VDDQ ring with 0.5 um to its outer edge
# (VDDQ_RING[0]). At 4 .. 8 um until die30, where the VDDQ ring moved out to 4 um and the stack sat
# on it: VDDQ shorted to VPP / VNWL / VPL / VBLP in die30 (block and chip LVS, SEAM_AUDIT F23)
MACRO_STACK = (0.3, 3.5)


def macro_supply_stubs(d, blk, macs, grid, wr, bad):
    """Multi-tile macro supplies (VPP, VNWL, VBLP, VPL) from west pads over met5, plus clean
    tile-to-tile vertical stitching across all vertically stacked tiles (0 special_shorts!)."""
    um = d.micronToDBU
    if MACRO_STACK[1] + 0.5 > VDDQ_RING[0]:
        bad.append(('macro stack', MACRO_STACK, 'not outside the VDDQ ring', VDDQ_RING))
        return
    m5 = [(y0, y1) for nn in ('VDD', 'VSS') for ln, x0, y0, x1, y1 in grid[nn] if ln == 'met5' and y1 - y0 < um(3)]
    used_m5 = list(m5)
    m4_x = [(x0, x1) for nn in ('VDD', 'VSS') for ln, x0, y0, x1, y1 in grid[nn] if ln == 'met4' and x1 - x0 < um(3)]
    xa, xb = um(MACRO_STACK[0]), um(MACRO_STACK[1])
    # Collect all tile straps per supply net
    net_straps = {}
    for net in ('VPP', 'VNWL', 'VBLP', 'VPL'):
        ss = []
        for mac in macs:
            rects = [r for r in _pin_rects(mac, net, 'met4') if r[3] - r[1] > um(100)]
            if rects:
                ss.append(rects[0])
        net_straps[net] = sorted(ss, key=lambda r: r[1])

    for nm, kind, e, a in pads():
        net = dict(vdda='VPP', noesd='VNWL').get(kind) or {'vpl': 'VPL', 'vblp': 'VBLP'}.get(nm)
        if not net or e != 'W':
            continue
        straps = net_straps.get(net, [])
        if not straps:
            bad.append((nm, net, 'no macro strap'))
            continue
        # Pick the tile whose vertical strap span covers (or is closest to) pad Y = a
        lo, hi = um(a - 10.0), um(a + 10.0)
        mid_y = (lo + hi) // 2
        best_s = min(straps, key=lambda r: 0 if r[1] <= mid_y <= r[3] else min(abs(mid_y - r[1]), abs(mid_y - r[3])))
        sx0, sy0, sx1, sy1 = best_s
        if sx1 - sx0 < um(1.2):
            bad.append((nm, net, 'strap too narrow for via4'))
            continue
        w = wr(net)
        # Land met5 inside best_s vertical span (guaranteed >= 80 um search window for 27.2 um met5 pitch!)
        if sy0 + um(15.0) <= mid_y <= sy1 - um(15.0):
            t_lo = max(sy0 + um(5.0), mid_y - um(60.0))
            t_hi = min(sy1 - um(5.0), mid_y + um(60.0))
        elif mid_y > sy1 - um(15.0):
            t_lo, t_hi = sy1 - um(90.0), sy1 - um(5.0)
        else:
            t_lo, t_hi = sy0 + um(5.0), sy0 + um(90.0)
        iv = _avoid(t_lo, t_hi, used_m5, um(5.0), um(1.7))
        if iv is None:
            bad.append((nm, net, 'no metal-5 gap'))
            continue
        ya, yb = iv[0], iv[0] + um(5.0)
        used_m5.append((ya, yb))
        w.rect('met3', 0, min(lo, ya), xb, max(hi, yb))
        w.rect('met4', xa, ya, xb, yb)
        w.vias('met3', 'met4', xa, ya, xb, yb)
        w.vias('met4', 'met5', xa, ya, xb, yb)
        w.rect('met5', xa, ya, sx1, yb)
        w.vias('met4', 'met5', sx0, ya, sx1, yb)

    # T21: Stitch each supply's tiles using ONLY met5 horizontal bars over macros + a clean vertical met4
    # trunk in the open West channel (x = 70..200 um, OUTSIDE all macros and avoiding all VDD/VSS met4 stripes!).
    # NEVER place met3 over a dram_macro_16x16x576 cavity (macro internal met3 carries VPP/VDD -> chip_lvs short!).
    # Track which tiles already got a direct met5 bar from the West pad, and feed every remaining tile via West trunk.
    mac_xmin = min(m.getBBox().xMin() for m in macs)
    used_wx = []
    for net, straps in net_straps.items():
        if len(straps) < 2:
            continue
        w = wr(net)
        # Find one clean vertical met4 trunk X in the West channel [70 um .. mac_xmin - 15 um]
        ivs = _gaps(um(70.0), mac_xmin - um(15.0), m4_x + used_wx, um(4.0), um(2.5))
        if not ivs:
            bad.append((net, 'west met4 trunk', 'no clear corridor'))
            continue
        tx0, tx1 = ivs[0][0], ivs[0][0] + um(4.0)
        used_wx.append((tx0, tx1))
        bar_ys = []
        for sx0, sy0, sx1, sy1 in straps:
            # Find a clear 5 um met5 band inside this tile's strap [sy0+20 .. sy1-20] avoiding ALL other met5 bars
            iv = _avoid(sy0 + um(20.0), sy1 - um(20.0), used_m5, um(5.0), um(1.7))
            if iv is None:
                bad.append((net, 'tile met5 stitch', 'no met5 gap'))
                continue
            ya, yb = iv[0], iv[0] + um(5.0)
            used_m5.append((ya, yb))
            bar_ys.append((ya, yb))
            w.rect('met5', tx0, ya, sx1, yb)
            w.vias('met4', 'met5', tx0, ya, tx1, yb)
            w.vias('met4', 'met5', sx0, ya, sx1, yb)
        if len(bar_ys) >= 2:
            w.rect('met4', tx0, min(y[0] for y in bar_ys), tx1, max(y[1] for y in bar_ys))


SUPPLY_NETS = ('VDD', 'VSS', 'VDDQ', 'VPP', 'VNWL', 'VBLP', 'VPL')


def special_shorts(blk, nets=SUPPLY_NETS, cell=50000):
    """pairs of special-wire shapes of different supply nets that overlap or touch on one metal
    (a via counts on both of its metals): [(net a, net b, layer, box a, box b)]. The routers and
    pdngen do not check special wires drawn by the hooks against each other (die30 F23)"""
    shapes = {}
    for nm in nets:
        n = blk.findNet(nm)
        if n is None:
            continue
        for sw in n.getSWires():
            for b in sw.getWires():
                box = (b.xMin(), b.yMin(), b.xMax(), b.yMax())
                if b.isVia():
                    v = b.getTechVia() or b.getBlockVia()
                    lays = [v.getBottomLayer().getName(), v.getTopLayer().getName()] if v else []
                else:
                    lays = [b.getTechLayer().getName()]
                for ln in lays:
                    shapes.setdefault(ln, []).append((box, nm))
    out = []
    for ln, lst in shapes.items():
        buckets = {}
        for k, (bx, nm) in enumerate(lst):
            for i in range(bx[0] // cell, bx[2] // cell + 1):
                for j in range(bx[1] // cell, bx[3] // cell + 1):
                    buckets.setdefault((i, j), {}).setdefault(nm, []).append(k)
        seen = set()
        for per in buckets.values():
            ns = sorted(per)
            for p in range(len(ns)):
                for q in range(p + 1, len(ns)):
                    for ka in per[ns[p]]:
                        a = lst[ka][0]
                        for kb in per[ns[q]]:
                            b = lst[kb][0]
                            if (ka, kb) not in seen and a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]:
                                seen.add((ka, kb))
                                out.append((ns[p], ns[q], ln, a, b))
    return out


def power_hook(d, blk, t):
    """special wires after pdngen (before placement), all stubs on metal 3 (no grid there):
      sst_out VDDQ strap -> VDDQ ring;  E / W sst_out VSS strap -> VSS ring (the N / S ones cross
      the metal-5 stripes and are joined by the grid);  supply pads -> their ring (a 20 um metal-3
      stub from the block edge at the pad, via stack onto the ring);  macro supplies from the
      west pads: VPP (2 pads), VNWL, VPL straight to the straps on the macro's west side, VBLP
      over the macro on metal 5 (between the grid's stripes) to its strap on the east side.
    DIE_STOP_PDN=<dir>: dump the grid and stop (debug)."""
    import json
    import os as _os
    um = d.micronToDBU
    die = blk.getDieArea()
    W, H = die.xMax(), die.yMax()
    if not ring_boxes(blk).get('VDDQ'):
        vddq_ring(d, blk)
    rb = ring_boxes(blk)
    grid = {nm: _boxes(blk.findNet(nm)) for nm in ('VDD', 'VSS', 'VDDQ')}
    if _os.environ.get('DIE_DBG_RING'):
        for nm, seg in rb.items():
            print('ring', nm, {e: (b[0], round(b[1] / 1000, 1), round(b[2] / 1000, 1), round(b[3] / 1000, 1), round(b[4] / 1000, 1)) for e, b in seg.items()})
        big = sorted(grid['VDDQ'], key=lambda b: -max(b[3] - b[1], b[4] - b[2]))[:8]
        print('VDDQ longest boxes', [(b[0], b[1] // 1000, b[2] // 1000, b[3] // 1000, b[4] // 1000) for b in big])
    wires = {}

    def wr(net):
        if net not in wires:
            wires[net] = _Wires(blk, net)
        return wires[net]

    def to_ring(net, e, x0, x1, y_or_x_from, skip_m4=()):
        """metal-3 stub across the margin to the ring segment of net on edge e, at [x0, x1]
        along the edge, starting at 'from' (dbu, across), with the via stack on the ring"""
        r = rb[net][e]
        w = wr(net)
        if e in ('N', 'S'):
            ry0, ry1 = r[2], r[4]
            ya, yb = (y_or_x_from, ry0) if e == 'N' else (y_or_x_from, ry1)
            w.rect('met3', x0, ya, x1, yb)
            w.rect('met3', x0, ry0, x1, ry1)
            # metal-4 landings in every gap between the other net's stripes that pass under the
            # ring here (die22 first route: only the first gap, 6 via4 cuts on a VSS pad at 56 mA)
            ivs = _gaps(x0, x1, skip_m4, um(1.6), um(0.6))
            if not ivs:
                return False
            for iv in ivs:
                w.rect('met4', iv[0], ry0, iv[1], ry1)
                w.vias('met3', 'met4', iv[0], ry0, iv[1], ry1)
                w.vias('met4', 'met5', iv[0], ry0, iv[1], ry1)
        else:
            rx0, rx1 = r[1], r[3]
            xa, xb = (y_or_x_from, rx0) if e == 'E' else (y_or_x_from, rx1)
            w.rect('met3', xa, x0, xb, x1)
            w.rect('met3', rx0, x0, rx1, x1)
            w.vias('met3', 'met4', rx0, x0, rx1, x1)
        return True

    # metal-4 stripes of the grid that run under the N / S ring segments (extended to the ring)
    m4x = {}
    for nm in ('VDD', 'VSS'):
        for ln, x0, y0, x1, y1 in grid[nm]:
            if ln == 'met4' and x1 - x0 < um(3):
                m4x.setdefault(nm, []).append((x0, x1, y0, y1))

    def stripes_under(e, ry0, ry1, net=None):
        # every stripe: a landing over a stripe of its own net merges into one polygon wider than
        # 3 um with a notch at the ring edge (m4.5ab). The landings use every gap between them
        # (to_ring, _gaps); the write termination current that needed more is gone (hbm3_die_tx)
        return [(x0, x1) for nm, v in m4x.items() for x0, x1, y0, y1 in v if y0 < ry1 and y1 > ry0]

    bad = []
    insts = {_norm(i.getName()): i for i in blk.getInsts()}
    # output stages: the strap continues on metal 4 past the cell edge (0.3 .. 2.0 um outside), the
    # via3 array sits there (inside the cell it would meet the cell's own metal 3)
    for n, i in insts.items():
        if i.getMaster().getName() != 'sst_out':
            continue
        e = _edge_of(i.getOrient())
        cb = i.getBBox()
        for net in (('VDDQ', 'VSS') if e in ('E', 'W') else ('VDDQ',)):
            rs = _pin_rects(i, net, 'met4')
            rs = [r for r in rs if max(r[2] - r[0], r[3] - r[1]) > um(100)]
            if not rs:
                bad.append((n, net, 'no strap'))
                continue
            x0, y0, x1, y1 = rs[0]
            w = wr(net)
            if e in ('N', 'S'):
                if e == 'N':
                    ya, yb = cb.yMax() + um(0.3), cb.yMax() + um(2.0)
                    w.rect('met4', x0, y1, x1, yb)
                else:
                    ya, yb = cb.yMin() - um(2.0), cb.yMin() - um(0.3)
                    w.rect('met4', x0, ya, x1, y0)
                w.vias('met3', 'met4', x0, ya, x1, yb)
                r = rb[net][e]
                if not to_ring(net, e, x0, x1, yb if e == 'N' else ya, stripes_under(e, r[2], r[4], net)):
                    bad.append((n, net, 'ring landing'))
            else:
                if e == 'E':
                    xa, xb = cb.xMax() + um(0.3), cb.xMax() + um(2.0)
                    w.rect('met4', x1, y0, xb, y1)
                else:
                    xa, xb = cb.xMin() - um(2.0), cb.xMin() - um(0.3)
                    w.rect('met4', xa, y0, x0, y1)
                w.vias('met3', 'met4', xa, y0, xb, y1)
                to_ring(net, e, y0, y1, xb if e == 'E' else xa)
    # supply pads
    netof = dict(vccd='VDD', vssd='VSS', vddq='VDDQ', vssq='VSS')
    for nm, kind, e, a in pads():
        net = netof.get(kind)
        if not net:
            continue
        # the core supplies' stubs 50 um wide on the N / S rows (more landing between the stripes)
        hw = 25.0 if net in ('VDD', 'VSS') and e in ('N', 'S') else 10.0
        lo, hi = um(a - hw), um(a + hw)
        r = rb[net][e]
        frm = {'S': 0, 'N': H, 'W': 0, 'E': W}[e]
        skip = stripes_under(e, r[2], r[4], net) if e in ('N', 'S') else ()
        if not to_ring(net, e, lo, hi, frm, skip):
            bad.append((nm, net, 'pad landing'))
    tile_macs = [insts[mn] for mn, _, _ in MACROS_AT if mn in insts]
    macro_supply_stubs(d, blk, tile_macs, grid, wr, bad)
    print('power_hook: special boxes', {k: v.n for k, v in wires.items()}, 'problems', bad[:10], len(bad))
    vddq_overlay_vias(d, blk)
    sh = special_shorts(blk)
    if sh:
        raise SystemExit('power_hook: special wires of different nets touch (shorts): %s' % sh[:10])
    # an SWire that got no shapes is written as an empty '+ ROUTED ;' that KLayout cannot read
    for nm in ('VDD', 'VSS', 'VDDQ', 'VPP', 'VNWL', 'VBLP', 'VPL'):
        n_ = blk.findNet(nm)
        if n_ is None:
            continue
        for sw in list(n_.getSWires()):
            if len(list(sw.getWires())) == 0:
                _odb().dbSWire_destroy(sw)
    stop = _os.environ.get('DIE_STOP_PDN')
    if stop:
        json.dump(dict(rings=rb, grid=grid), open(_os.path.join(stop, 'pdn_boxes.json'), 'w'))
        d.writeDef(_os.path.join(stop, 'pdn.def'))
        raise SystemExit('stopped after pdngen (DIE_STOP_PDN)')
