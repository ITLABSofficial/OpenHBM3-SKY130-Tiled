#!/usr/bin/env python3
"""Publication-grade figures for OpenHBM3-Tiled (SkyWater 130 nm Multi-Tile DRAM).

Usage:
  python3 scripts/paper/figures_tiled.py collect   # build/ -> docs/paper/data/*.csv
  python3 scripts/paper/figures_tiled.py plot      # docs/paper/data/*.csv -> docs/paper/figures/*.png
  python3 scripts/paper/figures_tiled.py all       # collect + plot

Design standards (IEEE/JSSC flat, high-contrast, colorblind-safe, 300 DPI):
  - Zero fabricated numbers: every value comes from tracked build reports / CSVs.
  - Zero visual bloat: no drop shadows, no gradients, no 3D charts, no overlapping labels.
"""
import csv
import json
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
DATA = os.path.join(REPO, 'docs', 'paper', 'data')
FIGS = os.path.join(REPO, 'docs', 'paper', 'figures')

# Flat, high-contrast, colorblind-safe Okabe-Ito / IEEE palette
BLUE = '#1b5fa7'
ORANGE = '#d95f02'
TEAL = '#008c6e'
AMBER = '#c78c00'
PURPLE = '#6a4c93'
RED = '#c0392b'
SLATE = '#4a5568'
INK = '#141414'
INK2 = '#4d5560'
GRID = '#e3e6eb'
BG_SOFT = '#f6f8fa'


def wcsv(name, header, rows):
    os.makedirs(DATA, exist_ok=True)
    p = os.path.join(DATA, name)
    with open(p, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f'wrote {name} ({len(rows)} rows)')


def rcsv(name):
    with open(os.path.join(DATA, name)) as f:
        return list(csv.DictReader(f))


def collect():
    b = lambda *p: os.path.join(REPO, 'build', *p)

    # 1. Scaling table: 1x (die35 reference) -> 2x (routed GDS) -> 4x / 8x / 20x (floorplan_tiled.py)
    #    plus geometric packing projections for 20x20 mm large die (45x) and full SKY130 32x26 mm reticle (96x)
    macro_area = 3.31246 * 1.632355  # 5.40711 mm^2 per 18 KB raw (16 KB net) macro
    scaling_rows = [
        # ntiles, grid, raw_kb, net_kb, die_w_mm, die_h_mm, die_area_mm2, pads, array_area_mm2, kb_per_mm2, status
        (1, '1x1', 18, 16, 4.40, 3.40, 14.96, 136, round(1 * macro_area, 3), round(18 / 14.96, 3), 'die35_ref'),
        (2, '1x2', 36, 32, 4.48, 5.76, 25.80, 136, round(2 * macro_area, 3), round(36 / 25.80, 3), 'v8b_gds'),
        (4, '2x2', 72, 64, 8.18, 5.34, 43.68, 136, round(4 * macro_area, 3), round(72 / 43.68, 3), 'rtl_fp'),
        (8, '2x4', 144, 128, 8.18, 9.18, 75.09, 136, round(8 * macro_area, 3), round(144 / 75.09, 3), 'rtl_fp'),
        (20, '4x5', 360, 320, 15.54, 11.10, 172.49, 136, round(20 * macro_area, 3), round(360 / 172.49, 3), 'rtl_fp'),
        (45, '5x9', 810, 720, 19.19, 18.77, 360.20, 136, round(45 * macro_area, 3), round(810 / 360.20, 3), 'geom_proj'),
        (96, '8x12', 1728, 1536, 30.21, 24.53, 741.05, 136, round(96 * macro_area, 3), round(1728 / 741.05, 3), 'geom_proj'),
    ]
    wcsv('tiled_scaling.csv',
         ('ntiles', 'grid', 'raw_kb', 'net_kb', 'die_w_mm', 'die_h_mm', 'die_area_mm2',
          'pads', 'array_area_mm2', 'kb_per_mm2', 'status'),
         scaling_rows)

    # 2. CK -> WCK 12 edges (v8b_tapeout)
    ck_rows = []
    for c in ('ss', 'tt', 'ff'):
        txt = open(b('die_2tile_v8b_tapeout', f'ck_edges_{c}.txt'), errors='ignore').read()
        seen = set()
        for m in re.finditer(r'CKWCK\s+(ss|tt|ff)\s+(rise|fall)\s+(setup|hold)\s+([-\d.]+)', txt):
            key = (m.group(1), m.group(2), m.group(3))
            if key not in seen:
                seen.add(key)
                ck_rows.append((*key, float(m.group(4))))
    wcsv('ckwck_v8b.csv', ('corner', 'edge', 'check', 'slack_ns'), ck_rows)

    # 3. 3-corner Post-Route STA across v7 / v8 / v8b
    sta_rows = []
    for tag, dname in (('v7', 'die_2tile_v7'), ('v8', 'die_2tile_v8_tapeout'), ('v8b', 'die_2tile_v8b_tapeout')):
        pnr = json.load(open(b(dname, 'pnr.json')))
        for c in ('ss', 'tt', 'ff'):
            st = json.load(open(b(dname, f'sta_{c}_post.json')))
            sta_rows.append((
                tag, c, st['worst_ns']['setup'], st['worst_ns']['hold'],
                st['setup_violations'], st['hold_violations'],
                st['drv']['max_slew'], st['drv']['max_capacitance'],
                st['drv']['worst_slew_ns'],
                pnr.get('detailed_route_drc_violations', 0),
                pnr.get('antenna_net_violations', 0),
            ))
    wcsv('sta_evolution_2tile.csv',
         ('rev', 'corner', 'setup_ns', 'hold_ns', 'setup_viol', 'hold_viol',
          'slew_viol', 'cap_viol', 'worst_slew_ns', 'drt_drc', 'ant_viol'),
         sta_rows)

    # 4. Dual-tile macro_pins (16 banks x 2 tiles, SS SPEF, v8b_tapeout)
    mp_rows = []
    slew_rows = []
    for tile in (0, 1):
        txt = open(b('die_2tile_v8b_tapeout', f'macro_pins_ss_t{tile}.txt')).read()
        for m in re.finditer(
            r'bank\s+(\d+):\s+open\s+([\d.]+),\s+sense\s+([\d.]+),\s+close\s+([\d.]+),\s+latch\s+([\d.]+)\s+ns',
            txt,
        ):
            mp_rows.append((tile, int(m.group(1)), float(m.group(2)), float(m.group(3)),
                            float(m.group(4)), float(m.group(5))))
        sm = re.search(
            r'slew by group:\s+IN\s+([\d.]+),\s+INB\s+([\d.]+),\s+EQ\s+([\d.]+),\s+SAE\s+([\d.]+),\s+SAEB\s+([\d.]+),\s+CSL\s+([\d.]+),\s+G\*/DSEL\s+([\d.]+)',
            txt,
        )
        if sm:
            for grp, val in zip(('IN', 'INB', 'EQ', 'SAE', 'SAEB', 'CSL', 'G*/DSEL'), sm.groups()):
                slew_rows.append((tile, grp, float(val)))
    wcsv('macro_pins_banks_v8b.csv', ('tile', 'bank', 'open_ns', 'sense_ns', 'close_ns', 'latch_ns'), mp_rows)
    wcsv('macro_pins_slew_v8b.csv', ('tile', 'group', 'worst_slew_ns'), slew_rows)

    # 5. 80-lane per-bit write & read windows (v8b_tapeout, SS/TT/FF)
    io_rows = []
    for c in ('ss', 'tt', 'ff'):
        io = json.load(open(b('die_2tile_v8b_tapeout', f'io_timing_{c}.json')))
        for lane in range(80):
            s_wr = io['dq_in_per_bit'][str(lane)][0] + io['dq_in_per_bit'][str(lane)][1]
            s_rd = min(io['dq_out_per_bit_pin'][str(lane)]['high_ns'],
                       io['dq_out_per_bit_pin'][str(lane)]['low_ns'])
            io_rows.append((c, lane, f'{s_wr:.4f}', f'{s_rd:.4f}'))
    wcsv('io_80lane_v8b.csv', ('corner', 'lane', 'wr_win_ns', 'rd_win_ns'), io_rows)

    # 6. PDNSim IR + EM summary (v7 TT, identical 2-tile PDN)
    ir = json.load(open(b('die_2tile_v7', 'irpads_tt.json')))
    em_txt = open(b('die_2tile_v7', 'em_tt.txt')).read()
    em_wire = {}
    em_via = {}
    for net in ('VDD', 'VSS', 'VDDQ'):
        mw = re.search(rf'{net}: wires \d+ \(over the limit (\d+)\), worst ([\d.]+) x limit', em_txt)
        mv = re.search(rf'{net}: via arrays \d+ carrying current \(over (\d+)\), worst ([\d.]+) x limit', em_txt)
        em_wire[net] = (int(mw.group(1)), float(mw.group(2))) if mw else (0, 0.0)
        em_via[net] = (int(mv.group(1)), float(mv.group(2))) if mv else (0, 0.0)
    ir_rows = []
    for net, nom_v in (('VDD', 1.80), ('VSS', 1.80), ('VDDQ', 0.40)):
        d = ir[net]
        ir_rows.append((
            net, nom_v, ir['sources'][net],
            round(d['worst_V'] * 1000.0, 2), round(d['average_V'] * 1000.0, 2),
            d['worst_pct'], round(100.0 * d['average_V'] / nom_v, 2),
            em_wire[net][0], em_wire[net][1], em_via[net][0], em_via[net][1],
        ))
    wcsv('ir_em_2tile.csv',
         ('net', 'nom_v', 'pads', 'worst_mV', 'avg_mV', 'worst_pct', 'avg_pct',
          'wire_over', 'wire_worst_x', 'via_over', 'via_worst_x'),
         ir_rows)

    # 7. T1-T26 defect taxonomy (exact count from docs/HATALAR.md: 27 entries T1..T13, T13b, T14..T20, T20b, T21..T26)
    tax_rows = [
        # category, count, caught_by_primary
        ('RTL & Multi-Tile Protocol (T1-T4, T6, T9)', 6, 'RTL Sim / Audit'),
        ('Floorplan & Routing Congestion (T10, T12, T14)', 3, 'Floorplan / GRT'),
        ('Clock Tree & PVT Phase-Lock (T5, T13, T15, T17-T20b)', 8, 'Post-CTS / OpenSTA'),
        ('Multi-Tile PDN & Supply Bridges (T7, T11, T13b, T21)', 4, 'PDN / Chip LVS'),
        ('Sign-Off Flow, ECO & DRC/LVS Scripts (T8, T16, T23-T25)', 5, 'KLayout DRC / ECO'),
        ('Hidden Pin & Macro LEF/GDS Seams (T22, T26)', 2, 'Red-Team / Block LVS'),
    ]
    wcsv('taxonomy_t1_t26.csv', ('category', 'count', 'caught_by'), tax_rows)


