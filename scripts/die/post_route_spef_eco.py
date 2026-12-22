#!/usr/bin/env python3
"""SPEF-grounded 3-corner post-route ECO: closes residual FF/TT hold, SS slew/cap DRV,
and final antenna net using REAL extracted parasitics (read_spef) with low-impact 4-thread routing."""
import importlib.util
import json
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
D = os.path.abspath(sys.argv[1])
THREADS = int(sys.argv[2]) if len(sys.argv) > 2 else 4
BLK = 'dram_die_2tile'

sys.argv = [sys.argv[0]]
spec = importlib.util.spec_from_file_location('flow', os.path.join(REPO, 'scripts', 'sky130_flow.py'))
flow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flow)
import openroadpy as o  # noqa: E402

B = flow.BLOCKS[BLK]
d = flow.load(o, 'all', odb=os.path.join(D, f'{BLK}.odb'), macros=B['macros'])
t = flow.tcl_logger(d)
t(f'set_thread_count {THREADS}')
t('read_sdc %s' % os.path.join(D, 'design_ss.sdc'))
t('set_propagated_clock [all_clocks]')
flow.margins(t, ['wck', 'ck', 'dclk'])
t('set_dont_use {%s}' % flow.DONT_USE)
if B.get('fixed_cells'):
    t('set_dont_touch [get_cells -hierarchical {%s}]' % B['fixed_cells'])
if B.get('fixed_drv_pins'):
    t('set_dont_touch [get_nets -of_objects [get_pins -hierarchical {%s}]]' % B['fixed_drv_pins'])
t('set_dont_touch [get_nets {vref dq[*] wck ck r[*] c[*] dclk_o locked_o}]')
t('source %s' % os.path.join(flow.PLAT, 'setRC.tcl'))
t('read_spef %s' % os.path.join(D, f'{BLK}.spef'))

# 1. Remove ALL fillers including decaps (remove_fillers alone leaves decap_* and causes DPL-0005/DRT-0085!)
flow._remove_all_fillers(d, t)
t('set_placement_padding -global -left 0 -right 0')
t('global_route -start_incremental')
# 2. Repair real SPEF slew/cap DRVs + hold across SS/TT/FF + protect setup
t('repair_design -slew_margin 10 -cap_margin 10')
t('repair_timing -hold -hold_margin 0.08 -max_buffer_percent 50')
t('repair_timing -setup -setup_margin 0.05 -max_buffer_percent 50')
t('detailed_placement -max_displacement {500 500}')
flow._checked(d, 'check_placement')

# 3. Incremental GRT + clear old dbWire (prevents DRT-1010 non-orthogonal wire error!) + clean detailed_route
flow._checked(d, 'global_route -end_incremental -congestion_iterations 50 -allow_congestion -congestion_report_file %s' % os.path.join(D, 'congestion_eco.rpt'))
odb_ = sys.modules['src.odb.odb']
nw = 0
for n in d.getBlock().getNets():
    if n.isSpecial():
        continue
    w = n.getWire()
    if w is not None:
        odb_.dbWire_destroy(w)
        nw += 1
print(f'post_route_spef_eco: cleared {nw} signal dbWires before detailed_route', flush=True)
dr = 'detailed_route -output_drc %s -droute_end_iter 20 -verbose 1' % os.path.join(D, 'drc.rpt')
flow._checked(d, dr)
for it in range(3):
    ant = flow._capture(d, 'check_antennas')
    if 'Found 0 net violations' in ant:
        break
    t('repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin %d' % (30 + 5 * it))
    t('detailed_placement -max_displacement {500 500}')
    flow._checked(d, 'check_placement')
    flow._checked(d, dr)

bad = flow.unrouted_nets(d.getBlock())
if bad:
    sys.exit(f'ECO unrouted nets: {len(bad)} ({bad[:5]})')

# 4. Fillers + global connect + write updated database, DEF, Verilog, SPEF
t('set_placement_padding -global -left 0 -right 0')
t('filler_placement {%s}' % B.get('fillers', flow.FILLERS))
flow._checked(d, 'check_placement')
t('source %s' % os.path.join(flow.PLAT, 'global_connect.tcl'))
for m in B.get('macros', ()):
    for net in m.get('supplies', ()):
        t('add_global_connection -net {%s} -inst_pattern {%s} -pin_pattern {^%s$} -power'
          % (net, m['inst'].replace('.', r'\.').replace('[', r'\[').replace(']', r'\]'), net))
t('global_connect')

ant_out = flow._capture(d, 'check_antennas -report_file %s' % os.path.join(D, 'antenna.rpt'))
mm = re.search(r'Found (\d+) net violations', ant_out)
ant_n = int(mm.group(1)) if mm else -1
drc_txt = open(os.path.join(D, 'drc.rpt')).read() if os.path.exists(os.path.join(D, 'drc.rpt')) else ''
drc_n = len(re.findall(r'^  violation type:', drc_txt, re.M))

t('define_process_corner -ext_model_index 0 X')
t('extract_parasitics -ext_model_file %s' % os.path.join(flow.PLAT, 'rcx_patterns.rules'))
t('write_spef %s' % os.path.join(D, f'{BLK}.spef'))
d.writeDb(os.path.join(D, f'{BLK}.odb'))
d.writeDef(os.path.join(D, f'{BLK}.def'))
t('write_verilog %s' % os.path.join(D, f'{BLK}_pnr.vg'))

pj = json.load(open(os.path.join(D, 'pnr.json')))
pj['detailed_route_drc_violations'] = drc_n
pj['antenna_net_violations'] = ant_n
pj['cells_after'] = len(d.getBlock().getInsts())
pj['spef_eco'] = True
open(os.path.join(D, 'pnr.json'), 'w').write(json.dumps(pj, indent=1))
print(f'=== SPEF_ECO_DONE: drc={drc_n} antenna={ant_n} cells={pj["cells_after"]} ===')
