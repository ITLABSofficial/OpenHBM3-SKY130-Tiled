#!/usr/bin/env python3
"""1D model of the VDDQ supply of the die block: the VDDQ ring (metal 4 + metal 5 in parallel, of
width W_RING) as a resistive loop around the block, the VDDQ pads as ideal sources, every output
stage (sst_out: 80 DQ lanes, dclk_o, locked_o) a current sink at its pad's position, plus the
stub from the ring to the stage (R_STUB). Used to choose the VDDQ pad positions; the routed
result is checked with PDNSim (scripts/die/ir_pads.py).

  python scripts/die/vddq_ring_model.py [pins.txt] [I_mA=2.5] [W_RING=6]
"""
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'die'))
import floorplan as fpl  # noqa: E402

RS = dict(met4=0.047, met5=0.0285)       # ohm / square (SKY130 typical)
# (metal 3 0.047, metal 4 0.047, metal 5 0.0285: sky130A tech LEF)
R_STUB = 0.5                             # ohm: ring -> stage (metal-3 stub, vias); from PDNSim fit
VDDQ = 0.4


def ring_r_per_um(w, layer):
    """the ring has one layer per direction (OpenROAD add_pdn_ring -layers {met5 met4}): metal 5
    on the north / south edges, metal 4 on the east / west edges"""
    return RS[layer] / w


def model(pins, i_ma, w, src_kinds=('vddq',), v0=VDDQ):
    W, H = fpl.BLK_W, fpl.BLK_H
    P = 2 * (W + H)

    def s_of(e, a):     # perimeter coordinate, clockwise from the SW corner along W, N, E, S
        return dict(W=a, N=H + a, E=H + W + (H - a), S=2 * H + W + (W - a))[e]
    src, snk = [], []
    for nm, kind, e, a in pins:
        if kind in src_kinds:
            src.append(s_of(e, a))
        elif kind == 'sig' and (nm.startswith('dq') or nm in ('dclk_o', 'locked_o')):
            snk.append((s_of(e, a), nm))
    def r_seg(a, b):
        """resistance of the loop from perimeter coordinate a to b (b > a, may wrap)"""
        r, x = 0.0, a
        bounds = [(0, H, 'met4'), (H, H + W, 'met5'), (H + W, 2 * H + W, 'met4'), (2 * H + W, P, 'met5')]
        while x < b - 1e-9:
            xm = x % P
            for lo, hi, ly in bounds:
                if lo <= xm < hi:
                    step = min(hi - xm, b - x)
                    r += step * ring_r_per_um(w, ly)
                    x += step
                    break
        return r
    # nodes: every source and sink position on the loop; between neighbours a ring segment
    pts = sorted(set([s for s in src] + [s for s, _ in snk]))
    idx = {s: k for k, s in enumerate(pts)}
    n = len(pts)
    import numpy as np
    G = np.zeros((n, n))
    I = np.zeros(n)
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        L = (b - a) % P or P
        g = 1.0 / r_seg(a, a + L)
        G[k, k] += g; G[(k + 1) % n, (k + 1) % n] += g
        G[k, (k + 1) % n] -= g; G[(k + 1) % n, k] -= g
    for s, _ in snk:
        I[idx[s]] -= i_ma * 1e-3
    fixed = [idx[s] for s in src]
    free = [k for k in range(n) if k not in fixed]
    V = np.full(n, v0)
    Gf = G[np.ix_(free, free)]
    rhs = I[free] - G[np.ix_(free, fixed)] @ V[fixed]
    V[free] = np.linalg.solve(Gf, rhs)
    res = sorted(((v0 - V[idx[s]] + i_ma * 1e-3 * R_STUB, nm) for s, nm in snk), reverse=True)
    return res


def main():
    pins = fpl.pads() if len(sys.argv) < 2 or sys.argv[1] == '-' else [
        (f[0], f[1], f[2], float(f[3]) - fpl.OFF) for f in (ln.split() for ln in open(sys.argv[1])) if len(f) == 4]
    i_ma = float(sys.argv[2]) if len(sys.argv) > 2 else 2.5
    w = float(sys.argv[3]) if len(sys.argv) > 3 else 6.0
    res = model(pins, i_ma, w)
    print('VDDQ pads %d, stages %d, %.2f mA each, ring %.0f um (met5 %.2f / met4 %.2f ohm/mm)' % (
        sum(1 for p in pins if p[1] == 'vddq'), len(res), i_ma, w, ring_r_per_um(w, 'met5') * 1000, ring_r_per_um(w, 'met4') * 1000))
    print('worst drops (mV):', ', '.join('%s %.0f' % (nm, d * 1000) for d, nm in res[:8]))
    print('worst %.1f mV (%.1f %%), > 5 %%: %d stages, > 10 %%: %d' % (
        res[0][0] * 1000, 100 * res[0][0] / VDDQ, sum(1 for d, _ in res if d > 0.02), sum(1 for d, _ in res if d > 0.04)))


if __name__ == '__main__':
    main()
