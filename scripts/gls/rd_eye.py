#!/usr/bin/env python3
"""Read eye of the clock pattern in the timed gate-level simulation, against STA and the host deskew.

The bench's RD_EYE probe (tb/tb_open_hbm3_ch_top.sv) logs, per lane, the phase of the rising and of
the falling DQ edges at the die's pads after the last WCK rise at the die pin, while the die sends
the read-strobe centring pattern (0x55): `[REYE] lane L rise min max n N fall min max n N dlr D` (ps).
At the host a lane's edges come dlr later (wire + per-lane read deskew of scripts/gls/deskew.py);
modulo one UI (a bit time; whole UIs are the host's bitslip) the open part of each lane is the UI
less its two edge spreads, and the read-strobe centring needs one phase open on every lane.
This prints per lane: the edge phases at the pad, the clock pattern's eye, the STA clock-to-out
centre (io_timing JSON) and the simulated one modulo a UI, and the common open window at the host
with the STA deskew and with a deskew from the measured edges (--out writes that deskew file).

  python scripts/gls/rd_eye.py <gl.log> <io_timing_<c>.json> <deskew_<c>.txt> [--out <new deskew>]"""
import json
import re
import sys

args = sys.argv[1:]
out = None
if '--out' in args:
    i = args.index('--out')
    out = args[i + 1]
    del args[i:i + 2]
log, jf, dsk = args
UI = 2500.0
r = re.compile(r'\[REYE\] lane (\d+) rise (\S+) (\S+) n (\d+) fall (\S+) (\S+) n (\d+) dlr (\S+)')
lanes = {}
for ln in open(log, errors='replace'):
    m = r.search(ln)
    if m:
        l = int(m.group(1))
        if int(m.group(4)) == 0 or int(m.group(7)) == 0:
            print('lane %d: no edges in the probe window' % l)
            continue
        lanes[l] = dict(r0=float(m.group(2)), r1=float(m.group(3)), nr=int(m.group(4)),
                        f0=float(m.group(5)), f1=float(m.group(6)), nf=int(m.group(7)), dlr=float(m.group(8)))
c2o = {int(k): v for k, v in json.load(open(jf))['dq_out_per_bit_c2o_ns'].items()}
dsk_l = {}
for ln in open(dsk):
    a = ln.split()
    if len(a) == 3:
        dsk_l[int(a[0])] = (float(a[1]), float(a[2]))


def busy(lane, shift):
    """the UI phases (1 ps grid) where the lane's data may change at the host, for a delay shift"""
    b = set()
    for a0, a1 in ((lane['r0'], lane['r1']), (lane['f0'], lane['f1'])):
        t = a0
        while t <= a1 + 0.5:
            b.add(int(round(t + shift)) % int(UI))
            t += 1.0
    return b


def common(shift_of):
    open_ = set(range(int(UI)))
    for l, d in lanes.items():
        open_ -= busy(d, shift_of(l))
    # longest run of open phases, cyclic
    if not open_:
        return 0, None
    best, start, run, s0 = 0, None, 0, None
    for k in range(2 * int(UI)):
        if (k % int(UI)) in open_:
            if run == 0:
                s0 = k
            run += 1
            if run > best:
                best, start = run, s0
        else:
            run = 0
    best = min(best, int(UI))
    return best, (start + best / 2.0) % UI


def centre(d):
    """centre (mod UI) of the data edges of one lane: rising and falling edges are half a WCK
    period apart for the clock pattern, so both fold onto one UI"""
    rc = (d['r0'] + d['r1']) / 2.0
    fc = (d['f0'] + d['f1']) / 2.0
    # fold the falling edges next to the rising ones (within half a UI)
    while fc - rc > UI / 2:
        fc -= UI
    while fc - rc < -UI / 2:
        fc += UI
    return ((rc + fc) / 2.0) % UI, abs(fc - rc)


if not lanes:
    sys.exit('no lane with edges: is the probe window inside the clock pattern?')
print('lane  rise phase (ps)    fall phase (ps)    eye(ps)  edge ctr  STA c2o ctr  sim-STA   dlr')
cent = {}
for l in sorted(lanes):
    d = lanes[l]
    ec, sep = centre(d)
    cent[l] = ec
    eye = UI - (d['r1'] - d['r0']) - (d['f1'] - d['f0']) - sep
    a, b = c2o.get(l, (0, 0))
    sta = (1000 * (a + b) / 2.0) % UI
    dd = ((ec - sta + UI / 2) % UI) - UI / 2
    print('%3d  %7.1f..%7.1f  %7.1f..%7.1f  %6.0f   %6.0f     %6.0f    %+6.0f  %7.1f' % (
        l, d['r0'], d['r1'], d['f0'], d['f1'], eye, ec, sta, dd, d['dlr']))
w0, p0 = common(lambda l: lanes[l]['dlr'])
print('common open window at the host, STA deskew: %d ps' % w0 + ('' if p0 is None else ' (centre phase %.0f)' % p0))
# deskew from the measured edges: shift each lane's edge centre onto one phase, by less than half
# a UI from the STA deskew (whole UIs stay as they were: the bit / beat training's bitslip)
ref = (cent[0] + lanes[0]['dlr']) % UI
corr = {}
for l, d in lanes.items():
    cur = (cent[l] + d['dlr']) % UI
    corr[l] = ((ref - cur + UI / 2) % UI) - UI / 2
w1, p1 = common(lambda l: lanes[l]['dlr'] + corr[l])
print('common open window at the host, measured deskew: %d ps (corrections %+.0f .. %+.0f ps)' % (
    w1, min(corr.values()), max(corr.values())))
if out:
    # Ensure every lane's read delay stays strictly positive (>= 100 ps, well above +-15 ps wire
    # jitter): a negative Verilog `#(...)` delay wraps as unsigned 64-bit time in vvp (SEAM_AUDIT F34).
    # Adding the same constant offset to all 80 lanes keeps inter-lane alignment identical.
    raw_rd = {l: dsk_l.get(l, (0.0, 0.0))[1] + corr.get(l, 0.0) for l in range(80)}
    shift = max(0.0, 100.0 - min(raw_rd.values()))
    if shift > 0.0:
        print('positive-delay floor shift: +%.1f ps (min rd %.1f -> %.1f ps)' % (
            shift, min(raw_rd.values()), min(raw_rd.values()) + shift))
    with open(out, 'w') as f:
        for l in range(80):
            w, _ = dsk_l.get(l, (0.0, 0.0))
            f.write('%d %.1f %.1f\n' % (l, w, raw_rd[l] + shift))
    print('deskew with the measured read delays: %s' % out)
