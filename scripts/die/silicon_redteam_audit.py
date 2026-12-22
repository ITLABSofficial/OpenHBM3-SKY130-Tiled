#!/usr/bin/env python3
"""Independent Silicon Red-Team Sign-Off Audit for multi-tile SKY130 DRAM (OpenDB + GDS).
Checks everything standard PnR summaries can silently miss:
  1. Unconnected / floating input pins across all std cells, analog PHY, and DRAM macros
  2. Undriven or multi-driven signal nets (tristate-aware)
  3. Unrouted signal nets & special-net shorts
  4. Non-power/ground macro pin tie-offs (all tiles)
  5. GDS 5 nm manufacturing grid compliance across all routing/via layers
  6. Clipped met3/via3/met4 DRC check on T21c VNWL & VBLP jumper windows
"""
import os
import sys

D = os.path.abspath(sys.argv[1])
BLK = sys.argv[2] if len(sys.argv) > 2 else 'dram_die_2tile'
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, REPO)

import openroad  # noqa: E402
from scripts.die import floorplan  # noqa: E402

print(f'=== SILICON RED-TEAM AUDIT: {D} ({BLK}) ===', flush=True)
t = openroad.Tech()
d = openroad.Design(t)
d.readDb(os.path.join(D, f'{BLK}.odb'))
blk = d.getBlock()

# 1. Pin connectivity & driver audit
floating_inputs = []
unconnected_macro_pins = []
multi_driven = []
undriven_nets = []
unrouted = []

POWER_SIGS = {'POWER', 'GROUND'}
SKIP_PREFIXES = ('FILLER_', 'TAP_', 'DECAP_', 'PHY_EDGE_')

for inst in blk.getInsts():
    mname = inst.getMaster().getName()
    iname = inst.getName()
    if any(iname.startswith(p) for p in SKIP_PREFIXES) or 'fill' in mname.lower() or 'decap' in mname.lower() or 'tap' in mname.lower():
        continue
    is_block = inst.getMaster().isBlock()
    for it in inst.getITerms():
        mt = it.getMTerm()
        if mt.getSigType() in POWER_SIGS:
            if it.getNet() is None:
                unconnected_macro_pins.append((iname, mname, mt.getName(), 'POWER_UNCONN'))
            continue
        iotype = mt.getIoType()
        net = it.getNet()
        if net is None:
            if iotype in ('INPUT', 'INOUT'):
                if is_block:
                    unconnected_macro_pins.append((iname, mname, mt.getName(), iotype))
                else:
                    floating_inputs.append((iname, mname, mt.getName()))
            elif is_block:
                unconnected_macro_pins.append((iname, mname, mt.getName(), iotype))

for net in blk.getNets():
    if net.isSpecial():
        continue
    nname = net.getName()
    if net.getWire() is None and (len(net.getITerms()) + len(net.getBTerms())) > 1:
        unrouted.append(nname)
    drivers = []
    inouts = []
    loads = []
    for bt in net.getBTerms():
        if bt.getSigType() in POWER_SIGS:
            continue
        io = bt.getIoType()
        if io == 'INPUT':
            drivers.append('PORT:' + bt.getName())
        elif io == 'INOUT':
            inouts.append('PORT:' + bt.getName())
        elif io == 'OUTPUT':
            loads.append('PORT:' + bt.getName())
    for it in net.getITerms():
        mt = it.getMTerm()
        if mt.getSigType() in POWER_SIGS:
            continue
        io = mt.getIoType()
        pin_id = f'{it.getInst().getName()}/{mt.getName()}'
        if io == 'OUTPUT':
            drivers.append(pin_id)
        elif io == 'INOUT':
            inouts.append(pin_id)
        elif io == 'INPUT':
            loads.append(pin_id)
    if loads and not drivers and not inouts:
        undriven_nets.append((nname, loads[:3]))
    if len(drivers) > 1:
        # Allow tristate/analog parallel drivers only if explicitly expected
        multi_driven.append((nname, drivers[:4]))

sh = floorplan.special_shorts(blk)

print(f'  floating_stdcell_inputs : {len(floating_inputs)}')
for x in floating_inputs[:5]:
    print('    FLOAT:', x)
print(f'  unconnected_macro_pins  : {len(unconnected_macro_pins)}')
for x in unconnected_macro_pins[:10]:
    print('    MACRO_UNCONN:', x)
