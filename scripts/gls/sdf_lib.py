"""Shared readers for the GLS scripts (sdf_wires.py, wire_shift.py, wr_eye.py): the SDF's INTERCONNECT
entries and the routed netlist's cell instances."""
import re
from collections import defaultdict

_IC = re.compile(r'\(INTERCONNECT\s+(\S+)\s+(\S+)\s+\(([-\d.]*):([-\d.]*):([-\d.]*)\)\s*'
                 r'(?:\(([-\d.]*):([-\d.]*):([-\d.]*)\))?')
OUT_PINS = {'X', 'Y', 'Q', 'Q_N', 'Z', 'GCLK', 'HI', 'LO', 'COUT', 'SUM'}
PASS = re.compile(r'sky130_fd_sc_hd__(buf|clkbuf|inv|clkinv|clkdlybuf4s\d+|dlygate4sd\d|dlymetal6s\ds|dlclkp)_\d+$')
FLOP = re.compile(r'sky130_fd_sc_hd__(df\w+|edf\w+|sdf\w+)_\d+$')


def read_wires(sdf, min_ps=0.0):
    """{(instance, pin): (rise, fall)} from the typical field of each INTERCONNECT entry (ns), for
    sinks that are instance pins. A pin with several sources (a three-state net: the DQ receiver's
    input sees the pad and its own driver) takes the source that is a top-level port if there is
    one (the host's data), else the largest delay. Returns (wires, n_entries, n_multi)."""
    src = defaultdict(list)
    n = 0
    for ln in open(sdf):
        if 'INTERCONNECT' not in ln:
            continue
        m = _IC.search(ln)
        if not m or '/' not in m.group(2):
            continue
        r = float(m.group(4) or 0.0)
        f = float(m.group(7) or m.group(4) or 0.0)
        n += 1
        src[tuple(m.group(2).rsplit('/', 1))].append((m.group(1), r, f))
    wires = {}
    multi = 0
    for k, v in src.items():
        if len(v) > 1:
            multi += 1
            ports = [x for x in v if '/' not in x[0]]
            s = ports[0] if ports else max(v, key=lambda x: max(x[1], x[2]))
        else:
            s = v[0]
        if max(s[1], s[2]) * 1000.0 >= min_ps:
            wires[k] = (s[1], s[2])
    return wires, n, multi


def read_netlist(gl):
    """cells {name: (cell, {pin: net}, escaped)} and sinks {net: [(name, pin)]} (input pins)"""
    src = open(gl).read()
    cells, sinks = {}, defaultdict(list)
    for m in re.finditer(r'^\s*(\w+)\s+(\\?\S+)\s*\((.*?)\);', src, re.M | re.S):
        cell, raw = m.group(1), m.group(2)
        if cell in ('module', 'input', 'output', 'wire', 'inout', 'assign', 'reg'):
            continue
        name = raw.lstrip('\\').strip()
        pins = {p: n.strip() for p, n in re.findall(r'\.(\w+)\s*\(\s*(.*?)\s*\)(?=\s*[,)]|\s*$)', m.group(3), re.S)}
        cells[name] = (cell, pins, raw.startswith('\\'))
        for p, n in pins.items():
            if p not in OUT_PINS:
                sinks[n].append((name, p))
    return cells, sinks


def rx_q(cells, port):
    """(instance, output net) of the CT_RX receiver whose INP is the top-level port"""
    for name, (cell, pins, _) in cells.items():
        if cell == 'ct_rx' and pins.get('INP') == port:
            return name, pins['Q']
    return None, None


def forward(cells, sinks, net0, depth, wires=None, w0=0.0):
    """flop pins reached from net0 through buffers / inverters / clock gates: {(flop, pin): wire sum}"""
    res, todo, seen = {}, [(net0, w0, 0)], set()
    while todo:
        net, w, d = todo.pop()
        for inst, pin in sinks.get(net, ()):
            cell, pins, _ = cells[inst]
            ww = w + (sum(wires.get((inst, pin), (0.0, 0.0))) / 2 if wires else 0.0)
            if FLOP.match(cell):
                res[(inst, pin)] = max(res.get((inst, pin), 0.0), ww)
            elif PASS.match(cell) and d < depth and inst not in seen:
                seen.add(inst)
                todo += [(n, ww, d + 1) for p, n in pins.items() if p in OUT_PINS]
    return res
