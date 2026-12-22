# Density fill of the chip in KLayout, with the fill parameters of Magic's SkyWater fill style
# (sky130A-cifout.tech, style wafflefill: square slots, a keep-out around every drawn shape):
#
#   klayout -b -rd gds=<chip.gds> -rd out=<filled.gds> [-rd check=1] -r scripts/die/fill_klayout.py
#
# Fill goes to the SkyWater fill datatypes (FOM 23/28, poly 28/28, li 56/28, met1 36/28, met2 41/28,
# met3 34/28, met4 51/28, met5 59/28). check=1 writes the fill on the drawing layers instead, so that
# the full DRC deck (sky130A_mr.drc) checks it against every drawn shape.
# Excluded: the pad cells (their metal is the foundry's) and anything within the keep-out.
import gc
import pya

gds = globals()['gds']
out = globals()['out']
check = globals().get('check', '0') == '1'

ly = pya.Layout()
ly.read(gds)
top = ly.top_cell()
dbu = ly.dbu
bb = top.bbox()


def um(v):
    return int(round(v / dbu))


_nw = None


_MACRO_CI = [c.cell_index() for c in ly.each_cell() if c.name.startswith('dram_macro_')]


def _rec(li, skip_macro, clip=None):
    it = top.begin_shapes_rec_touching(li, clip) if clip is not None else top.begin_shapes_rec(li)
    if skip_macro and _MACRO_CI:
        it.unselect_cells(_MACRO_CI)
    return it


def region(*lds, skip_macro=False, clip=None):
    r = pya.Region()
    for ld in lds:
        if isinstance(ld, tuple) and ld[0] == 'grow':
            gl = ly.find_layer(*ld[1])
            if gl is not None:
                c2 = clip.enlarged(um(ld[2] + 1.0), um(ld[2] + 1.0)) if clip is not None else None
                r += pya.Region(_rec(gl, skip_macro, c2)).merged().sized(um(ld[2]))
            continue
        if ld == 'nwell_edge':
            c2 = clip.enlarged(um(1.0), um(1.0)) if clip is not None else None
            nw = pya.Region(_rec(ly.layer(64, 20), False, c2)).merged()
            r += (nw.sized(um(0.34)) - nw.sized(-um(0.34))).merged()
            del nw
            continue
        l, d = ld
        li = ly.find_layer(l, d)
        if li is not None:
            r += pya.Region(_rec(li, skip_macro, clip))
    r.merge()
    if clip is not None:
        r &= pya.Region(clip)
    return r


# pad cells (and their corner / filler slices): no fill over them
pads = pya.Region()
for inst in top.each_inst():
    c = inst.cell
    if c.name.startswith('padring'):
        for sub in c.each_inst():
            pads.insert(sub.bbox().transformed(inst.trans))
pads = pads.merged().sized(um(2.0))
die = pya.Region(bb).sized(-um(5.0))
# the array macro (its li / met4 / diffusion are at or above the density limits already): its
# place from the floorplan (block offset + macro position, scripts/die/floorplan.py)
import os, sys  # noqa: E401
sys.path.insert(0, os.path.join(os.getcwd(), 'scripts', 'die'))
import floorplan as _fp  # noqa: E402
macro = pya.Region()
for _, (_mx, _my), _ in _fp.MACROS_AT:
    _x, _y = _fp.OFF + _mx, _fp.OFF + _my
    macro.insert(pya.DBox(_x - 2.0, _y - 2.0, _x + _fp.MACRO_W + 2.0, _y + _fp.MACRO_H + 2.0).to_itype(dbu))
macro.merge()
# the macro cell's own outline in the GDS (its drawing reaches 3 um past the LEF height): the
# keep-out is the larger of the two, so no chip fill lands next to the macro's own shapes
_it = top.begin_instances_rec()
while not _it.at_end():
    _c = ly.cell(_it.inst_cell().cell_index())
    if _c.name.startswith('dram_macro_'):
        macro += pya.Region(((_it.trans() * _it.inst_trans()) * _c.bbox()).enlarged(um(2.0), um(2.0)))
    _it.next()
macro.merge()
NOFILL_OVER_MACRO = ('poly', 'met4', 'li', 'fom', 'met2')   # (dense there; met4 is the MiM contact layer); diffusion fill over
# the macro: li, diffusion and metal 2 are filled in the macro's own cells (dram_layout.py cell_fill), so
# the chip fill leaves the macro to them (and skips the macro's shapes for those layers: flattened,
# its millions of dummies took the machine's memory)


