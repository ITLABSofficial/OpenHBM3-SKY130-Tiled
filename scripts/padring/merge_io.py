# Merge the SkyWater I/O cells (sky130_fd_io) and the Efabless wrappers (sky130_ef_io, open_pdks)
# into one GDS library:  klayout -b -rd fdio=<sky130_fd_io repo> -rd efio=<open_pdks>/sky130/custom/sky130_fd_io -rd out=io.gds -r merge_io.py
import glob
import os
import pya
ly = pya.Layout()
opt = pya.LoadLayoutOptions()
opt.cell_conflict_resolution = pya.LoadLayoutOptions.SkipNewCell
files = [os.path.join(efio, 'gds', f) for f in ('sky130_ef_io.gds', 'sky130_ef_io__analog.gds')]
files += sorted(glob.glob(os.path.join(fdio, 'cells', '*', '*.gds')))
for f in files:
    ly.read(f, opt)
empty = sorted(c.name for c in ly.each_cell() if c.is_empty() and c.child_instances() == 0 and c.parent_cells() > 0)
print('cells', ly.cells(), 'empty referenced', len(empty), empty[:20])
ly.write(out)
