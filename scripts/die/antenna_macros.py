#!/usr/bin/env python3
"""OpenROAD check_antennas of a routed block with the macros' gate areas in their LEFs.

The flow's own check (sky130_flow.py) reads the macro LEFs without ANTENNAGATEAREA, so nets that
end only at macro inputs are not checked. This writes the LEFs with the gate areas of the macros'
LVS netlists (scripts/die/macro_antenna_lef.py), reads the routed DEF with them and runs
check_antennas.

The tie cell sky130_fd_sc_hd__conb_1 carries no ANTENNADIFFAREA on HI / LO, yet its layout ties LO to
VGND and HI to VPWR through a short poly resistor (sky130_fd_pr__res_generic_po, l 0.045 um, w 0.48 um,
in Magic's extraction of the cell). The rail is a met1 row rail on the row's tap diffusion, so a tie
net is on diffusion from the first metal on. TIE_DIFF gives HI / LO a diffusion area of 0.0225 um2, a
lower bound: a diffusion under even one 0.17 um licon is larger. TIE_DIFF=0 leaves the tie pins bare.
Run with the OpenROAD Python of the flow:

  $PY scripts/die/antenna_macros.py <routed.def> <out dir>"""
import os
import subprocess
import sys

import openroadpy as o

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = os.path.join(REPO, 'netlists', 'sky130')
MACROS = [('dram_macro/dram_macro_16x16x576_hier.spice.gz', 'dram_macro_16x16x576', 'dram_macro/dram_macro_16x16x576.lef'),
          ('phy_analog/sst_out_lvs.spice', 'sst_out', 'phy_analog/sst_out.lef'),
          ('phy_analog/ct_rx_lvs.spice', 'ct_rx', 'phy_analog/ct_rx.lef')]
deff, out = sys.argv[1:3]
os.makedirs(out, exist_ok=True)
tech = o.Tech()
tech.readLef(os.path.join(REPO, 'synth', 'sky130', 'lef', 'sky130_fd_sc_hd.tlef'))
TIE = float(os.environ.get('TIE_DIFF', '0.0225'))
lef, cell = [], None
for line in open(os.path.join(REPO, 'synth', 'sky130', 'lef', 'sky130_fd_sc_hd_merged.lef')):
    lef.append(line)
    a = line.split()
    if a[:1] == ['MACRO']:
        cell = a[1]
    elif TIE > 0 and cell == 'sky130_fd_sc_hd__conb_1' and a[:2] in (['PIN', 'HI'], ['PIN', 'LO']):
        lef.append('    ANTENNADIFFAREA %.4f ;\n' % TIE)
open(os.path.join(out, 'sc_hd_merged.lef'), 'w').writelines(lef)
tech.readLef(os.path.join(out, 'sc_hd_merged.lef'))
for sp, top, lef in MACROS:
    ol = os.path.join(out, os.path.basename(lef))
    subprocess.run([sys.executable, os.path.join(REPO, 'scripts', 'die', 'macro_antenna_lef.py'),
                    os.path.join(P, sp), top, os.path.join(P, lef), ol], check=True)
    tech.readLef(ol)
d = o.Design(tech)
d.evalTclString('read_def %s' % deff)
d.evalTclString('check_antennas -report_file %s' % os.path.join(out, 'antenna_macros%s.rpt' % ('' if TIE > 0 else '_bare')))
print('ANTENNA_MACROS_DONE')
