# Adds the fill patterns of scripts/die/fill_magic.sh to the chip (run inside KLayout):
#   klayout -b -rd chip=<chip.gds> -rd fill=<dir> -rd out=<filled.gds> -r scripts/die/merge_fill.py
import glob
import os

import pya

chip = globals()['chip']
fdir = globals()['fill']
out = globals()['out']
ly = pya.Layout()
ly.read(chip)
top = ly.top_cell()
n = 0
for f in sorted(glob.glob(os.path.join(fdir, '*_fill_pattern_*.gds'))):
    before = set(c.cell_index() for c in ly.each_cell())
    ly.read(f)
    new = [c for c in ly.top_cells() if c.cell_index() not in before and c.cell_index() != top.cell_index()]
    for c in new:
        # the COMMENT boundary of the tile is not a mask layer
        top.insert(pya.CellInstArray(c.cell_index(), pya.Trans()))
        n += 1
ly.write(out)
print('merged', n, 'fill tiles into', out)
