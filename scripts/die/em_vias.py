#!/usr/bin/env python3
"""Electromigration check of a supply net from PDNSim's element file and the routed DEF.

PDNSim writes one line per element (node0 layer, x, y, node1 layer, x, y, current); a via array is
one or a few elements, so its current per cut is unknown from that file alone. Here the via
arrays of the net come from the DEF (the generated arrays of the VIAS section with their ROWCOL,
and the single-cut vias that floorplan.power_hook places side by side, grouped into arrays by
adjacency); the currents of all via elements inside an array are summed and divided by its cuts.
A wire element is compared with the widest special-wire rectangle of the net on its layer that
contains it. Limits: SKY130 average DC at Tj = 90 C (tech LEF).

  python scripts/die/em_vias.py <dram_die.def> <net> <em file>
"""
import collections
import re
import sys

LIM = dict(met1=2.8, met2=2.8, met3=6.8, met4=6.8, met5=10.17, mcon=0.36, via=0.29, via2=0.48, via3=0.48, via4=2.49)
ORDER = ['li1', 'met1', 'met2', 'met3', 'met4', 'met5']
CUT = {('li1', 'met1'): 'mcon', ('met1', 'met2'): 'via', ('met2', 'met3'): 'via2', ('met3', 'met4'): 'via3',
       ('met4', 'met5'): 'via4'}


def parse_def(path, net):
    dbu = 1000
    vias = {}           # name -> (cut layer, ncut, half width, half height) dbu
    wires = collections.defaultdict(list)
    placed = []         # (cut layer, x, y, ncut, hw, hh)
    sect, cur, vname = None, None, None
    fixed = {'M1M2_PR': ('via', 1), 'M2M3_PR': ('via2', 1), 'M3M4_PR': ('via3', 1), 'M4M5_PR': ('via4', 1),
             'L1M1_PR': ('mcon', 1)}
    buf = ''
    with open(path) as f:
        for ln in f:
            if ln.startswith('UNITS DISTANCE MICRONS'):
                dbu = int(ln.split()[3])
            if ln.startswith('VIAS'):
                sect = 'vias'; continue
            if ln.startswith('END VIAS'):
                sect = None; continue
            if ln.startswith('SPECIALNETS'):
                sect = 'sn'; continue
            if ln.startswith('END SPECIALNETS'):
                break
            if sect == 'vias':
                buf += ' ' + ln.strip()
                if ln.strip().endswith(';'):
                    m = re.match(r'\s*-\s*(\S+)', buf)
                    if m:
                        nm = m.group(1)
                        rc = re.search(r'\+ ROWCOL (\d+) (\d+)', buf)
                        cs = re.search(r'\+ CUTSIZE (\d+) (\d+)', buf)
                        ly = re.search(r'\+ LAYERS \S+ (\S+) \S+', buf)
                        if rc and ly:
                            ncut = int(rc.group(1)) * int(rc.group(2))
                            vias[nm] = (ly.group(1), ncut)
                    buf = ''
            elif sect == 'sn':
                s = ln.strip()
                if s.startswith('- '):
                    cur = s.split()[1]
                if cur != net:
                    continue
                for m in re.finditer(r'(?:ROUTED|NEW)\s+(met\d)\s+(\d+)\s*(?:\+\s*SHAPE\s+\w+\s*)?\(\s*(-?\d+)\s+(-?\d+)\s*(?:-?\d+)?\s*\)\s*\(\s*(-?\d+|\*)\s+(-?\d+|\*)\s*(?:-?\d+)?\s*\)', s):
                    ly, w = m.group(1), int(m.group(2))
                    x0, y0 = int(m.group(3)), int(m.group(4))
                    x1 = x0 if m.group(5) == '*' else int(m.group(5))
                    y1 = y0 if m.group(6) == '*' else int(m.group(6))
                    if w > 0:
                        hw = w // 2
                        if y0 == y1:
                            wires[ly].append((min(x0, x1), y0 - hw, max(x0, x1), y0 + hw))
                        else:
                            wires[ly].append((x0 - hw, min(y0, y1), x0 + hw, max(y0, y1)))
                for m in re.finditer(r'(?:ROUTED|NEW)\s+(met\d)\s+0\s*(?:\+\s*SHAPE\s+\w+\s*)?\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*(\S+)', s):
                    nm = m.group(4)
                    x, y = int(m.group(2)), int(m.group(3))
                    if nm in vias:
                        placed.append((vias[nm][0], x, y, vias[nm][1]))
                    elif nm in fixed:
                        placed.append((fixed[nm][0], x, y, 1))
    return dbu, wires, placed


