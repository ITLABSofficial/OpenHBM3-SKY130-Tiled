# Pad ring of a SKY130 die from the foundry I/O cells (run inside KLayout):
#
#   klayout -b -rd io=build/padring/io.gds -rd out=build/padring/ring.gds [-rd die=dram] -r scripts/padring/padring.py
#
# io.gds: sky130_fd_io + sky130_ef_io merged by scripts/padring/merge_io.py. The cells carry
# the ESD protection of SkyWater's I/O library: every signal goes through
# sky130_ef_io__analog_esd_pad (bond pad, primary ESD diodes to VDDIO / VSSIO, direct
# connection P_CORE to the core: our own LVSTL drivers and receivers sit behind it), the
# supplies through the clamped power pads (rail clamps between the ring buses). The ring
# buses (metal 4 / 5 at the core side of every pad) run unbroken around the die through
# com_bus_slice fillers and the four corner cells.
#
# Pad rows: north R0, east R270, south R180, west R90; the core side of every pad is towards
# the die centre. All cells are aligned on their bus line (the lowest metal-5 bus shape at
# their left edge), so that the buses of neighbours abut.
import os
import pya

DIES = {
    # DRAM device die: 101 signals (wck, reset_n, ck, R[7:0], C[7:0], 80 DQ, dclk_o, locked_o)
    # + VDDQ (0.4 V LVSTL) x 8 + VCCD / VSSD x 4 + VDDIO / VSSIO x 2 + VDDA (= VPP 3.3 V) / VSSA x 2
    'dram': dict(w=4400.0, h=3400.0,
                 signals=['wck', 'reset_n', 'ck'] + ['r%d' % i for i in range(8)] + ['c%d' % i for i in range(8)] +
                         ['dq%d' % i for i in range(80)] + ['dclk_o', 'locked_o'],
                 power=[('vccd', 4), ('vssd', 4), ('vddio', 2), ('vssio', 2), ('vdda', 2), ('vssa', 2), ('vddq', 8)]),
}
# die=dram_die: the same die with the pads in a fixed order per edge (the die place & route,
# scripts/die/floorplan.py, puts the LVSTL front end of every pad behind it) and four analog pads
# more: VREF of the receivers, VBLP / VPL (bit-line precharge and cell plate, VDD / 2) on
# analog_esd_pad, VNWL (word-line low, -0.5 V) on analog_noesd_pad (no ESD diode to VSS that a
# negative supply would forward-bias). The macro supplies (VDDA = VPP, VNWL, VBLP, VPL) sit on the
# west edge at the height of the array macro. Edges listed in the direction of 'along'
# (N / S: left to right, E / W: bottom to top).
_dq = ['dq%d' % i for i in range(80)]
_r = ['r%d' % i for i in range(8)]
_c = ['c%d' % i for i in range(8)]
DIES['dram_die'] = dict(w=4400.0, h=3400.0, edges=dict(
    # command, clocks and VREF on the south edge (next to the logic below the array macro)
    # VDDQ (the output stages' supply) in the middle of every group of output stages: with the
    # 8 pads of die18 at the group ends a group of 16 lanes hung on one pad, PDNSim gave a 183 mV
    # drop (46 % of 0.4 V) at 2.5 mA per lane; 11 pads here + a 12 um VDDQ ring: 18 mV in the 1D
    # model (scripts/die/vddq_ring_model.py), checked on the routed block with scripts/die/ir_pads.py
    # VSS: the die's termination (the output stages' pull-down legs) takes the host's write
    # current: with 4 VSS pads and the full 40 ohm code PDNSim gave 167 mV of VSS rise (die21), a
    # pattern-dependent shift of the pad levels against the board's VREF. Now the termination is
    # the base leg only (hbm3_die_tx PD_ODT) and 4 VSSQ pads (analog pads on VSS) sit at the
    # corners of the output-stage rows; VDDQ as in die21 (moving it for VSSQ made VDDQ worse)
    N=['vccd_0'] + _dq[0:4] + ['vddq_0'] + _dq[4:13] + ['vddq_1'] + _dq[13:17] + ['vssd_0'] + _dq[17:21] +
      ['vddq_2'] + _dq[21:30] + ['vddq_3'] + _dq[30:34] + ['vssq_0'],
    E=['vssq_1'] + _dq[34:42] + ['vddq_5'] + _dq[42:50] + ['vssd_1'] + _dq[50:54] + ['vddq_6'] + _dq[54:62] +
      ['vddq_8'] + _dq[62:66],
    S=['vccd_2'] + _dq[66:70] + ['vddq_4'] + _dq[70:73] + ['vssd_2'] + _r + ['wck', 'ck', 'reset_n', 'vref'] + _c +
      ['vssq_2'] + _dq[73:75] + ['vddq_7'] + _dq[75:78] + ['vddq_9'] + _dq[78:80] + ['vssq_3'],
    # the array macro sits against this edge: no output stage at its height, its supplies here
    W=['vddio_0', 'vssio_0', 'dclk_o', 'locked_o', 'vddq_10', 'vccd_3', 'vssd_3', 'vssa_0', 'vdda_0', 'vnwl',
       'vblp', 'vpl', 'vdda_1', 'vssa_1', 'vddio_1', 'vssio_1', 'vccd_1']),
    # N / S pads clear of the corners: the east / west I/O bands of the block (scripts/die/floorplan.py:
    # block at 220 um, core margin 40 um, band 351.9 um) occupy them
    # and E / W pads clear of the block's supply-ring corners (core margin 40 um + 5 um)
    keep=dict(N=(612.0, 3788.0), S=(612.0, 3788.0), E=(265.0, 3135.0), W=(265.0, 3135.0)))