print(f'  undriven_signal_nets    : {len(undriven_nets)}')
for x in undriven_nets[:5]:
    print('    UNDRIVEN:', x)
print(f'  multi_driven_nets       : {len(multi_driven)}')
for x in multi_driven[:5]:
    print('    MULTIDRV:', x)
print(f'  unrouted_signal_nets    : {len(unrouted)}')
print(f'  special_net_shorts      : {len(sh)}')

# 2. GDS 5 nm manufacturing grid & jumper DRC check (if GDS exists)
gds_path = os.path.join(D, f'{BLK}.gds')
offgrid_total = 0
jumper_errs = 0
if os.path.exists(gds_path):
    import klayout.db as pya
    ly = pya.Layout()
    ly.read(gds_path)
    top = ly.top_cell()
    u = int(round(1.0 / ly.dbu))  # 1000 for 1 nm dbu
    grid = int(round(0.005 * u))  # 5 nm
    check_layers = [
        ('li1', 67, 20), ('mcon', 67, 44), ('met1', 68, 20), ('via', 68, 44),
        ('met2', 69, 20), ('via2', 69, 44), ('met3', 70, 20), ('via3', 70, 44),
        ('met4', 71, 20), ('via4', 71, 44), ('met5', 72, 20),
    ]
    print('  --- GDS 5 nm Manufacturing Grid Check (top-level routing) ---')
    for lname, ln, dt in check_layers:
        li = ly.find_layer(ln, dt)
        if li is None:
            continue
        og = 0
        # Check top-cell shapes (routed wires, vias, patches)
        for sh_obj in top.shapes(li).each():
            if sh_obj.is_box():
                b = sh_obj.box
                if (b.left % grid) or (b.right % grid) or (b.bottom % grid) or (b.top % grid):
                    og += 1
            elif sh_obj.is_polygon():
                for pt in sh_obj.polygon.each_point_hull():
                    if (pt.x % grid) or (pt.y % grid):
                        og += 1
                        break
            elif sh_obj.is_path():
                for pt in sh_obj.path.each_point():
                    if (pt.x % grid) or (pt.y % grid):
                        og += 1
                        break
        offgrid_total += og
        if og:
            print(f'    OFF-GRID {lname}: {og}')
    print(f'  top_level_offgrid_shapes: {offgrid_total}')

    # T21c VNWL & VBLP jumper windows DRC check
    m3 = ly.layer(70, 20)
    v3 = ly.layer(70, 44)
    m4 = ly.layer(71, 20)
    print('  --- T21c VNWL & VBLP Jumper Local DRC ---')
    for name, x0, x1, y0, y1 in [
        ('VBLP_bot', 3525, 3545, 2725, 2750),
        ('VBLP_top', 3525, 3545, 3162, 3186),
        ('VNWL_bot', 280, 305, 2725, 2750),
        ('VNWL_top', 280, 305, 3162, 3186),
    ]:
        box = pya.Box(int(x0*u), int(y0*u), int(x1*u), int(y1*u))
        r_m3 = pya.Region(top.begin_shapes_rec_touching(m3, box)).merged()
        r_v3 = pya.Region(top.begin_shapes_rec_touching(v3, box)).merged()
        r_m4 = pya.Region(top.begin_shapes_rec_touching(m4, box)).merged()
        errs = (
            r_m3.width_check(300).count(),
            r_m3.space_check(300).count(),
            r_m4.width_check(300).count(),
            r_m4.space_check(300).count(),
            r_v3.width_check(200).count(),
            r_v3.space_check(200).count(),
        )
        jumper_errs += sum(errs)
        print(f'    {name}: m3_w={errs[0]} m3_s={errs[1]} m4_w={errs[2]} m4_s={errs[3]} v3_w={errs[4]} v3_s={errs[5]}')

ok = (
    len(floating_inputs) == 0
    and len(unconnected_macro_pins) == 0
    and len(undriven_nets) == 0
    and len(multi_driven) == 0
    and len(unrouted) == 0
    and len(sh) == 0
    and offgrid_total == 0
    and jumper_errs == 0
)
print('=== SILICON_REDTEAM_AUDIT:', 'PASS' if ok else 'FAIL', '===', flush=True)
sys.exit(0 if ok else 1)
