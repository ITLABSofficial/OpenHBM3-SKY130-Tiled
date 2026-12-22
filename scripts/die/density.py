# Density check of the SkyWater rules (open_pdks check_density.py): 700 x 700 um windows stepped by
# 70 um, drawing + fill layers (run inside KLayout):
#   klayout -b -rd gds=<chip.gds> [-rd report=<txt>] -r scripts/die/density.py
# Limits: FOM 33..57 %, LI 35..60 %, MET1..MET4 35..60 %, MET5 45..76 % (poly: reported only).
import pya

gds = globals()['gds']
report = globals().get('report', '')
# core=<um>: also the windows that lie wholly inside the chip edge inset by this (the pad ring)
core = float(globals().get('core', '0'))
tiles = globals().get('tiles', '')
ly = pya.Layout()
ly.read(gds)
top = max(ly.top_cells(), key=lambda c: c.bbox().area())   # (unused fill cells are top cells too)
bb = top.bbox()
dbu = ly.dbu
LAYERS = [('FOM', [(65, 20), (23, 28)], 0.33, 0.57), ('POLY', [(66, 20), (28, 28)], 0.0, 1.0),
          ('LI', [(67, 20), (56, 28)], 0.35, 0.60), ('MET1', [(68, 20), (36, 28)], 0.35, 0.60),
          ('MET2', [(69, 20), (41, 28)], 0.35, 0.60), ('MET3', [(70, 20), (34, 28)], 0.35, 0.60),
          ('MET4', [(71, 20), (51, 28)], 0.35, 0.60), ('MET5', [(72, 20), (59, 28)], 0.45, 0.76)]
P = int(round(70.0 / dbu))
nx = bb.width() // P
ny = bb.height() // P
lines = []
bad = 0


class _Recv(pya.TileOutputReceiver):
    def __init__(self, a):
        self.a = a

    def put(self, ix, iy, tile, obj, dbu, clip):
        self.a[iy][ix] = obj


for name, lds, lo, hi in LAYERS:
    a = [[0.0] * nx for _ in range(ny)]
    tp = pya.TilingProcessor()
    tp.tile_size(70.0, 70.0)
    tp.tile_origin(bb.left * dbu, bb.bottom * dbu)
    tp.tiles(nx, ny)
    tp.threads = 4
    names = []
    for k, (l, d) in enumerate(lds):
        li = ly.find_layer(l, d)
        if li is not None:
            tp.input('l%d' % k, ly, top.cell_index(), li)
            names.append('l%d' % k)
    tp.output('o', _Recv(a))
    if names:
        tp.queue('_output(o, ((%s).merged & _tile).area)' % ' + '.join(names))
        tp.execute('density %s' % name)
    worst_lo, worst_hi = 1.0, 0.0
    nbad = 0
    wlo = None
    k0 = int(-(-core // 70.0)) if core else 0
    for wy in range(k0, ny - 9 - k0):
        for wx in range(k0, nx - 9 - k0):
            s = sum(a[wy + j][wx + i] for j in range(10) for i in range(10))
            dens = s / float(10 * P) ** 2
            if dens < worst_lo:
                wlo = (bb.left * dbu + 70.0 * wx, bb.bottom * dbu + 70.0 * wy)
            worst_lo = min(worst_lo, dens)
            worst_hi = max(worst_hi, dens)
            if dens < lo or dens > hi:
                nbad += 1
    bad += nbad if name != 'POLY' else 0
    lines.append('%-5s density %.3f .. %.3f (limits %.2f .. %.2f): %d windows outside' % (name, worst_lo, worst_hi, lo, hi, nbad)
                 + ('; lowest window at x %.0f, y %.0f um' % wlo if wlo and nbad else ''))
    if tiles:
        # tiles=<file>: the 70 um tile densities of the layer (one row per tile row, bottom first)
        with open(tiles, 'a') as f:
            f.write('# %s origin %.1f %.1f\n' % (name, bb.left * dbu, bb.bottom * dbu))
            for row in a:
                f.write(' '.join('%.3f' % (v / float(P) ** 2) for v in row) + '\n')
lines.append('DENSITY%s: %s' % (' (windows inside the %g um pad ring)' % core if core else '', 'PASS' if bad == 0 else 'FAIL (%d windows)' % bad))
print('\n'.join(lines))
if report:
    open(report, 'w').write('\n'.join(lines) + '\n')
