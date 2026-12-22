#!/usr/bin/env python3
"""Per-lane host deskew for the timed gate-level simulation, from the per-bit pad timing of one
corner (scripts/die/io_timing.py JSON): write (host -> die) delay D = (setup - hold) / 2, the middle
of the die's capture window of that bit; read (die -> host) delay = latest lane's clock-to-out centre
minus this lane's, so that every lane reaches the host at the same phase (whole UIs are the host's
bitslip). Lines: lane, write ps, read ps.
  python scripts/gls/deskew.py <io_timing_<corner>.json> <out.txt>"""
import json
import sys

j = json.load(open(sys.argv[1]))
w = {int(k): (v[0] - v[1]) / 2 for k, v in j['dq_in_per_bit'].items()}
c = {int(k): (v[0] + v[1]) / 2 for k, v in j['dq_out_per_bit_c2o_ns'].items()}
cm = max(c.values())
with open(sys.argv[2], 'w') as f:
    for l in range(80):
        f.write('%d %.1f %.1f\n' % (l, 1000 * w.get(l, 0.0), 1000 * (cm - c.get(l, cm))))
print('deskew: write %.2f .. %.2f ns, read %.2f .. %.2f ns' % (min(w.values()), max(w.values()), 0.0, cm - min(c.values())))