# 2x Tile (36 KB raw / 32 KB net): identical 136 pads on 4480 x 5760 um die (25.80 mm2, +60 um West ch, T13!)
DIES['dram_die_2tile'] = dict(
    w=4480.0, h=5760.0,
    edges=DIES['dram_die']['edges'],
    keep=dict(N=(612.0, 3868.0), S=(612.0, 3868.0), E=(265.0, 5495.0), W=(265.0, 5495.0)),
)


def kind_of(nm):
    if nm in ('vref', 'vblp', 'vpl'):
        return 'ana'
    if nm == 'vnwl':
        return 'noesd'
    if '_' in nm and nm.split('_')[0] in ('vccd', 'vssd', 'vddio', 'vssio', 'vdda', 'vssa', 'vddq', 'vssq'):
        return nm.split('_')[0]
    return 'sig'


CELL = dict(sig='sky130_ef_io__analog_esd_pad', vccd='sky130_ef_io__vccd_lvc_clamped_pad',
            vssd='sky130_ef_io__vssd_lvc_clamped_pad', vddio='sky130_ef_io__vddio_hvc_clamped_pad',
            vssio='sky130_ef_io__vssio_hvc_clamped_pad', vdda='sky130_ef_io__vdda_hvc_clamped_pad',
            vssa='sky130_ef_io__vssa_hvc_clamped_pad', vddq='sky130_ef_io__analog_esd_pad', vssq='sky130_ef_io__analog_esd_pad',
            ana='sky130_ef_io__analog_esd_pad', noesd='sky130_ef_io__analog_noesd_pad',
            corner='sky130_ef_io__corner_pad')
PITCH = 75.0
FILL = [(20, 'sky130_ef_io__com_bus_slice_20um'), (10, 'sky130_ef_io__com_bus_slice_10um'),
        (5, 'sky130_ef_io__com_bus_slice_5um'), (1, 'sky130_ef_io__com_bus_slice_1um')]

die = globals().get('die', 'dram')
D = DIES[die]
ly = pya.Layout()
ly.read(io)
# the bus tie slice (VCCHIB -> VCCD, VSWITCH -> VDDIO): without it these two ring buses float (no
# pad drives them; scripts/die/ring_rails.py). Caravel's ring has them too. Its GDS is not in the
# merged io.gds: read from open_pdks (tie=<gds>, default next to io.gds)
TIE = 'sky130_ef_io__connect_vcchib_vccd_and_vswitch_vddio_slice_20um'
tie = globals().get('tie', os.path.join(os.path.dirname(io), TIE + '.gds'))
if ly.cell(TIE) is None:
    if not os.path.exists(tie):
        raise SystemExit('tie slice %s not found (-rd tie=<open_pdks>/sky130/custom/sky130_fd_io/gds/%s.gds)' % (tie, TIE))
    ly.read(tie)
