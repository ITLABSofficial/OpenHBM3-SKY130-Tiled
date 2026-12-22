# Chip assembly of the SKY130 DRAM test die (run inside KLayout from the repository root):
#
#   klayout -b -rd ring=build/padring_die/ring.gds -rd block=build/sky_die/dram_die.gds \
#           -rd out=build/chip/open_hbm3_dram_chip.gds -r scripts/die/assemble.py
#
# The pad ring (scripts/padring/padring.py die=dram_die) and the routed die block (scripts/sky130_flow.py
# dram_die, streamed by scripts/sky130_drc.sh) in one top cell, the block at OFF (scripts/die/floorplan.py),
# and the metal-3 bridges between the pads and the block edge:
#   signal / analog / VDDQ pads (analog_esd_pad, analog_noesd_pad): the P_CORE plate, 20 um of it
#   centred on the pad, straight down to the block's pin or supply stub;
#   clamped supply pads (vccd / vssd / vdda): their own metal-3 tabs at both sides of the pad,
#   extended to the block edge and joined by a bar 1 um outside the pad (the metal-3 pieces in the
#   middle of the pad edge are other nets).
# Supply pads of the ring only (vddio / vssio / vssa) are not bridged.
import os
import sys

import pya

sys.path.insert(0, os.path.join(os.getcwd(), 'scripts', 'die'))
import floorplan as fpl  # noqa: E402

ring = globals()['ring']
block = globals()['block']
out = globals()['out']

ly = pya.Layout()
ly.read(ring)
ring_top = ly.top_cell()
ly.read(block)
tops = [c for c in ly.top_cells() if c.cell_index() != ring_top.cell_index()]
blk_top = [c for c in tops if c.name in ('open_hbm3_dram_die_tiled', 'open_hbm3_dram_die')][0]
dbu = ly.dbu
# the block's pins on the drawing layers too: the DEF stream wrote the top-level pins of the die
# block on the pin datatype only (68..71 / 16, not manufactured); the router's wire ends at the
# pin's access point 0.2 .. 1.5 um inside the block edge, so the metal-3 bridges, ending at the
# block edge, reached no metal: every signal pad was open (found by the top-level LVS,
# scripts/die/chip_lvs.py; DRC and the block LVS cannot see it). The pin rectangles are the DEF's
# pins, which the router kept free for them
for ml in (68, 69, 70, 71):
    pl = ly.find_layer(ml, 16)
    if pl is None:
        continue
    blk_top.shapes(ly.layer(ml, 20)).insert(blk_top.shapes(pl))
    # a pin drawn as metal can close a notch of the router's wire next to it into a hole below the
    # minimum hole area (die34: met3 0.47 x 0.38 um at an east pin, m3.7 0.2 um2): such holes are
    # filled. Each lies inside one merged polygon (one net); a hole with a shape inside is left.
    amin = {68: 0.14, 69: 0.14, 70: 0.2, 71: 0.2}[ml]
    li = ly.layer(ml, 20)
    nh = 0
    for pin in pya.Region(blk_top.shapes(pl)).merged().each():
        win = pin.bbox().enlarged(int(2.0 / ly.dbu), int(2.0 / ly.dbu))
        loc = pya.Region(blk_top.begin_shapes_rec_touching(li, win)).merged()
        for h in loc.holes().with_area(0, int(amin / ly.dbu / ly.dbu) - 1, False).each():
            if (pya.Region(h) & loc).is_empty():
                blk_top.shapes(li).insert(h)
                nh += 1
    print('pin holes filled on %d/20: %d' % (ml, nh))
top = ly.create_cell('open_hbm3_dram_chip')
top.insert(pya.CellInstArray(ring_top.cell_index(), pya.Trans()))
top.insert(pya.CellInstArray(blk_top.cell_index(), pya.Trans(int(round(fpl.OFF / dbu)), int(round(fpl.OFF / dbu)))))
M3 = ly.layer(70, 20)
m3 = top.shapes(M3)
W, H = fpl.RING_W, fpl.RING_H
B0, B1 = fpl.OFF, fpl.OFF       # block edge distance from the die edge

# own tabs of each pad type (cell x, as drawn in R0)
TABS = dict(sig=[(24.72, 49.72)], ana=[(24.72, 49.72)], noesd=[(24.72, 49.72)], vddq=[(24.72, 49.72)], vssq=[(24.72, 49.72)],
            vccd=[(0.49, 24.5), (50.76, 74.7)], vssd=[(0.5, 24.5), (50.76, 74.7)],
            vdda=[(0.49, 24.39), (50.39, 74.29)])