def arrays(placed, dbu):
    """group single cuts into arrays (neighbours within 2 um), generated arrays stay as they are"""
    out = []
    by = collections.defaultdict(list)
    for c, x, y, n in placed:
        if n > 1:
            out.append([c, x, y, x, y, n])
        else:
            by[c].append((x, y))
    for c, pts in by.items():
        grid = collections.defaultdict(list)
        cell = 2 * dbu
        for i, (x, y) in enumerate(pts):
            grid[(x // cell, y // cell)].append(i)
        seen = [False] * len(pts)
        for i in range(len(pts)):
            if seen[i]:
                continue
            stack, members = [i], []
            seen[i] = True
            while stack:
                k = stack.pop()
                members.append(k)
                x, y = pts[k]
                gx, gy = x // cell, y // cell
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for j in grid.get((gx + dx, gy + dy), ()):
                            if not seen[j] and abs(pts[j][0] - x) <= cell and abs(pts[j][1] - y) <= cell:
                                seen[j] = True
                                stack.append(j)
            xs = [pts[k][0] for k in members]
            ys = [pts[k][1] for k in members]
            out.append([c, min(xs), min(ys), max(xs), max(ys), len(members)])
    return out


def main():
    dpath, net, em = sys.argv[1:4]
    dbu, wires, placed = parse_def(dpath, net)
    arr = arrays(placed, dbu)
    acc = [0.0] * len(arr)
    idx = collections.defaultdict(list)
    for i, (c, x0, y0, x1, y1, n) in enumerate(arr):
        idx[c].append(i)
    worst_w, n_w, over_w = (0.0, ''), 0, 0
    unmatched = 0
    # a via element with no drawn array around it is checked as a single cut (the worst case)
    worst_u, over_u = (0.0, ''), 0
    for k, ln in enumerate(open(em)):
        if k == 0:
            continue
        f = ln.strip().split(',')
        l0, x0, y0, l1, x1, y1, cur = f[0], float(f[1]), float(f[2]), f[3], float(f[4]), float(f[5]), abs(float(f[6])) * 1e3
        if l0 != l1:
            c = CUT.get(tuple(sorted((l0, l1), key=ORDER.index)))
            tol = int(1.5 * dbu)
            # PDNSim puts a via element between a node of each layer; the two nodes can be a few um
            # apart (a stub end at the block edge and the ring node above it): either may sit on the array
            hit = []
            for qx, qy in ((x0, y0), (x1, y1)):
                px, py = int(round(qx * dbu)), int(round(qy * dbu))
                hit = [i for i in idx.get(c, ()) if arr[i][1] - tol <= px <= arr[i][3] + tol and arr[i][2] - tol <= py <= arr[i][4] + tol]
                if hit:
                    break
            if hit:
                best = max(hit, key=lambda i: arr[i][5])
                acc[best] += cur
            else:
                unmatched += 1
                if c in LIM:
                    r = cur / LIM[c]
                    over_u += r > 1
                    if r > worst_u[0]:
                        worst_u = (r, '%s %.3f mA at (%.1f, %.1f)' % (c, cur, x0, y0))
        else:
            mx, my = int((x0 + x1) / 2 * dbu), int((y0 + y1) / 2 * dbu)
            w = max([min(b[2] - b[0], b[3] - b[1]) for b in wires.get(l0, ()) if b[0] <= mx <= b[2] and b[1] <= my <= b[3]] or [0])
            if not w:
                continue            # a standard-cell rail or a pin: not a special wire of the drawn grid
            r = cur / (w / dbu * LIM[l0])
            n_w += 1
            over_w += r > 1
            if r > worst_w[0]:
                worst_w = (r, '%s %.2f mA in %.2f um at (%.0f, %.0f)' % (l0, cur, w / dbu, x0, y0))
    worst_v, over_v = (0.0, ''), 0
    for i, (c, x0, y0, x1, y1, n) in enumerate(arr):
        if acc[i] == 0:
            continue
        r = acc[i] / n / LIM[c]
        over_v += r > 1
        if r > worst_v[0]:
            worst_v = (r, '%s array of %d cuts, %.2f mA (%.3f mA per cut) at (%.0f, %.0f)' % (c, n, acc[i], acc[i] / n, x0 / dbu, y0 / dbu))
    print('%s: wires %d (over the limit %d), worst %.3f x limit: %s' % (net, n_w, over_w, worst_w[0], worst_w[1]))
    print('%s: via arrays %d carrying current (over %d), worst %.3f x limit: %s; via elements not in a drawn array: %d'
          % (net, sum(1 for a in acc if a), over_v, worst_v[0], worst_v[1], unmatched))
    if unmatched:
        print('%s: via elements not in a drawn array, each taken as one cut: over the limit %d, worst %.3f x limit: %s'
              % (net, over_u, worst_u[0], worst_u[1] or '-'))


if __name__ == '__main__':
    main()
