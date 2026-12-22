# Bond-pad and fill check of the final chip GDS (run inside KLayout from the repository root):
#   klayout -b -rd gds=<final gds> -rd report=<txt> -r scripts/die/pad_check.py
#  * every pad of the pad list has a passivation opening (pad.drawing 76/20) over its bond area;
#    opening size and the pitch between neighbouring openings (wire bonding: the SkyWater pads'
#    own openings, 60 x 60 um class at 75 um pitch, are the reference)
#  * no fill shape (the fill datatypes x/28) inside a pad opening (+ 5 um), inside the array
#    macro's outline, or over the pad cells
import os
import sys

import pya

gds = globals()['gds']
report = globals().get('report', 'build/chip/pad_check.txt')
sys.path.insert(0, os.path.join(os.getcwd(), 'scripts', 'die'))
import floorplan as fpl  # noqa: E402

ly = pya.Layout()
ly.read(gds)
top = ly.top_cell()
dbu = ly.dbu


def reg(l, d):
    li = ly.find_layer(l, d)
    r = pya.Region(top.begin_shapes_rec(li)) if li is not None else pya.Region()
    r.merge()
    return r


pad = reg(76, 20)
lines = []
W, H, OFF = fpl.RING_W, fpl.RING_H, fpl.OFF
opened, sizes, centres = 0, [], []
missing = []
for nm, kind, e, a_blk in fpl.pads():
    a = a_blk + OFF
    x, y = dict(N=(a, H - 60.0), S=(a, 60.0), E=(W - 60.0, a), W=(60.0, a))[e]
    probe = pya.Region(pya.Box(int((x - 1) / dbu), int((y - 1) / dbu), int((x + 1) / dbu), int((y + 1) / dbu)))
    hit = pad.interacting(probe)
    if hit.is_empty():
        missing.append(nm)
        continue
    bb = hit.bbox()
    opened += 1
    sizes.append((bb.width() * dbu, bb.height() * dbu))
    centres.append((e, (bb.center().x if e in 'NS' else bb.center().y) * dbu))
pitch = []
for e in 'NESW':
    cs = sorted(c for ee, c in centres if ee == e)
    pitch += [b - a for a, b in zip(cs, cs[1:])]
lines.append('pads in the list: %d, with a passivation opening: %d, missing: %s' % (len(fpl.pads()), opened, missing or 'none'))
if sizes:
    lines.append('opening size: %.1f .. %.1f um x %.1f .. %.1f um' % (min(s[0] for s in sizes), max(s[0] for s in sizes),
                                                                 min(s[1] for s in sizes), max(s[1] for s in sizes)))
if pitch:
    lines.append('opening pitch (same edge): min %.1f um, max %.1f um' % (min(pitch), max(pitch)))
# fill
fill = pya.Region()
for l in (23, 28, 56, 36, 41, 34, 51, 59):
    fill += reg(l, 28)
pad_keep = pad.sized(int(5.0 / dbu))
f_pad = fill & pad_keep
# macro outline and pad cells (instances in the hierarchy)
mac, padcells = pya.Region(), pya.Region()
it = top.begin_instances_rec()
while not it.at_end():
    c = ly.cell(it.inst_cell().cell_index())
    if c.name.startswith('dram_macro_'):
        mac.insert((it.trans() * it.inst_trans()) * c.bbox())
    elif c.name.startswith('sky130_ef_io__') and 'com_bus' not in c.name and 'connect_' not in c.name:
        padcells.insert((it.trans() * it.inst_trans()) * c.bbox())
    it.next()
f_padc = fill & padcells
# over the array macro: the macro carries its own li / diffusion / metal-2 fill (dram_layout.py
# cell_fill, inside its cells); the chip fill (shapes outside the macro's cells) must leave poly,
# li, diffusion, metal 2 and metal 4 (the MiM contact layer) over the macro to it
# (scripts/die/fill_klayout.py NOFILL_OVER_MACRO); metal 1 / 3 / 5 chip fill over it is allowed
mac_ci = set(c.cell_index() for c in ly.each_cell() if c.name.startswith('dram_macro_'))


def chip_fill(l, d):
    li = ly.find_layer(l, d)
    if li is None:
        return pya.Region()
    it = top.begin_shapes_rec(li)
    if mac_ci:
        it.unselect_cells(list(mac_ci))     # nothing inside the macro (or below it)
    return pya.Region(it)


f_mac = pya.Region()
NOFILL = dict(poly=(28, 28), li=(56, 28), diff=(23, 28), met2=(41, 28), met4=(51, 28))   # fill datatypes (fill_klayout.py SPEC)
own = sum(((reg(*ld) & mac).count() for ld in NOFILL.values()))
for nm, ld in NOFILL.items():
    f_mac += chip_fill(*ld) & mac
lines.append('fill shapes: %d; in pad openings (+5 um): %d; over pad cells: %d'
             % (fill.count(), f_pad.count(), f_padc.count()))
lines.append('array macro (%d outline): its own fill (poly / li / diff / met2 / met4 fill layers) %d shapes; '
             'chip fill on those layers over it: %d' % (mac.count(), own, f_mac.count()))
ok = not missing and f_pad.is_empty() and f_mac.is_empty() and f_padc.is_empty()
lines.insert(0, 'PAD_CHECK: %s' % ('PASS' if ok else 'FAIL'))
open(report, 'w').write('\n'.join(lines) + '\n')
print('\n'.join(lines))
