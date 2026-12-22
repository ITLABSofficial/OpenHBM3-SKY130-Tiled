#!/usr/bin/env python3
"""How far a GLS without wire delays (SEAM_AUDIT F30) moves each DQ lane's write capture inside its
window: the SDF's INTERCONNECT delays (mean of rise and fall) summed along the data path (DQ pad ->
receiver -> capture flop D) and along the clock path (WCK pad -> receiver -> clock buffers -> capture
flop CK). Without them the data reaches D earlier by Sd and the clock reaches CK earlier by Sc: the
sampling point moves by Sd - Sc towards the hold edge. Compared with half of the lane's write window
(scripts/die/io_timing.py). A static estimate: the flops' setup / hold come from the STA window.
  python scripts/gls/wire_shift.py <die_gl.v> <die_<c>_n.sdf> <io_timing_<c>.json>"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sdf_lib import forward, read_netlist, read_wires, rx_q  # noqa: E402

gl, sdf, io = sys.argv[1:4]
wire = read_wires(sdf)[0]
cells, sinks = read_netlist(gl)
win = {int(k): v[0] + v[1] for k, v in json.load(open(io))['dq_in_per_bit'].items()}
wrx, wq = rx_q(cells, 'wck')
clk = {k[0]: v for k, v in forward(cells, sinks, wq, 40, wire, sum(wire.get((wrx, 'INP'), (0, 0))) / 2).items()
       if k[1] in ('CLK', 'CLK_N')}
print('WCK receiver %s: %d flops reached through buffers / inverters' % (wrx, len(clk)))
print('lane  window  half   data-wires  clock-wires  shift   shift/half')
rows = []
for lane in range(80):
    rx, q = rx_q(cells, 'dq[%d]' % lane)
    if rx is None:
        continue
    caps = {k[0]: v for k, v in forward(cells, sinks, q, 8, wire, sum(wire.get((rx, 'INP'), (0, 0))) / 2).items()
            if k[1] == 'D' and k[0] in clk}
    if not caps:
        print('%4d  no capture flop found' % lane)
        continue
    sh = max(v - clk[f] for f, v in caps.items())
    h = win[lane] / 2
    rows.append((sh / h, lane))
    print('%4d  %6.3f  %5.3f  %10.3f  %11.3f  %6.3f  %6.2f%s' % (lane, win[lane], h, max(caps.values()), min(clk[f] for f in caps),
                                                             sh, sh / h, '  <-- beyond half window' if sh > h else ''))
rows.sort(reverse=True)
print('largest shift / half window:', ', '.join('lane %d %.2f' % (l, r) for r, l in rows[:5]))