class _Recv(pya.TileOutputReceiver):
    def __init__(self, a):
        self.a = a

    def put(self, ix, iy, tile, obj, dbu_, clip):
        self.a[(ix, iy)] = obj


def dense_tiles(lds, limit, t=70.0):
    """70 um tiles where the drawn layers already cover more than 'limit': no fill there"""
    nx = int(bb.width() * dbu // t) + 1
    ny = int(bb.height() * dbu // t) + 1
    a = {}
    tp = pya.TilingProcessor()
    tp.tile_size(t, t)
    tp.tile_origin(bb.left * dbu, bb.bottom * dbu)
    tp.tiles(nx, ny)
    tp.threads = 4
    names = []
    for k, (l, d) in enumerate(lds):
        li = ly.find_layer(l, d)
        if li is not None:
            tp.input('l%d' % k, ly, top.cell_index(), li)
            names.append('l%d' % k)
    if not names:
        return pya.Region()
    tp.output('o', _Recv(a))
    tp.queue('_output(o, ((%s).merged & _tile).area)' % ' + '.join(names))
    tp.execute('dense tiles')
    r = pya.Region()
    T = um(t)
    for (ix, iy), ar in a.items():
        if ar > limit * T * T:
            r.insert(pya.Box(bb.left + ix * T, bb.bottom + iy * T, bb.left + (ix + 1) * T, bb.bottom + (iy + 1) * T))
    return r.merged()


# per layer: tiles already this dense get no fill (the upper limit is 0.60, 0.76 for met5)
DENSE = dict(li=0.45, met4=0.45, fom=0.42, met1=0.45, met2=0.45, met3=0.45, met5=0.6)

# (name, drawing layer, fill datatype layer, obstruction layers, passes [(keep-out um, square um,
# gap um)]): coarse, medium and fine passes as Magic's style; every pass sees the earlier fill
M = [(3.0, 2.0, 0.8), (1.0, 1.0, 0.5), (0.45, 0.5, 0.45)]
# metal 1 .. 3 (die14: 0.28 .. 0.39 in the standard-cell area with the 3 um keep-out): nearer to the
# drawn shapes; keep-outs well above the layers' spacing (0.14 / 0.14 / 0.3 um)
M13 = [(1.0, 2.0, 0.8), (0.5, 1.0, 0.5), (0.45, 0.5, 0.45)]
M12 = [(1.0, 2.0, 0.8), (0.5, 1.0, 0.5), (0.3, 0.5, 0.3)]        # metal 1 / 2: spacing 0.14 um
SPEC = [
    ('met1', (68, 20), (36, 28), [(68, 20)], M12),
    ('met2', (69, 20), (41, 28), [(69, 20)], M12),
    ('met3', (70, 20), (34, 28), [(70, 20), ('grow', (89, 44), 1.5)],M13),   # MiM top plates: 1.5 um extra
    ('met4', (71, 20), (51, 28), [(71, 20), (89, 44)], M),
    ('met5', (72, 20), (59, 28), [(72, 20)], [(1.6, 10.0, 1.6), (1.6, 6.0, 1.6), (1.6, 3.0, 1.6)]),
    ('li', (67, 20), (56, 28), [(67, 20)], [(2.0, 1.5, 0.5), (0.4, 0.5, 0.3)]),
    # diffusion and poly: away from all active, poly and wells
    # (n-well: only its edges are kept clear, a band given below as layer 'nwell_edge')
    ('fom', (65, 20), (23, 28), [(65, 20), (65, 44), (66, 20), 'nwell_edge'], [(1.5, 4.08, 1.6), (0.6, 1.5, 0.6), (0.3, 0.5, 0.3)]),   # last: into the fill cells' rows
    ('poly', (66, 20), (28, 28), [(65, 20), (65, 44), (66, 20), (23, 28), 'nwell_edge'], [(1.0, 0.72, 0.36)]),
]
# final pass ("waffle"): the remaining free area (keep-out k) cut by a grid of slots (squares s,
# gap g), pieces narrower than w (min width + margin) or smaller than a (min area) dropped: it reaches
# into the narrow spaces between the rows' rails that no whole square fits
WAFFLE = dict(met1=(0.2, 1.5, 0.2, 0.3, 0.1), met2=(0.2, 1.5, 0.2, 0.3, 0.1), met3=(0.45, 1.5, 0.45, 0.4, 0.3),
              met4=(0.45, 1.5, 0.45, 0.4, 0.3), met5=(1.6, 10.0, 1.6, 1.7, 2.6), li=(0.25, 1.0, 0.3, 0.2, 0.06),
              fom=(0.3, 1.5, 0.3, 0.42, 0.3))
# minimum spacing of each layer (sky130A_mr: m1.2, m2.2, m3.2, m4.2, m5.2, li.3, difftap.3)
SPACE = dict(met1=0.14, met2=0.14, met3=0.3, met4=0.3, met5=1.6, li=0.17, fom=0.27)
for name, draw, fill, obs, passes in SPEC:
    tgt = ly.layer(*(draw if check else fill))
    total = 0
    nofill = dense_tiles([draw], DENSE[name]) if name in DENSE else pya.Region()
    for k, (keep, sq, gap) in enumerate(passes):
        # Process each fill pass in 8 pitch-aligned horizontal bands so peak Region RAM stays
        # < 250 MB (avoids zram swap thrashing on large macros like met1 inside dram_macro).
        fc = ly.create_cell('fill_%s_%d' % (name, k))
        fc.shapes(tgt).insert(pya.Box(0, 0, um(sq), um(sq)))
        pbox = pya.Box(-um(gap / 2.0), -um(gap / 2.0), um(sq + gap / 2.0), um(sq + gap / 2.0))
        pitch = um(sq + gap)
        nb = 8
        band_h = max(pitch, ((bb.height() // nb + pitch - 1) // pitch) * pitch)
        pad_c = um(keep + 4.0)
        for bi in range(nb):
            y0 = bb.bottom + bi * band_h
            y1 = min(bb.top, y0 + band_h)
            if y0 >= bb.top:
                break
            band_box = pya.Box(bb.left, y0, bb.right, y1)
            band = pya.Region(band_box)
            clip_box = band_box.enlarged(pad_c, pad_c)
            o = region(*(obs + [fill]), skip_macro=name in NOFILL_OVER_MACRO, clip=clip_box)
            free = ((die & band) - (pads & band) - (o.sized(um(keep)) & band)).merged()
            del o
            free -= (nofill & band)
            if name in NOFILL_OVER_MACRO:
                free -= (macro & band)
            if not free.is_empty():
                top.fill_region(free, fc.cell_index(), pbox, pya.Point(bb.left, bb.bottom))
            del free, band
        gc.collect()
        n = sum(inst.size() for inst in top.each_inst() if inst.cell_index == fc.cell_index())
        total += n * sq * sq
    if name in WAFFLE:
        keep, s_, g_, w_, a_ = WAFFLE[name]
        # Process waffle in 8 pitch-aligned horizontal bands with band-clipped obstruction regions
        P_ = um(s_ + g_)
        nb = 8
        band_h = max(P_, ((bb.height() // nb + P_ - 1) // P_) * P_)
        pad_c = um(keep + 4.0)
        for bi in range(nb):
            y0 = bb.bottom + bi * band_h
            y1 = min(bb.top, y0 + band_h)
            if y0 >= bb.top:
                break
            band_box = pya.Box(bb.left, y0, bb.right, y1)
            band = pya.Region(band_box)
            clip_box = band_box.enlarged(pad_c, pad_c)
            o = region(*(obs + [fill]), skip_macro=name in NOFILL_OVER_MACRO, clip=clip_box)
            free = ((die & band) - (pads & band) - (o.sized(um(keep)) & band)).merged()
            del o
            free -= (nofill & band)
            if name in NOFILL_OVER_MACRO:
                free -= (macro & band)
            if free.is_empty():
                continue
            slots = pya.Region()
            x = bb.left
            while x < bb.right:
                slots.insert(pya.Box(x + um(s_), y0, x + P_, y1))
                x += P_
            y = y0
            while y < y1:
                slots.insert(pya.Box(bb.left, y + um(s_), bb.right, min(y1, y + P_)))
                y += P_
            w = (free - slots).merged()
            del free, slots
            w = w.rectangles().with_bbox_min(um(w_), None, False).with_area(int(a_ / dbu / dbu), None, False)
            w = w.with_bbox_width(um(w_), None, False).with_bbox_height(um(w_), None, False)
            bad = w.space_check(um(SPACE[name]), False, pya.Metrics.Euclidian).polygons()
            if not bad.is_empty():
                w -= w.interacting(bad)
            top.shapes(tgt).insert(w)
            total += w.area() * dbu * dbu
            del w, bad, band
        gc.collect()
    del nofill
    gc.collect()
    print('%-5s fill area %.3f mm2' % (name, total * 1e-6), flush=True)
for c in list(ly.top_cells()):
    if c.cell_index() != top.cell_index():
        ly.delete_cell(c.cell_index())         # fill cells of passes that placed nothing
ly.write(out)
print('wrote', out)