dbu = ly.dbu
M5 = ly.layer(72, 20)


SLICE_T2 = 6.95      # bottom of the second metal-5 bus track of a com_bus slice (first: 0.1)


def bus_line(cell, x0=1000, x1=3000, axis='y'):
    """bus reference of a cell: the bottom of its second metal-5 bus track in a strip near its
    left edge (x0 .. x1 dbu from the origin), minus that of a slice, plus the first track of a
    slice (0.1). The second track: the first is drawn a little wider on some cells."""
    if cell.name.startswith(('sky130_ef_io__com_bus_slice', 'sky130_ef_io__connect_')):
        return 0.1
    bb = cell.bbox()
    if axis == 'y':
        r = (pya.Region(cell.begin_shapes_rec(M5)) & pya.Region(pya.Box(x0, bb.bottom, x1, bb.top))).merged()
        lo = sorted(p.bbox().bottom for p in r.each())
    else:
        r = (pya.Region(cell.begin_shapes_rec(M5)) & pya.Region(pya.Box(bb.left, x0, bb.right, x1))).merged()
        lo = sorted(p.bbox().left for p in r.each())
    return lo[1] * dbu - SLICE_T2 + 0.1


top = ly.create_cell('padring_%s' % die)
W, H = D['w'], D['h']
ref = 0.1                                    # the fillers: bus line of a plain slice
# distance of the bus line from the die edge, from the corner cell (its left-edge bus stubs)
_cc = ly.cell(CELL['corner'])
DEPTH_L = _cc.dbbox().top - bus_line(_cc, 0, 100)              # bus stubs at its left edge
DEPTH_B = _cc.dbbox().right - bus_line(_cc, 0, 100, axis='x')    # ... and at its bottom edge
# the corners are mirrored copies of the drawn (north-east) one, so that the north / south
# rows always meet its left arm and the east / west rows its bottom arm
DEPTH = dict(N=DEPTH_L, S=DEPTH_L, E=DEPTH_B, W=DEPTH_B)


def place(name, x, along, edge):
    """place cell 'name' with its left edge at distance 'along' on 'edge'; the bus line of every
    cell on the row coincides; returns the width"""
    c = ly.cell(name)
    w = c.bbox().width() * dbu if name.startswith(('sky130_ef_io__com_bus', 'sky130_ef_io__connect_')) else PITCH
    dy = ref - bus_line(c)                  # shift so that the bus lines coincide
    # cell coordinates: x along the row (left edge at 0), y = 0 at the bus line of the fillers
    d = DEPTH[edge]
    if edge == 'N':
        t = pya.DCplxTrans(1, 0, False, along, H - d + dy - ref)
    elif edge == 'S':
        t = pya.DCplxTrans(1, 180, False, along + w, d - dy + ref)
    elif edge == 'E':
        t = pya.DCplxTrans(1, 270, False, W - d + dy - ref, along + w)
    else:
        t = pya.DCplxTrans(1, 90, False, d - dy + ref, along)
    top.insert(pya.DCellInstArray(c.cell_index(), t))
    return w


def corner(edge):
    c = ly.cell(CELL['corner'])
    bb = c.dbbox()
    # NE as drawn; SE mirrored at the x axis, SW rotated by 180, NW mirrored at the y axis
    rot, mir = dict(NE=(0, False), SE=(0, True), SW=(180, False), NW=(180, True))[edge]
    t = pya.DCplxTrans(1, rot, mir, 0, 0)
    tb = t * bb
    tx = (W - tb.right) if 'E' in edge else -tb.left
    ty = (H - tb.top) if 'N' in edge else -tb.bottom
    top.insert(pya.DCellInstArray(c.cell_index(), pya.DCplxTrans(1, rot, mir, tx, ty)))
    return tb.moved(tx, ty)


