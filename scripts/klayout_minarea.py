# KLayout script: complete metal pieces below the minimum area in a GDS.
#   klayout -zz -rd in_gds=A.gds -rd out_gds=B.gds -rd top=TOP -r scripts/klayout_minarea.py
#
# The detailed router leaves short met3 pieces where a met2->met3 via and a
# met3->met4 via sit next to each other (no wire between them): the merged
# met3 shape is about 0.19 um2, the rule (m3.6) asks for 0.24 um2. Each such
# piece gets a rectangle on the same layer that extends it along the
# preferred direction (met3 horizontal) to 0.26 um2; the rectangle is used only
# if it keeps the minimum spacing (0.3 um, plus 5 nm) to every other shape on
# the layer, else one-sided extensions and then the other direction are tried.
# The patch touches only its own piece, so it does not change connectivity.
import pya

RULES = {  # gds layer: (min area um2, spacing um, preferred direction)
    (70, 20): (0.24, 0.30, 'h'),   # met3
    (69, 20): (0.0676, 0.14, 'v'), # met2
    (71, 20): (0.24, 0.30, 'v'),   # met4
}

ly = pya.Layout()
ly.read(in_gds)  # noqa: F821
topc = ly.cell(top)  # noqa: F821
dbu = ly.dbu
report = []
for (ln, dt), (amin, sp, pref) in RULES.items():
    li = ly.find_layer(ln, dt)
    if li is None:
        continue
    reg = pya.Region(topc.begin_shapes_rec(li))
    reg.merge()
    small = reg.with_area(0, int(amin / dbu / dbu) - 1, False)
    # neighbours: the layer clipped to a window around the piece (a die with a memory macro
    # has millions of shapes on these layers; subtracting from the whole layer per piece stalled)
    fixed = failed = 0
    tgt = (amin + 0.02) / dbu / dbu
    gap = int(round((sp + 0.005) / dbu))
    T = 20000                                     # 20 um tiles
    tiles = {}
    if not small.is_empty():
        for p in reg.each():
            b = p.bbox()
            for tx in range(b.left // T, b.right // T + 1):
                for ty in range(b.bottom // T, b.top // T + 1):
                    tiles.setdefault((tx, ty), []).append(p)
    for poly in small.each():
        bb = poly.bbox()
        w, h = bb.width(), bb.height()
        own = pya.Region(poly)
        wb = bb.enlarged(4 * gap, 4 * gap)
        near_p = {}
        for tx in range(wb.left // T, wb.right // T + 1):
            for ty in range(wb.bottom // T, wb.top // T + 1):
                for p in tiles.get((tx, ty), ()):
                    near_p[id(p)] = p
        others = pya.Region()
        for p in near_p.values():
            if p.bbox().overlaps(wb) or p.bbox().touches(wb):
                others.insert(p)
        others = others - own
        cands = []
        for d in ([pref, 'h' if pref == 'v' else 'v']):
            if d == 'h':
                need = max(0, int(tgt / h) - w + 1)
                cands += [(need // 2 + 1, need // 2 + 1, 0, 0), (need + 1, 0, 0, 0), (0, need + 1, 0, 0)]
            else:
                need = max(0, int(tgt / w) - h + 1)
                cands += [(0, 0, need // 2 + 1, need // 2 + 1), (0, 0, need + 1, 0), (0, 0, 0, need + 1)]
        done = False
        for l_, r_, b_, t_ in cands:
            g = int(round(0.005 / dbu))          # manufacturing grid 5 nm
            patch = pya.Box(((bb.left - l_) // g) * g, ((bb.bottom - b_) // g) * g,
                            -((-(bb.right + r_)) // g) * g, -((-(bb.top + t_)) // g) * g)
            near = others & pya.Region(patch.enlarged(gap - 1, gap - 1))
            if near.is_empty():
                topc.shapes(li).insert(patch)
                fixed += 1
                done = True
                break
        if not done:
            failed += 1
    report.append('%d/%d: %d pieces below %.4f um2, %d completed, %d not' % (ln, dt, small.size(), amin, fixed, failed))
# holes below the minimum hole area (m1.7 / m2.7 / m5.7 0.14 um2, m3.7 / m4.7 0.2 um2): filled on
# their layer. A hole lies inside one merged polygon, so its metal is one net and the fill does not
# change connectivity; a hole with any shape of the layer inside it is left alone. die34: the router
# looped a met3 wire next to a block pin and left a 0.47 x 0.38 um hole between wire and pin; the
# block deck has no hole rule, the chip deck (sky130A_mr, m3.7) found it.
HOLES = {(68, 20): 0.14, (69, 20): 0.14, (70, 20): 0.2, (71, 20): 0.2, (72, 20): 0.14}
for (ln, dt), amin in HOLES.items():
    li = ly.find_layer(ln, dt)
    if li is None:
        continue
    reg = pya.Region(topc.begin_shapes_rec(li))
    reg.merge()
    small = reg.holes().with_area(0, int(amin / dbu / dbu) - 1, False)
    filled = skipped = 0
    for h in small.each():
        hr = pya.Region(h)
        if not (hr & reg).is_empty():
            skipped += 1
            continue
        topc.shapes(li).insert(h)
        filled += 1
    report.append('%d/%d: %d holes below %.2f um2, %d filled, %d left (shapes inside)' % (ln, dt, small.size(), amin, filled, skipped))
# narrow same-net corner steps (m1.1 / m2.1 < 0.140 um, m3.1 < 0.300 um where two same-net wires
# touch at a corner jog): bridge the corner bbox on the same layer only if spacing to every
# other polygon is preserved, so connectivity is unchanged.
CORNERS = {(68, 20): (0.140, 0.140), (69, 20): (0.140, 0.140), (70, 20): (0.300, 0.300)}
for (ln, dt), (wmin, sp) in CORNERS.items():
    li = ly.find_layer(ln, dt)
    if li is None:
        continue
    reg = pya.Region(topc.begin_shapes_rec(li))
    reg.merge()
    viols = reg.width_check(int(round(wmin / dbu)))
    fixed = skipped = 0
    g = int(round(0.005 / dbu))
    gap = int(round((sp + 0.005) / dbu))
    seen_boxes = set()
    for ep in viols.each():
        b = ep.bbox()
        # Expand to at least wmin (140 nm + 10 nm margin) in both x and y, snapped to 5 nm grid
        wmin_dbu = int(round((wmin + 0.010) / dbu))
        ex = max(0, (wmin_dbu - b.width() + 1) // 2)
        ey = max(0, (wmin_dbu - b.height() + 1) // 2)
        b = b.enlarged(ex, ey)
        patch = pya.Box((b.left // g) * g, (b.bottom // g) * g,
                        -((-b.right) // g) * g, -((-b.top) // g) * g)
        key = (patch.left, patch.bottom, patch.right, patch.top)
        if key in seen_boxes:
            continue
        seen_boxes.add(key)
        wb = patch.enlarged(4 * gap, 4 * gap)
        local = pya.Region(topc.begin_shapes_rec_touching(li, wb))
        local.merge()
        own = local.interacting(pya.Region(patch))
        if own.count() != 1:
            skipped += 1
            continue
        others = local - own
        if (others & pya.Region(patch.enlarged(gap - 1, gap - 1))).is_empty():
            topc.shapes(li).insert(patch)
            fixed += 1
        else:
            skipped += 1
    report.append('%d/%d: %d width-step edge-pairs < %.3f um, %d corner patches added, %d skipped' % (ln, dt, viols.count(), wmin, fixed, skipped))
ly.write(out_gds)  # noqa: F821
for r in report:
    print('[MINAREA] ' + r)