SKIP_IN = dict(vccd=10.495)     # the tabs of the clamped core pads start this far inside the pad edge


def pad_inst(edge, a):
    """the pad instance of the ring centred at 'along' a (ring coordinates) on an edge"""
    best = None
    for inst in ring_top.each_inst():
        n = inst.cell.name
        if 'com_bus' in n or 'corner' in n:
            continue
        b = inst.dbbox()
        c = b.center()
        if edge in ('N', 'S'):
            on = (c.y > H - 400) if edge == 'N' else (c.y < 400)
            d = abs(c.x - a)
        else:
            on = (c.x > W - 400) if edge == 'E' else (c.x < 400)
            d = abs(c.y - a)
        if on and d < 20 and (best is None or d < best[0]):
            best = (d, inst)
    return best[1] if best else None


def box(e, a0, a1, d0, d1):
    """a rectangle given along the edge (a0..a1, ring coordinates) and across it (d0..d1, distance
    from the die edge)"""
    a0, a1 = sorted((a0, a1))
    d0, d1 = sorted((d0, d1))
    if e == 'N':
        r = pya.DBox(a0, H - d1, a1, H - d0)
    elif e == 'S':
        r = pya.DBox(a0, d0, a1, d1)
    elif e == 'E':
        r = pya.DBox(W - d1, a0, W - d0, a1)
    else:
        r = pya.DBox(d0, a0, d1, a1)
    m3.insert(r.to_itype(dbu))


# the block's metal-3 pins (pin datatype), in chip coordinates: the bridges that land on one get a
# neck (below)
_pl = ly.find_layer(70, 16)
pins_chip = pya.Region(blk_top.begin_shapes_rec(_pl)).merged() if _pl is not None else pya.Region()
pins_chip.transform(pya.ICplxTrans(int(round(fpl.OFF / dbu)), int(round(fpl.OFF / dbu))))
NECK_W, NECK_L = 2.8, 3.0


def lands_on_pin(e, a):
    probe = dict(N=pya.DPoint(a, H - B0 - 0.5), S=pya.DPoint(a, B0 + 0.5),
                 E=pya.DPoint(W - B0 - 0.5, a), W=pya.DPoint(B0 + 0.5, a))[e]
    return not (pins_chip & pya.Region(pya.DBox(probe, probe).enlarged(0.05, 0.05).to_itype(dbu))).is_empty()


n = 0
for nm, kind, e, a_blk in fpl.pads():
    a = a_blk + fpl.OFF
    if kind not in TABS:
        continue
    inst = pad_inst(e, a)
    if inst is None:
        raise SystemExit('no pad instance for %s at %s %.1f' % (nm, e, a))
    b = inst.dbbox()
    inner = dict(N=H - b.bottom, S=b.top, E=W - b.left, W=b.right)[e]     # depth of the pad's inner edge
    # cell x -> along: N / W: left = a - 37.5 + x, S / E: a + 37.5 - x
    sgn = 1 if e in ('N', 'W') else -1
    tabs = [(a + sgn * (x0 - 37.5), a + sgn * (x1 - 37.5)) for x0, x1 in TABS[kind]]
    skip = SKIP_IN['vccd'] if kind in ('vccd', 'vssd') else 0.0
    if kind in ('sig', 'ana', 'noesd', 'vddq', 'vssq') and lands_on_pin(e, a):
        # onto a block pin: 20 um wide from the P_CORE plate, the last 3 um a 2.8 um neck. Wide metal
        # (>= 3 um) must keep 0.4 um from narrow metal even within one polygon (m3.3cd); bridge and
        # pin as one wide shape reached into the block, beside the router's stubs at the pin
        box(e, a - 10.0, a + 10.0, inner - 2.0, B0 - NECK_L)
        box(e, a - NECK_W / 2, a + NECK_W / 2, B0 - NECK_L - 0.5, B0)
    elif kind in ('sig', 'ana', 'noesd', 'vddq', 'vssq'):
        box(e, a - 10.0, a + 10.0, inner - 2.0, B0)      # 2 um into the P_CORE plate, abutting the block's stub
    else:
        for t0, t1 in tabs:
            box(e, t0, t1, inner - skip - 2.0, B0)
        lo = min(min(t) for t in tabs)
        hi = max(max(t) for t in tabs)
        box(e, lo, hi, inner + 1.0, B0)
    n += 1
os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
ly.write(out)
print('chip', top.name, '%g x %g um, %d pad bridges' % (W, H, n))