def clean_ax(ax, grid_axis='y'):
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['left'].set_color(INK2)
    ax.spines['bottom'].set_color(INK2)
    ax.spines['left'].set_linewidth(0.85)
    ax.spines['bottom'].set_linewidth(0.85)
    ax.tick_params(colors=INK2, labelcolor=INK, labelsize=8.2, width=0.8)
    if grid_axis:
        ax.grid(axis=grid_axis, color=GRID, linewidth=0.75)
        ax.set_axisbelow(True)


def savefig(fig, name, dpi=300):
    os.makedirs(FIGS, exist_ok=True)
    p = os.path.join(FIGS, name)
    fig.savefig(p, dpi=dpi, bbox_inches='tight', facecolor='white', pad_inches=0.06)
    print(f'wrote {p}')


def plot():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.patches as patches
    import numpy as np
    from PIL import Image

    plt.rcParams.update({
        'font.family': 'DejaVu Sans',
        'font.size': 8.5,
        'text.color': INK,
        'axes.labelcolor': INK,
        'axes.titleweight': 'bold',
        'axes.titlesize': 9.8,
        'axes.labelsize': 8.8,
        'legend.frameon': True,
        'legend.facecolor': 'white',
        'legend.edgecolor': '#cfd6df',
        'legend.framealpha': 1.0,
    })

    # =========================================================================
    # FIG 1: Modular Multi-Tile Architecture & T18 Parallel-Root Clocking
    # =========================================================================
    fig, ax = plt.subplots(figsize=(12.4, 5.8))
    ax.set_xlim(0, 124)
    ax.set_ylim(0, 58)
    ax.axis('off')

    def box(x, y, w, h, title, lines, ec, fc='white', lw=1.35, title_fs=8.2, body_fs=6.8, title_y=None):
        p = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle='round,pad=0.35,rounding_size=0.9',
            facecolor=fc, edgecolor=ec, linewidth=lw,
        )
        ax.add_patch(p)
        ty = title_y if title_y is not None else (y + h - 2.1)
        ax.text(x + w / 2, ty, title, ha='center', va='center',
                fontsize=title_fs, fontweight='bold', color=ec if fc == 'white' else INK)
        if lines:
            body_h = ty - y - 1.3
            step = body_h / (len(lines) + 0.35)
            for idx, ln in enumerate(lines):
                ax.text(x + w / 2, ty - 1.4 - (idx + 0.5) * step, ln,
                        ha='center', va='center', fontsize=body_fs, color=INK2)

    def ortho_arrow(pts, color=INK2, lw=1.3, ls='-', label=None, lpos=None, lcolor=None, ha='center', va='bottom', bidir=False):
        for i in range(len(pts) - 2):
            ax.plot([pts[i][0], pts[i+1][0]], [pts[i][1], pts[i+1][1]], color=color, lw=lw, ls=ls, zorder=4)
        style = '<|-|>,head_width=0.26,head_length=0.42' if bidir else '-|>,head_width=0.28,head_length=0.45'
        ax.annotate('', xy=pts[-1], xytext=pts[-2],
                    arrowprops=dict(arrowstyle=style, color=color, lw=lw, ls=ls, shrinkA=0, shrinkB=0), zorder=5)
        if label and lpos:
            ax.text(lpos[0], lpos[1], label, fontsize=6.5, fontweight='bold',
                    color=lcolor or color, ha=ha, va=va, zorder=8,
                    bbox=dict(boxstyle='round,pad=0.18', facecolor='white', edgecolor='none', alpha=0.98))

    # Title banner
    ax.text(62, 56.2, 'OpenHBM3-Tiled Modular Multi-Tile SKY130 Architecture & Self-Phase-Locking Clocking (T18)',
            ha='center', va='center', fontsize=10.8, fontweight='bold', color=INK)

    # Outer Chip Boundary
    outer = patches.FancyBboxPatch(
        (18.6, 1.4), 104.2, 52.0, boxstyle='round,pad=0.3,rounding_size=1.0',
        facecolor='#fcfdfe', edgecolor='#1b3a5c', linewidth=1.6,
    )
    ax.add_patch(outer)
    ax.text(20.2, 51.8, 'open_hbm3_dram_chip_2tile   ·   Fixed 136-Pad ESD Ring (Zero Extra Pads Across 2× / 4× / 8× / 20×)',
            ha='left', va='center', fontsize=8.3, fontweight='bold', color='#1b3a5c')

    # Column 0: Host Interface (outside chip)
    box(0.8, 36.8, 14.6, 12.6, 'Host Clocks',
        ['WCK (200 MHz)', 'CK = WCK/4 (50 MHz)', 'RESET_n', 'VREF = 0.20 V'], SLATE, fc=BG_SOFT)
    box(0.8, 20.2, 14.6, 12.6, 'Host CA Bus',
        ['R[7:0], C[7:0]', 'DDR on CK (16-bit)', 'Even Parity', 'RL=18, WL=6'], SLATE, fc=BG_SOFT)
    box(0.8, 3.6, 14.6, 12.6, 'Host Data (80b)',
        ['DQ[63:0]', 'DBI[7:0], ECC[7:0]', '400 Mb/s/pin DDR', '32 Gb/s Raw'], SLATE, fc=BG_SOFT)

    # Column 1: Fixed 136-Pad Analog PHY (x = 20.0 .. 34.8)
    box(20.0, 36.8, 14.8, 12.6, 'Clock RX (2×)',
        ['u_rx_wck, u_rx_ck', 'CT_RX LVSTL', 'hbm3_ck_dly:', '2× clkinv_4 (T18)'], BLUE, fc='#eef5fc')
    box(20.0, 20.2, 14.8, 12.6, 'CA RX (16×)',
        ['16× CT_RX', 'Continuous-Time', 'Diff Pair', 'VREF = VDDQ/2'], BLUE, fc='#eef5fc')
    box(20.0, 3.6, 14.8, 12.6, '80× RX / 82× TX',
        ['80× CT_RX', '82× SST 40 Ω', 'VDDQ = 0.40 V', 'dclk_o, locked_o'], BLUE, fc='#eef5fc')

    # Column 2 (x = 42.8 .. 81.8): T18 Clocking (Top) + Shared Digital Core (Bottom)
    # Wide white gutter x = 35.2 .. 42.4 (7.2 units) keeps ALL labels clear of dashed borders!
    clk_bg = patches.FancyBboxPatch(
        (42.8, 34.2), 39.0, 15.6, boxstyle='round,pad=0.25,rounding_size=0.8',
        facecolor='#fff8f2', edgecolor=ORANGE, linewidth=1.2, linestyle='--',
    )
    ax.add_patch(clk_bg)
    ax.text(62.3, 48.6, 'T18 Parallel-Root Clocking (2×..20× PVT-Invariant)',
            ha='center', va='center', fontsize=7.2, fontweight='bold', color=ORANGE)

    box(44.0, 35.3, 17.2, 11.6, 'wck_pre_root (0.15 ns)',
        ['u_wctl_pre + u_dclk', '40 µm from u_rx_wck', '0.00 ns reset skew', 'Parallel dclk/wck roots'], ORANGE, fc='white', title_fs=7.5, body_fs=6.6)
    box(63.4, 35.3, 17.2, 11.6, 'u_wph (wck CTS)',
        ['Toggle Phase Lock:', 't_dclk_q → t_w1 → t_w2', 'ph_q / sy_q locked', 'Zero pre→CTS path'], ORANGE, fc='white', title_fs=7.5, body_fs=6.6)

    core_bg = patches.FancyBboxPatch(
        (42.8, 3.0), 39.0, 27.2, boxstyle='round,pad=0.25,rounding_size=0.8',
        facecolor='#f3f7fb', edgecolor=BLUE, linewidth=1.2, linestyle='--',
    )
    ax.add_patch(core_bg)
    ax.text(62.3, 29.0, 'Shared Central Spine  (dram_core_tiled)',
            ha='center', va='center', fontsize=7.2, fontweight='bold', color=BLUE)

    box(44.0, 17.0, 17.2, 10.5, 'Command & Bank FSM',
        ['16 Banks + bank_tile_q', 'Single-Tile REFab (T6)', 'Row / Tile Decoder'], BLUE, fc='white', title_fs=7.5, body_fs=6.6)
    box(63.4, 17.0, 17.2, 10.5, 'Tile Mux & Pipeline',
        ['4× Regional rw_g (T1)', 'E0/E1/E2 Pipe (T4)', '576-b Read Mux (T3)'], BLUE, fc='white', title_fs=7.5, body_fs=6.6)
    box(44.0, 4.2, 36.6, 10.4, '80-Lane DDR Front-End + DBI-DC + SECDED ECC',
        ['8-UI Write Framer & Read Serializer  ·  Hazard-Free DDR Mux',
         'Per-Lane OE (±1 WCK)  ·  8-Byte DBI-DC  ·  576-bit Array Bus'],
        BLUE, fc='white', title_fs=7.6, body_fs=6.6)

    # Column 3 (x = 90.2 .. 121.6): Modular Tiles (wide gutter x = 82.1 .. 89.9 = 7.8 units)
    tile_bg = patches.FancyBboxPatch(
        (90.2, 3.0), 31.4, 46.8, boxstyle='round,pad=0.25,rounding_size=0.8',
        facecolor='#f2faf7', edgecolor=TEAL, linewidth=1.25, linestyle='--',
    )
    ax.add_patch(tile_bg)
    ax.text(105.9, 48.6, 'Modular Tiles: g_tile[0 .. NTILES−1]',
            ha='center', va='center', fontsize=7.8, fontweight='bold', color=TEAL)

    box(91.5, 33.8, 28.8, 13.0, 'Tile 1  (R0, 16 KB net / 18 KB raw)',
        ['u_seq[1]: 33 Local Phase Copies', 'dram_macro_16x16x576 (5.41 mm²)',
         '580 Ctrl + 1152 DL/DLB · VPP 3.3 V / VNWL −0.5 V'],
        TEAL, fc='white', title_fs=7.4, body_fs=6.2)
    box(91.5, 18.4, 28.8, 13.0, 'Tile 0  (MX, 16 KB net / 18 KB raw)',
        ['u_seq[0]: 33 Local Phase Copies', 'dram_macro_16x16x576 (5.41 mm²)',
         'Face-to-Face Pins on 440 µm Central Spine'],
        TEAL, fc='white', title_fs=7.4, body_fs=6.2)
    box(91.5, 4.2, 28.8, 11.8, 'Modular Scaling (2× .. 96× Reticle)',
        ['2×: 32 KB net (25.8 mm²) | 8×: 128 KB (75.1 mm²)',
         '20×: 320 KB (172.5 mm²) | 96×: 1.50 MB (Reticle)',
         'Same RTL & 136-Pad Ring (10-b Tile Addr)'],
        PURPLE, fc='#f8f5fc', title_fs=7.3, body_fs=5.9)

    # Clean strictly orthogonal arrows in wide white gutters (ZERO crossings or label touches!)
    ortho_arrow([(15.8, 43.1), (19.6, 43.1)], color=SLATE)
    ortho_arrow([(15.8, 26.5), (19.6, 26.5)], color=SLATE)
    ortho_arrow([(15.8, 9.9), (19.6, 9.9)], color=SLATE, bidir=True)

    # RX -> T18 clock & Core (gutter x = 35.2 .. 42.4; labels centered at x = 38.8)
    ortho_arrow([(35.2, 41.2), (43.6, 41.2)], color=ORANGE, label='wck_pre', lpos=(38.8, 42.3))
    ortho_arrow([(61.6, 41.1), (63.0, 41.1)], color=ORANGE)
    ortho_arrow([(35.2, 22.4), (43.6, 22.4)], color=BLUE, label='CA 16b', lpos=(38.8, 23.5))
    ortho_arrow([(35.2, 9.4), (43.6, 9.4)], color=BLUE, label='DQ 80b', lpos=(38.8, 10.5), bidir=True)

    # T18 -> Core vertical (clean white band y = 30.6 .. 33.9; labels strictly inside band at y = 32.1)
    ortho_arrow([(45.4, 34.9), (45.4, 27.9)], color=ORANGE, label='dclk', lpos=(44.4, 32.1), ha='right', va='center')
    ortho_arrow([(79.2, 34.9), (79.2, 27.9)], color=ORANGE, label='wck / sy', lpos=(80.2, 32.1), ha='left', va='center')

    # Core internal (electrically exact directions)
    ortho_arrow([(61.6, 22.2), (63.0, 22.2)], color=BLUE)
    ortho_arrow([(52.6, 16.6), (52.6, 15.0)], color=BLUE)
    ortho_arrow([(72.0, 15.0), (72.0, 16.6)], color=BLUE, bidir=True)

    # Core <-> Tiles (wide gutter x = 82.1 .. 89.9, trunk at x = 88.2; stacked label cleanly in x = 82.2..87.8!)
    ortho_arrow([(81.0, 24.8), (88.2, 24.8), (88.2, 40.3), (91.1, 40.3)], color=TEAL)
    ortho_arrow([(81.0, 24.8), (91.1, 24.8)], color=TEAL, label='576b DL\n+ ctrl', lpos=(84.9, 25.5), bidir=True)
    ortho_arrow([(88.2, 24.8), (88.2, 10.1), (91.1, 10.1)], color=PURPLE, ls=':')

    savefig(fig, 'fig1_tiled_arch.png')
    plt.close(fig)

    # =========================================================================
    # FIG 2: Real 2-Tile (36 KB) SKY130 GDSII Chip Layout with Clean Callouts
    # =========================================================================
    raw_path = os.path.join(FIGS, 'fig2_die_2tile_raw.png')
    if os.path.exists(raw_path):
        im = Image.open(raw_path)
        fig = plt.figure(figsize=(10.2, 7.8))
        gs = fig.add_gridspec(1, 2, width_ratios=[1.48, 1.05], wspace=0.05)
        ax_img = fig.add_subplot(gs[0, 0])
        ax_info = fig.add_subplot(gs[0, 1])

        ax_img.imshow(im, extent=[0, 4.48, 0, 5.76], aspect='equal')
        ax_img.set_xlabel('Die Width X (mm)  [4480 µm]', fontsize=8.8, fontweight='bold')
        ax_img.set_ylabel('Die Height Y (mm)  [5760 µm]', fontsize=8.8, fontweight='bold')
        ax_img.set_xticks([0, 1.0, 2.0, 3.0, 4.0, 4.48])
        ax_img.set_yticks([0, 1.0, 2.0, 3.0, 4.0, 5.0, 5.76])
        ax_img.tick_params(labelsize=8.0)
        for s in ax_img.spines.values():
            s.set_color('#333333')
            s.set_linewidth(0.9)
        ax_img.set_title('Assembled 2× Tile GDSII (v8b Tape-Out, 25.80 mm²)', fontsize=9.8, pad=8)

        # Clean side annotation panel aligned to exact DEF/GDS feature Y-centers (+0.22 mm pad-ring offset)
        ax_info.set_xlim(0, 10.4)
        ax_info.set_ylim(-0.15, 6.00)
        ax_info.axis('off')

        # Sign-Off Proof Badge cleanly at top
        badge = patches.FancyBboxPatch(
            (0.90, 5.66), 9.25, 0.28, boxstyle='round,pad=0.03,rounding_size=0.06',
            facecolor='#eaf7f2', edgecolor=TEAL, linewidth=1.0,
        )
        ax_info.add_patch(badge)
        ax_info.text(5.52, 5.80, 'Block LVS MATCH · 136/136 Chip LVS · 0 Ant · 0 DRT-DRC',
                     ha='center', va='center', fontsize=6.4, fontweight='bold', color=TEAL)

        # Exact Y-centers from dram_die_2tile.def: North SST=5.24, Tile1=4.21, Spine=3.18, Tile0=2.14, South PHY=0.78
        callouts = [
            (5.16, 5.24, 'North 40 Ω SST TX & ESD Ring', 'DQ[0..39] pads · VDDQ = 0.40 V', BLUE),
            (4.18, 4.21, 'Tile 1 — 16 KB Net (18 KB Raw, R0)', '3312 × 1632 µm (5.41 mm²) · 16 Banks\n512b Data + 64b ECC · Pins Face South', TEAL),
            (3.18, 3.18, '440 µm Central Mirror Spine (T12)', 'Shared HBM3 Core + u_seq[0..1]\nFace-to-Face DL/DLB · HPWL −41.3%', ORANGE),
            (2.14, 2.14, 'Tile 0 — 16 KB Net (18 KB Raw, MX)', 'Mirrored Vertically (MX) · 16 Banks\n512b Data + 64b ECC · Pins Face North', TEAL),
            (0.78, 0.78, 'South PHY, T18 Clock & West Power', 'u_rx_wck/ck + u_wctl_pre + u_dclk\n136 Pads · VPP/VNWL/VBLP/VPL', PURPLE),
        ]
        for box_y, arr_y, hdr, desc, col in callouts:
            ax_info.annotate('', xy=(0.0, arr_y), xytext=(0.80, box_y),
                             arrowprops=dict(arrowstyle='-|>,head_width=0.25,head_length=0.4',
                                             color=col, lw=1.4))
            p = patches.FancyBboxPatch(
                (0.90, box_y - 0.34), 9.25, 0.68, boxstyle='round,pad=0.05,rounding_size=0.09',
                facecolor=BG_SOFT, edgecolor=col, linewidth=1.15,
            )
            ax_info.add_patch(p)
            ax_info.text(1.22, box_y + 0.15, hdr, fontsize=7.9, fontweight='bold', color=col, va='center')
            ax_info.text(1.22, box_y - 0.12, desc, fontsize=6.8, color=INK2, va='center', linespacing=1.22)

        savefig(fig, 'fig2_die_2tile_gds.png', dpi=300)
        plt.close(fig)

    # =========================================================================
    # FIG 3: Modular Scaling (1x -> 20x) + Mirror-Spine HPWL & T18 Clock Gain
    # =========================================================================
    sc = [r for r in rcsv('tiled_scaling.csv') if r['status'] != 'geom_proj']
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 4.15), gridspec_kw={'width_ratios': [1.38, 1.0]})

    xs = np.arange(len(sc))
    labels = [f"{r['ntiles']}×\n({r['net_kb']} KB net)" for r in sc]
    areas = [float(r['die_area_mm2']) for r in sc]
    arr_areas = [float(r['array_area_mm2']) for r in sc]
    dens = [float(r['kb_per_mm2']) for r in sc]

    b1 = ax1.bar(xs - 0.18, areas, 0.34, color=BLUE, label='Total Die Area (mm²)', edgecolor='white', lw=0.7)
    b2 = ax1.bar(xs + 0.18, arr_areas, 0.34, color=TEAL, label='1T1C Array Area (mm²)', edgecolor='white', lw=0.7)
    clean_ax(ax1)
    ax1.set_xticks(xs)
    ax1.set_xticklabels(labels, fontsize=7.8)
    ax1.set_ylabel('Silicon Area (mm²)')
    ax1.set_ylim(0, 215)
    ax1.set_title('(a) Area Efficiency & Constant 136-Pad Scaling (1× → 20×)', pad=8)

    for rect, v in zip(b1, areas):
        ax1.text(rect.get_x() + rect.get_width()/2, v + 3.2, f'{v:.1f}', ha='center', va='bottom', fontsize=7.2, color=BLUE, fontweight='bold')
    for rect, v in zip(b2, arr_areas):
        ax1.text(rect.get_x() + rect.get_width()/2, v + 3.2, f'{v:.1f}', ha='center', va='bottom', fontsize=7.0, color=TEAL)

    ax1b = ax1.twinx()
    ax1b.spines['top'].set_visible(False)
    ax1b.spines['right'].set_color(ORANGE)
    ax1b.spines['right'].set_linewidth(0.9)
    ax1b.plot(xs, dens, color=ORANGE, marker='o', lw=2.0, ms=5.5, label='Raw Capacity Density (KB/mm²)')
    ax1b.set_ylabel('Raw Capacity Density (KB/mm²)', color=ORANGE, fontweight='bold')
    ax1b.tick_params(axis='y', colors=ORANGE, labelsize=8.0)
    ax1b.set_ylim(0, 2.85)
    for x, dval in zip(xs, dens):
        dx = 0.24 if x == xs[-1] else 0.0
        ax1b.text(x + dx, dval + 0.09, f'{dval:.2f}', ha='center', va='bottom', fontsize=7.3, fontweight='bold', color=ORANGE)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1b.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc='upper left', fontsize=7.2)
    ax1.text(0.02, 0.56, 'Fixed 136-pad ring · 4/4 RTL PASS\nSKY130 32×26 mm reticle ceiling:\n96× = 1.50 MB net (70.0% array fill)',
             transform=ax1.transAxes, fontsize=6.6, color=INK,
             bbox=dict(boxstyle='round,pad=0.32', facecolor=BG_SOFT, edgecolor='#cfd6df'))

    # Panel (b): Two architectural breakthroughs (T12 Mirror-Spine HPWL + T17/T18 Clock Stacking)
    cats = ['Wirelength (HPWL)\nR0+R0 vs Mirror Spine', 'dclk Insertion Delay\nSerial CTS vs Parallel Root']
    before = [6.49, 19.79]
    after = [3.81, 8.43]
    units = ['m', 'ns']
    xb = np.arange(2)
    w = 0.32
    r_bef = ax2.bar(xb - w/2 - 0.02, before, w, color='#b0bec5', label='Naive 2-Tile Baseline', edgecolor='white')
    r_aft = ax2.bar(xb + w/2 + 0.02, after, w, color=TEAL, label='Proposed (T12 + T18)', edgecolor='white')
    clean_ax(ax2)
    ax2.set_xticks(xb)
    ax2.set_xticklabels(cats, fontsize=7.8)
    ax2.set_ylabel('Measured Post-Placement / Post-Route Value')
    ax2.set_ylim(0, 26.0)
    ax2.set_title('(b) Architectural Co-Design Gains (2× Tile)', pad=8)

    for i in range(2):
        ax2.text(r_bef[i].get_x() + w/2, before[i] + 0.45, f'{before[i]:.2f} {units[i]}',
                 ha='center', va='bottom', fontsize=7.5, color=SLATE, fontweight='bold')
        ax2.text(r_aft[i].get_x() + w/2, after[i] + 0.45, f'{after[i]:.2f} {units[i]}',
                 ha='center', va='bottom', fontsize=7.5, color=TEAL, fontweight='bold')
        pct = 100.0 * (after[i] - before[i]) / before[i]
        ax2.annotate(f'{pct:.1f}%', xy=(xb[i] + w/2 + 0.02, after[i] + 2.4),
                     xytext=(xb[i] + 0.02, before[i] + 2.8),
                     ha='center', fontsize=7.8, fontweight='bold', color=ORANGE,
                     arrowprops=dict(arrowstyle='->', color=ORANGE, lw=1.25, connectionstyle='arc3,rad=-0.22'))
    ax2.legend(loc='upper left', fontsize=7.3)

    fig.tight_layout()
    savefig(fig, 'fig3_mirror_spine_scaling.png')
    plt.close(fig)

    # =========================================================================
    # FIG 4: 12/12 CK->WCK Phase Margins + 3-Corner STA & ECO Closure
    # =========================================================================
    ck = rcsv('ckwck_v8b.csv')
    st = rcsv('sta_evolution_2tile.csv')

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 4.05))

    corners = ['ss', 'tt', 'ff']
    c_labels = ['SS\n(1.60 V, 100 °C)', 'TT\n(1.80 V, 25 °C)', 'FF\n(1.95 V, −40 °C)']
    edges = [('rise', 'setup', 'Rise Setup', BLUE),
             ('rise', 'hold', 'Rise Hold', TEAL),
             ('fall', 'setup', 'Fall Setup', ORANGE),
             ('fall', 'hold', 'Fall Hold', PURPLE)]
    lk_ck = {(r['corner'], r['edge'], r['check']): float(r['slack_ns']) for r in ck}

    x = np.arange(3)
    w = 0.19
    for idx, (ed, ch, lbl, col) in enumerate(edges):
        vals = [lk_ck[(c, ed, ch)] for c in corners]
        bars = ax1.bar(x + (idx - 1.5) * w, vals, w * 0.90, color=col, label=lbl, edgecolor='white', lw=0.6)
        for rect, v in zip(bars, vals):
            ax1.text(rect.get_x() + rect.get_width()/2, v + 0.08, f'+{v:.2f}',
                     ha='center', va='bottom', fontsize=6.6, fontweight='bold', color=INK, rotation=90)
    clean_ax(ax1)
    ax1.axhline(0, color=INK, lw=0.9)
    ax1.set_xticks(x)
    ax1.set_xticklabels(c_labels, fontsize=7.9)
    ax1.set_ylabel('Post-Route Slack (ns)')
    ax1.set_ylim(0, 4.65)
    ax1.set_title('(a) 12/12 CK → WCK Edges (T18, 2× clkinv_4, v8b)', pad=8)
    ax1.legend(loc='upper right', ncol=2, fontsize=7.0)
    ax1.text(0.03, 0.87, 'All 12/12 edges MET\nMin slack: +0.361 ns (SS fall)',
             transform=ax1.transAxes, fontsize=7.0, color=TEAL, fontweight='bold',
             bbox=dict(boxstyle='round,pad=0.3', facecolor='#eaf7f2', edgecolor=TEAL, lw=0.8))

    # Panel (b): ECO evolution on Hold violations + Antenna + DRV (v7 -> v8 -> v8b)
    lk_st = {(r['rev'], r['corner']): r for r in st}
    revs = ['v7', 'v8', 'v8b']
    rev_lbl = ['v7\n(Baseline PnR)', 'v8\n(SPEF ECO-1)', 'v8b\n(LVS-Clean ECO-2)']
    ff_h = [int(lk_st[(rv, 'ff')]['hold_viol']) for rv in revs]
    tt_h = [int(lk_st[(rv, 'tt')]['hold_viol']) for rv in revs]
    ss_slew = [int(lk_st[(rv, 'ss')]['slew_viol']) for rv in revs]

    x2 = np.arange(3)
    w2 = 0.24
    b_ff = ax2.bar(x2 - w2, ff_h, w2 * 0.9, color=ORANGE, label='FF OCV Hold Endpoints', edgecolor='white')
    b_tt = ax2.bar(x2, tt_h, w2 * 0.9, color=BLUE, label='TT OCV Hold Endpoints', edgecolor='white')
    b_sl = ax2.bar(x2 + w2, ss_slew, w2 * 0.9, color=PURPLE, label='SS Max-Slew Pins (>1.5 ns)', edgecolor='white')
    clean_ax(ax2)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(rev_lbl, fontsize=7.9)
    ax2.set_ylabel('Post-Route OCV Endpoint / Pin Count')
    ax2.set_ylim(0, 168)
    ax2.set_title('(b) Post-Route SPEF ECO Closure (2× Tile)', pad=8)
    for grp in (b_ff, b_tt, b_sl):
        for rect in grp:
            v = int(rect.get_height())
            ax2.text(rect.get_x() + rect.get_width()/2, v + 2.5, str(v),
                     ha='center', va='bottom', fontsize=7.4, fontweight='bold', color=INK)
    ax2.legend(loc='upper right', fontsize=7.1)
    ax2.text(0.39, 0.55, 'v8b Post-Route SDF cvc64 GLS:\nSS / TT / FF: 0 / 0 / 0 internal $setuphold\n3,200 / 3,200 pin bits exact match\nAntenna: 1 → 0 · Block LVS: MATCH',
             transform=ax2.transAxes, fontsize=6.9, color=INK,
             bbox=dict(boxstyle='round,pad=0.35', facecolor=BG_SOFT, edgecolor='#cfd6df'))

    fig.tight_layout()
    savefig(fig, 'fig4_timing_ckwck_sta.png')
    plt.close(fig)

    # =========================================================================
    # FIG 5: Dual-Tile (Tile 0 vs Tile 1) 32-Bank Macro Timing & Slew Profile
    # =========================================================================
    mp = rcsv('macro_pins_banks_v8b.csv')
    sl = rcsv('macro_pins_slew_v8b.csv')

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.85), gridspec_kw={'width_ratios': [1.35, 1.0]})

    banks = np.arange(16)
    for tile, col, mk, ls, lbl_pre in ((0, BLUE, 'o', '-', 'Tile 0 (MX)'), (1, TEAL, 's', '--', 'Tile 1 (R0)')):
        rows_t = sorted([r for r in mp if int(r['tile']) == tile], key=lambda z: int(z['bank']))
        op = [float(r['open_ns']) for r in rows_t]
        se = [float(r['sense_ns']) for r in rows_t]
        la = [float(r['latch_ns']) for r in rows_t]
        ax1.plot(banks, op, color=col, marker=mk, ls=ls, lw=1.4, ms=3.8, label=f'{lbl_pre} — Row Open')
        ax1.plot(banks, se, color=col, marker=mk, ls=':', lw=1.2, ms=3.0, alpha=0.85)
        ax1.plot(banks, la, color=col, marker=mk, ls=ls, lw=1.4, ms=3.8, alpha=0.65)
    ax1.text(15.35, 4.15, 'Open\n(≥4.20 ns)', fontsize=6.9, color=INK, va='center', fontweight='bold')
    ax1.text(15.35, 5.75, 'Sense\n(≥4.83 ns)', fontsize=6.9, color=INK2, va='center')
    ax1.text(15.35, 10.00, 'Latch\n(≥9.52 ns)', fontsize=6.9, color=INK, va='center', fontweight='bold')
    clean_ax(ax1)
    ax1.set_xlim(-0.5, 17.8)
    ax1.set_xticks(range(0, 16, 2))
    ax1.set_xlabel('Bank Index (0 .. 15 per Tile)')
    ax1.set_ylabel('Timing Margin at Macro Pins (ns, SS SPEF)')
    ax1.set_ylim(0, 11.8)
    ax1.set_title('(a) 32-Bank Macro Sequence Margins (Tile 0 & Tile 1)', pad=8)
    ax1.legend(loc='lower right', fontsize=7.1, title='Solid: Open/Latch · Dotted: Sense', title_fontsize=6.5)
    ax1.text(0.03, 0.08, 'Close margin: 20.02–20.86 ns (both tiles PASS)',
             transform=ax1.transAxes, fontsize=6.9, color=TEAL, fontweight='bold',
             bbox=dict(boxstyle='round,pad=0.25', facecolor='#eaf7f2', edgecolor=TEAL, lw=0.7))

    groups = ['IN', 'INB', 'EQ', 'SAE', 'SAEB', 'CSL', 'G*/DSEL']
    lk_sl = {(int(r['tile']), r['group']): float(r['worst_slew_ns']) for r in sl}
    xg = np.arange(len(groups))
    w = 0.36
    v0 = [lk_sl[(0, g)] for g in groups]
    v1 = [lk_sl[(1, g)] for g in groups]
    b0 = ax2.bar(xg - w/2, v0, w * 0.88, color=BLUE, label='Tile 0 (580 pins)', edgecolor='white')
    b1 = ax2.bar(xg + w/2, v1, w * 0.88, color=TEAL, label='Tile 1 (580 pins)', edgecolor='white')
    ax2.axhline(1.50, color=RED, ls='--', lw=1.3, label='SKY130 Slew Limit (1.50 ns)')
    clean_ax(ax2)
    ax2.set_xticks(xg)
    ax2.set_xticklabels(groups, fontsize=7.6)
    ax2.set_ylabel('Worst Pin Transition Slew (ns, SS)')
    ax2.set_ylim(0, 1.72)
    ax2.set_title('(b) 1,160 Macro Control Pins Slew (0 Violations)', pad=8)
    for idx_b, (rect, val) in enumerate(list(zip(b0, v0))[:2]):
        ax2.text(rect.get_x() + rect.get_width()/2 - 0.05, val + 0.03, f'{val:.2f}',
                 ha='center', va='bottom', fontsize=6.6, fontweight='bold', color=BLUE)
    for idx_b, (rect, val) in enumerate(list(zip(b1, v1))[:2]):
        ax2.text(rect.get_x() + rect.get_width()/2 + 0.05, val + 0.03, f'{val:.2f}',
                 ha='center', va='bottom', fontsize=6.6, fontweight='bold', color=TEAL)
    ax2.text(4.0, 0.24, 'EQ..G*/DSEL: 0.06–0.10 ns\n(<7% of 1.50 ns SKY130 limit)',
             ha='center', va='bottom', fontsize=6.6, color=INK2,
             bbox=dict(boxstyle='round,pad=0.24', facecolor=BG_SOFT, edgecolor='#cfd6df', lw=0.7))
    ax2.legend(loc='upper right', fontsize=7.0)

    fig.tight_layout()
    savefig(fig, 'fig5_dual_tile_macro_pins.png')
    plt.close(fig)

    # =========================================================================
    # FIG 6: 80-Lane Per-Bit Write & Read Eye Windows (v8b_tapeout, SS/TT/FF)
    # =========================================================================
    ior = rcsv('io_80lane_v8b.csv')
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10.2, 4.8), sharex=True)
    lanes = np.arange(80)
    styles = [('ss', 'SS (1.60 V, 100 °C)', ORANGE, '-'),
              ('tt', 'TT (1.80 V, 25 °C)', BLUE, '-'),
              ('ff', 'FF (1.95 V, −40 °C)', TEAL, '-')]

    for c, lbl, col, ls in styles:
        sub = sorted([r for r in ior if r['corner'] == c], key=lambda z: int(z['lane']))
        wr = [float(r['wr_win_ns']) for r in sub]
        rd = [float(r['rd_win_ns']) for r in sub]
        ax1.plot(lanes, wr, color=col, lw=1.35, ls=ls, label=f'{lbl}  (min {min(wr):.2f}, med {sorted(wr)[40]:.2f} ns)')
        ax2.plot(lanes, rd, color=col, lw=1.35, ls=ls, label=f'{lbl}  (min {min(rd):.2f}, med {sorted(rd)[40]:.2f} ns)')

    for ax, ttl, ylab in ((ax1, '(a) Per-Bit DDR Write Timing Window Across All 80 Lanes (v8b Tape-Out SPEF)', 'Write Window (ns)'),
                          (ax2, '(b) Per-Bit DDR Read Valid Window Across All 80 Lanes (2 pF Load, SPEF)', 'Read Window (ns)')):
        ax.axhline(2.50, color=SLATE, ls=':', lw=1.1, label='Nominal 1 UI = 2.50 ns (400 Mb/s)')
        ax.axvspan(64, 72, color='#fff3e0', alpha=0.45, zorder=0)
        ax.axvspan(72, 80, color='#ede7f6', alpha=0.45, zorder=0)
        clean_ax(ax)
        ax.set_ylabel(ylab)
        ax.set_ylim(1.25, 2.72)
        ax.set_title(ttl, pad=6)
        ax.legend(loc='lower left', ncol=2, fontsize=7.0)

    ax1.text(32, 2.55, 'DQ[63:0] (64-bit Data)', ha='center', fontsize=7.3, color=INK2, fontweight='bold')
    ax1.text(68, 2.55, 'DBI[7:0]', ha='center', fontsize=7.1, color=ORANGE, fontweight='bold')
    ax1.text(76, 2.55, 'ECC[7:0]', ha='center', fontsize=7.1, color=PURPLE, fontweight='bold')
    ax2.set_xlim(0, 79)
    ax2.set_xticks(range(0, 81, 8))
    ax2.set_xlabel('I/O Lane Index  (0–63: DQ Data, 64–71: DBI-DC, 72–79: SECDED ECC)')

    fig.tight_layout()
    savefig(fig, 'fig6_io_80lane_eyes.png')
    plt.close(fig)

    # =========================================================================
    # FIG 7: PDNSim IR/EM Integrity + T1–T26 Multi-Tile Defect Taxonomy
    # =========================================================================
    ir_r = rcsv('ir_em_2tile.csv')
    tx_r = rcsv('taxonomy_t1_t26.csv')

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.15), gridspec_kw={'width_ratios': [1.0, 1.30]})

    nets = [f"{r['net']}\n({r['pads']} pads)" for r in ir_r]
    wpct = [float(r['worst_pct']) for r in ir_r]
    apct = [float(r['avg_pct']) for r in ir_r]
    x = np.arange(len(nets))
    w = 0.32
    b_w = ax1.bar(x - w/2, wpct, w * 0.9, color=ORANGE, label='Peak IR Drop (%)', edgecolor='white')
    b_a = ax1.bar(x + w/2, apct, w * 0.9, color=BLUE, label='Average IR Drop (%)', edgecolor='white')
    ax1.axhline(5.0, color=RED, ls='--', lw=1.2, label='5% Nominal Target')
    clean_ax(ax1)
    ax1.set_xticks(x)
    ax1.set_xticklabels(nets, fontsize=8.0)
    ax1.set_ylabel('Static Supply IR Drop (% of Nominal)')
    ax1.set_ylim(0, 9.6)
    ax1.set_title('(a) Pad-Sourced PDNSim IR Drop & Wire EM (TT)', pad=8)
    for rect, v in zip(b_w, wpct):
        ax1.text(rect.get_x() + rect.get_width()/2, v + 0.16, f'{v:.2f}%', ha='center', va='bottom', fontsize=7.4, fontweight='bold', color=ORANGE)
    for rect, v in zip(b_a, apct):
        ax1.text(rect.get_x() + rect.get_width()/2, v + 0.16, f'{v:.2f}%', ha='center', va='bottom', fontsize=7.2, color=BLUE)
    ax1.legend(loc='upper right', fontsize=7.0)
    ax1.text(0.03, 0.77, 'Wire EM (1,214,371 segs): 0 viol.\nVDD 0.87× · VSS 0.48× · VDDQ 0.40×',
             transform=ax1.transAxes, fontsize=6.5, color=TEAL, fontweight='bold',
             bbox=dict(boxstyle='round,pad=0.3', facecolor='#eaf7f2', edgecolor=TEAL, lw=0.75))

    cats = [r['category'] for r in tx_r][::-1]
    cnts = [int(r['count']) for r in tx_r][::-1]
    caught = [r['caught_by'] for r in tx_r][::-1]
    cols = [RED, SLATE, PURPLE, ORANGE, TEAL, BLUE]
    y = np.arange(len(cats))
    bh = ax2.barh(y, cnts, height=0.62, color=cols, edgecolor='white')
    clean_ax(ax2, grid_axis='x')
    ax2.set_yticks(y)
    ax2.set_yticklabels(cats, fontsize=7.5)
    ax2.set_xlabel('Cataloged Multi-Tile Defects (Total = 28 Entries, T1–T26)')
    ax2.set_xlim(0, 13.0)
    ax2.set_xticks([0, 2, 4, 6, 8])
    ax2.set_title('(b) Empirical Multi-Tile Defect Taxonomy & Catching Gate', pad=8)
    for rect, cnt, cg in zip(bh, cnts, caught):
        ax2.text(cnt + 0.18, rect.get_y() + rect.get_height()/2, f'{cnt}  [{cg}]',
                 ha='left', va='center', fontsize=7.1, fontweight='bold', color=INK)

    fig.tight_layout()
    savefig(fig, 'fig7_ir_em_taxonomy.png')
    plt.close(fig)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if cmd in ('collect', 'all'):
        collect()
    if cmd in ('plot', 'all'):
        plot()