cb = {k: corner(k) for k in ('NE', 'NW', 'SW', 'SE')}
# spans of the pad rows between the corner cells
spans = dict(N=(cb['NW'].right, cb['NE'].left), S=(cb['SW'].right, cb['SE'].left),
             E=(cb['SE'].top, cb['NE'].bottom), W=(cb['SW'].top, cb['NW'].bottom))
if 'edges' in D:
    assign = {e: [(kind_of(nm), nm) for nm in D['edges'][e]] for e in ('N', 'E', 'S', 'W')}
    for e, row in assign.items():
        if len(row) * PITCH > spans[e][1] - spans[e][0]:
            raise SystemExit('edge %s too short for %d pads' % (e, len(row)))
else:
    pads = [('sig', s) for s in D['signals']]
    for p, n in D['power']:
        pads += [(p, '%s_%d' % (p, i)) for i in range(n)]
    # spread the supplies evenly among the signals
    sig = [p for p in pads if p[0] == 'sig']
    pw = [p for p in pads if p[0] != 'sig']
    order, step = [], len(sig) / max(1, len(pw))
    k = 0
    for i, s in enumerate(sig):
        while k < len(pw) and k * step <= i:
            order.append(pw[k]); k += 1
        order.append(s)
    order += pw[k:]
    cap = {e: int((b - a) // PITCH) for e, (a, b) in spans.items()}
    if sum(cap.values()) < len(order):
        raise SystemExit('die too small: %d pads, room for %d' % (len(order), sum(cap.values())))
    # fill the edges in proportion to their room
    idx = 0
    assign = {}
    for e in ('N', 'E', 'S', 'W'):
        n = round(len(order) * cap[e] / sum(cap.values())) if e != 'W' else len(order) - idx
        assign[e] = order[idx: idx + n]
        idx += n
pinmap = []
for e, row in assign.items():
    a, b = spans[e]
    free = (b - a) - len(row) * PITCH
    gaps = len(row) + 1
    g = [round(free / gaps)] * gaps
    if e in D.get('keep', {}):
        # pads only within [lo, hi] (ring coordinates): the I/O band of the die block behind the
        # pads of the other two edges reaches into the corners
        lo, hi = D['keep'][e]
        g0 = int(round(lo - a))
        g1 = int(round(b - hi))
        mid = free - g0 - g1
        if mid < 0:
            raise SystemExit('edge %s: %d pads do not fit between %g and %g' % (e, len(row), lo, hi))
        # the clamped core-supply pads (vccd / vssd) are 86.2 um wide in the layout, 11.2 um more
        # than their pitch: at least 12 um free on both sides of them
        lvc = [k in ('vccd', 'vssd') for k, _ in row]
        need = [12 if (lvc[i - 1] or lvc[i]) else 0 for i in range(1, len(row))]
        rest = mid - sum(need)
        if rest < 0:
            raise SystemExit('edge %s: no room for the clamped pads' % e)
        g = [g0] + [n_ + rest // (gaps - 2) for n_ in need] + [0]
        g[-1] = int(round(free - sum(g[:-1])))
    if min(g) < 0:
        raise SystemExit('edge %s: no room between the pads (gaps %s)' % (e, g[:3]))
    pos = a
    for i in range(len(row) + 1):
        rem = g[i]
        # one tie slice in the first (corner) gap of the north and the south row
        if i == 0 and e in ('N', 'S') and rem >= 20:
            pos += place(TIE, 0, pos, e); rem -= 20
        for fw, fname in FILL:
            while rem >= fw:
                pos += place(fname, 0, pos, e); rem -= fw
        if i < len(row):
            kind, nm = row[i]
            place(CELL[kind], 0, pos, e)
            pinmap.append((nm, kind, e, round(pos + PITCH / 2, 3)))
            pos += PITCH
# die boundary
top.shapes(ly.layer(235, 4)).insert(pya.DBox(0, 0, W, H))
top.write(out)
open(out[:-4] + '_pins.txt', 'w').write('\n'.join('%-10s %-6s %s %9.3f' % p for p in pinmap) + '\n')
print('pad ring', die, '%gx%g um:' % (W, H), len(pinmap), 'pads', {e: len(r) for e, r in assign.items()})
