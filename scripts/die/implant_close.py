# Close the implant gaps that abutting macros leave between them (run inside KLayout):
#   klayout -b -rd gds=<chip.gds> -rd out=<chip.gds> -r scripts/die/implant_close.py
# The SST output stages (sst_out) sit at a 76 um pitch; their p+ implant (psdm: the tap strip at
# one cell edge, the poly-resistor implant at the other) reaches past the LEF outline, so two
# neighbours leave psdm 0.335 um apart (psdm.1: space >= 0.38 um). Each gap is covered by one
# rectangle: the bounding box of the gap and of both neighbours within 0.6 um of it, so that no
# narrow bridge (psdm.2: width >= 0.38 um) is left. A rectangle that would touch n implant, n
# diffusion or an n-well is not drawn (reported). The result is checked here for psdm / nsdm
# width and space around every patch. Shapes go into the top cell.
import pya

ly = pya.Layout()
ly.read(gds)
top = ly.top_cell()
dbu = ly.dbu
LAY = dict(psdm=(94, 20), nsdm=(93, 44), diff=(65, 20), tap=(65, 44), nwell=(64, 20))


def reg(name):
    return pya.Region(top.begin_shapes_rec(ly.layer(*LAY[name]))).merged()


U = lambda v: int(round(v / dbu))
H = U(0.38) // 2 + 1
bad_total = 0
for imp, other in (('psdm', 'nsdm'), ('nsdm', 'psdm')):
    r = reg(imp)
    o = reg(other)
    # gaps of this implant not taken by the other one (an n / p implant abutment is legal); the
    # closing also reports some corner-to-corner spots that the DRC's euclidean space accepts:
    # those are left alone when a rectangle would come near the other implant
    gap = (r.sized(H).sized(-H) - r - o).merged()
    forbid = o.sized(U(0.13)) + (reg('diff') + reg('tap')).interacting(o)
    if imp == 'psdm':
        forbid += reg('nwell').interacting(reg('diff') & o)     # n-wells with n+ inside
    patches, skipped = pya.Region(), 0
    for g in gap.each():
        win = pya.Region(g.bbox().enlarged(U(0.6), U(0.6)))
        local = ((r & win) + pya.Region(g)).merged()
        box = pya.Region(local.bbox())
        if not (box & forbid).is_empty():
            skipped += 1
            continue
        patches.insert(local.bbox())
    patches.merge()
    top.shapes(ly.layer(*LAY[imp])).insert(patches)
    after = (r + patches).merged()
    around = patches.sized(U(1.0))
    w = after.width_check(U(0.38)).edges().inside_part(around).count()
    s = after.space_check(U(0.38)).edges().inside_part(around).count()
    bad_total += w + s
    print('implant_close: %s %d gaps, %d rectangles drawn, %d skipped (n implant / diffusion near); '
          'around them: width < 0.38 %d, space < 0.38 %d' % (imp, gap.count(), patches.count(), skipped, w, s))
print('IMPLANT_CLOSE: %s' % ('PASS' if bad_total == 0 else 'FAIL'))
ly.write(out)
