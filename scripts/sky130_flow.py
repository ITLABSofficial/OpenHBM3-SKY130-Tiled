#!/usr/bin/env python3
"""SKY130 (sky130_fd_sc_hd, an open and manufacturable 130 nm process) flow for
one block: synthesis (yosys), physical design and timing (OpenROAD/OpenSTA).

    scripts/fetch_sky130.sh                       (once: libraries, LEF, platform)
    python3 -m venv /tmp/orvenv && /tmp/orvenv/bin/pip install openroad
    PY=/tmp/orvenv/bin/python
    $PY scripts/sky130_flow.py synth BLOCK OUTDIR [--scale K]
    $PY scripts/sky130_flow.py sta   BLOCK OUTDIR --corner ss|tt|ff [--scale K]   (before layout, ideal clocks)
    $PY scripts/sky130_flow.py pnr   BLOCK OUTDIR [--scale K]
    $PY scripts/sky130_flow.py sta   BLOCK OUTDIR --corner ss|tt|ff --post [--scale K]

Corners: ss = ss_100C_1v60, tt = tt_025C_1v80, ff = ff_n40C_1v95.
All clock periods and timing windows of a block are written for --scale 1
(the block's design rate in SKY130) and multiplied by K.

  synth  RTL (with rtl/tech/sky130_shim.v for the hand-placed cells) -> OUTDIR/netlist.vg
  sta    one corner; before layout: ideal clocks, wire load from fanout only;
         --post: the routed design (OUTDIR/<block>.odb) with extracted parasitics
         and propagated clocks. Sign-off margins: see MARGIN below.
  pnr    (libraries of all three corners: timing repair for setup and hold in each)
         floorplan, power grid, placement, clock tree, timing repair, global and
         detailed routing, filler cells, parasitic extraction (OpenRCX)
         -> OUTDIR/<block>.odb, .def, _pnr.vg, .spef, pnr.json

Physical verification: scripts/sky130_drc.sh (KLayout DRC), scripts/sky130_lvs.sh
(KLayout LVS). No I/O pad ring.
"""
import argparse
import json
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SKY = os.path.join(REPO, 'synth', 'sky130')
LIB = {c: os.path.join(SKY, 'lib', 'sky130_fd_sc_hd__%s.lib' % n)
       for c, n in (('ss', 'ss_100C_1v60'), ('tt', 'tt_025C_1v80'), ('ff', 'ff_n40C_1v95'))}
VDD = dict(ss=1.60, tt=1.80, ff=1.95)
PLAT = os.path.join(SKY, 'platform')
# sign-off margins: clock uncertainty (ns) for setup / hold, derate late / early
MARGIN = dict(setup=0.10, hold=0.05, late=1.10, early=0.90)
FILLERS = ('sky130_fd_sc_hd__fill_1 sky130_fd_sc_hd__fill_2 sky130_fd_sc_hd__decap_3 sky130_fd_sc_hd__decap_4 '
           'sky130_fd_sc_hd__decap_6 sky130_fd_sc_hd__decap_8 sky130_fd_sc_hd__decap_12')
# fill cells only (no decaps): tried on die14 (the decaps' li plate, 0.64 .. 0.77 of the cell, puts
# sparse parts of the core over the li limit): the li maximum went to 0.42, but without the decaps'
# diffusion every window fell under the FOM minimum (0.18 .. 0.26), 3276 windows against 2793: not used
FILLERS_NO_DECAP = 'sky130_fd_sc_hd__fill_1 sky130_fd_sc_hd__fill_2 sky130_fd_sc_hd__fill_4 sky130_fd_sc_hd__fill_8'
DONT_USE = ('sky130_fd_sc_hd__probe_p_8 sky130_fd_sc_hd__probec_p_8 sky130_fd_sc_hd__lpflow_* '
            'sky130_fd_sc_hd__*_0 sky130_fd_sc_hd__dlygate* sky130_fd_sc_hd__dlymetal*')

BLOCKS = {
    # digital part of the DRAM device. Design rate in SKY130: see docs/SKY130.md
    'dram': dict(
        top='open_hbm3_dram_dig',
        src='rtl/phy/hbm3_phy_ddr_io.sv rtl/dram/open_hbm3_dram.sv',
        inc='rtl/hbm3_800g rtl/phy',
        util=40, clk_nets=None,
        wck=5.0,     # ns at scale 1 (200 MHz, 400 Mb/s per pin); ck = dclk = 4 x wck
        sdc='''
create_clock -name wck -period {wck} [get_ports wck]
create_clock -name ck  -period {ck} [get_ports ck]
create_generated_clock -name dclk -source [get_ports wck] -divide_by 4 [get_pins u_dclk.u_jc.u/Q_N]
# data from dclk is taken by wck three wck cycles after the dclk edge that launched it: the
# lanes' load strobe and the array sequencer's P1 (hbm3_dram_macro_seq, aligned by the wck pulse
# sy_q of hbm3_dram_wckctl, SEAM_AUDIT F24; die30 and earlier: "four" here while the sequencer took
# its commands at P1 = 1 wck after the edge at TT / FF). Hold: against the dclk edge after the
# launch (the same-edge race, conservative for P1). Data from wck by dclk two cycles later
# (see docs/DRAM.md); the command pins (ck) by dclk within the window that the WCK-to-CK phase leaves
set_multicycle_path 3 -setup -end   -from [get_clocks dclk] -to [get_clocks wck]
set_multicycle_path 2 -hold  -end   -from [get_clocks dclk] -to [get_clocks wck]
set_multicycle_path 2 -setup -start -from [get_clocks wck]  -to [get_clocks dclk]
set_multicycle_path 3 -hold  -start -from [get_clocks wck]  -to [get_clocks dclk]
set_max_delay {ckwin} -from [get_clocks ck] -to [get_clocks dclk]
set_false_path -hold -from [get_clocks ck] -to [get_clocks dclk]
set_false_path -from [get_ports {{reset_n ck_ph[*]}}]
# CK sampled at the wck fall (hbm3_dram_wckctl ck_n, the die's phase detector) is timed: CK
# comes through a fixed chain matched to the wck tree (hbm3_ck_dly), 0.5 ns of uncertainty on top
# (until die27b a false path: SS hold -0.46 ns, the die phase one wck off, docs/SEAM_AUDIT.md F18)
set_clock_uncertainty 0.5 -from [get_clocks ck] -to [get_clocks wck]
'''),
}


# core of the DRAM test chip (Phase 2): digital part + macro sequencer + the full-custom array macro
# (hard macro, black box with the pins of its LEF); clocks as the digital block, the dclk divider one
# level down (u_dig)
BLOCKS['dram_core'] = dict(
    top='open_hbm3_dram_core',
    src='rtl/phy/hbm3_phy_ddr_io.sv rtl/dram/open_hbm3_dram.sv rtl/dram/hbm3_dram_macro_seq.sv '
        'rtl/dram/dram_macro_16x16x576_bb.v rtl/dram/open_hbm3_dram_core.sv',
    inc='rtl/hbm3_800g rtl/phy rtl/dram',
    util=40, clk_nets=None, wck=5.0,
    # the buf_16 at every control pin of the macro (rtl/tech/sky130_shim.v, hbm3_macro_drv)
    # and the chain of CK into the wck phase sampler (hbm3_ck_dly): its cells and nets as written
    fixed_drv_pins='*u_mdrv.u/X *u_ckd.g*.u?/X *u_ckd.ui?/Y', fixed_cells='*u_ckd.g*.u? *u_ckd.ui?',
    macros=[dict(name='dram_macro_16x16x576', inst='u_macro',
                 lef='netlists/sky130/dram_macro/dram_macro_16x16x576.lef',
                 lib='netlists/sky130/dram_macro/dram_macro_16x16x576.lib',
                 # top of the core region, centred; DL / DLB face the standard cells below
                 at=(352.0, 1300.0), orient='R0', supplies=('VPP', 'VNWL', 'VBLP', 'VPL'))],
    # the core region inside the pad ring of scripts/padring/padring.py (die 4400 x 3400 um)
    die=(0, 0, 3960, 2960),
    # controls cross the core (mm): long wires buffered, placement driven by timing
    max_wire=600,     # timing-driven placement stops with RSZ-2007 in this OpenROAD build
    sdc=BLOCKS['dram']['sdc'].replace('u_dclk.u_jc.u/Q_N', 'u_dig.u_dclk.u_jc.u/Q_N') + '''
# the macro's data lines: the write drivers (tristate, the only cells with a Z pin here) are on
# during a write only, the read word is captured during a read only: no path through a driver
# output is ever captured
set_false_path -through [get_pins -hierarchical */Z]
''')



# the SKY130 DRAM die inside its pad ring (rtl/dram/open_hbm3_dram_die.sv): the core plus the
# full-custom LVSTL front end behind every pad, at the positions of scripts/die/floorplan.py
def _die_block():
    sys.path.insert(0, os.path.join(REPO, 'scripts', 'die'))
    import floorplan as fpl
    B = dict(BLOCKS['dram_core'])
    B.update(
        top='open_hbm3_dram_die',
        src=B['src'] + ' rtl/phy/hbm3_io_bb.v rtl/dram/open_hbm3_dram_die.sv',
        die=(0, 0, fpl.BLK_W, fpl.BLK_H), core_margin=fpl.MARGIN,
        macros=[dict(BLOCKS['dram_core']['macros'][0], inst='u_core.u_macro', at=fpl.MACRO_AT),
                dict(name='sst_out', inst='.*u_sst', lef='netlists/sky130/phy_analog/sst_out.lef',
                     lib='netlists/sky130/phy_analog/sst_out_{c}.lib', supplies=('VDDQ',)),
                dict(name='ct_rx', inst='.*u_rx.*', lef='netlists/sky130/phy_analog/ct_rx.lef',
                     lib='netlists/sky130/phy_analog/ct_rx_{c}.lib')],
        # the pockets between the fixed I/O blocks keep the overflow near 0.15: stop at 0.2 (the
        # legaliser places the rest), else the placer diverges (GPL-0305)
        gpl_opts=' -overflow 0.2',
        fixed_io=fpl.fixed_io, post_gpl=fpl.post_gpl, post_rsz=fpl.post_rsz, drv_margin=35, pdn=os.path.join(REPO, 'scripts', 'die', 'pdn_die.tcl'), power_hook=fpl.power_hook,
        # drv_margin 35 (die27b: 20): the repair sees the global-route estimate; after the
        # detailed routes two weak drivers with long nets were over their SS limits (nor2_1, 5 loads
        # 105..120 um away, 42 fF of wire: 1.58 ns / 0.054 pF; mux2i_2, one load 263 um away, 66 fF)
        # and the flow has no repair on the extracted routes (an in-place ECO is not routable:
        # scripts/die/drv_eco.py)
        # the pad nets and the reference: analog, no buffers
        dont_touch_nets='vref dq[*] wck ck r[*] c[*] dclk_o locked_o',
        # clocks at the receiver outputs (every input pin has the same receiver, so its delay is
        # common): the clock nets start there and the clock tree is built from there
        sdc=B['sdc'].replace('u_dig.u_dclk.u_jc.u/Q_N', 'u_core.u_dig.u_dclk.u_jc.u/Q_N')
                    .replace('[get_ports {{reset_n ck_ph[*]}}]', '[get_ports reset_n]')
                    .replace('[get_ports wck]', '[get_pins u_rx_wck/Q]').replace('[get_ports ck]', '[get_pins u_rx_ck/Q]') + '''
# the die's own driver back into its own receiver through the pad (read data, ODT) is never
# captured: the write data are taken while the controller drives
set_false_path -through [get_pins -hierarchical {{*u_sst/PAD}}] -through [get_pins -hierarchical {{*u_rx/INP}}]
# internal reset releases (synchronised to wck, fanned out across the die): every block they
# reach is idle for many cycles after the release (the lanes until the first strobe, the
# sequencer until the first command), so the release has two wck cycles
set_multicycle_path 2 -setup     -from [get_clocks wck] -to [get_pins -hierarchical {{*/RESET_B */SET_B}}]
set_multicycle_path 1 -hold -end -from [get_clocks wck] -to [get_pins -hierarchical {{*/RESET_B */SET_B}}]
# the lanes' DDR output mux selects with wck (um: A1_N = clk): the clock ends at um's output, so
# that the mux output uc/X and the net to the pre-driver at the pad are data, buffered and timed.
# Stopped at uc/X (die6, die7), uc/X itself stayed a clock pin and its net a clock net that
# neither the repair nor the clock tree touched: 5.6 ns on a 2 mm wire from a21o_1 to the pad
set_clock_sense -stop_propagation [get_pins -hierarchical {{*u_ddrmux.um/X}}]
''',
        # clock nets at the receiver outputs: no buffering before the clock tree is built
        protect_clock_pins='u_rx_wck/Q u_rx_ck/Q',
        # clock tree only on the clock nets proper (the clock-selected DDR output mux would make
        # the pre-driver nets clock nets for CTS)
        clk_net_pins='u_rx_wck/Q u_rx_ck/Q dclk_root/X')
    return B


BLOCKS['dram_die'] = _die_block()

def _die_2tile_block():
    sys.path.insert(0, os.path.join(REPO, 'scripts', 'die'))
    import floorplan as fpl
    B = dict(BLOCKS['dram_die'])
    base_mac = BLOCKS['dram_core']['macros'][0]
    B.update(
        top='open_hbm3_dram_die_tiled',
        src=('rtl/phy/hbm3_phy_ddr_io.sv rtl/dram/open_hbm3_dram.sv rtl/dram/hbm3_dram_macro_seq.sv '
             'rtl/dram/dram_macro_16x16x576_bb.v rtl/dram/open_hbm3_dram_core_tiled.sv '
             'rtl/phy/hbm3_io_bb.v rtl/dram/open_hbm3_dram_die.sv rtl/dram/open_hbm3_dram_die_tiled.sv'),
        die=(0, 0, fpl.BLK_W, fpl.BLK_H), core_margin=fpl.MARGIN,
        macros=[dict(base_mac, inst=mn, at=pos, orient=mor) for mn, pos, mor in fpl.MACROS_AT] + [
            dict(name='sst_out', inst='.*u_sst', lef='netlists/sky130/phy_analog/sst_out.lef',
                 lib='netlists/sky130/phy_analog/sst_out_{c}.lib', supplies=('VDDQ',)),
            dict(name='ct_rx', inst='.*u_rx.*', lef='netlists/sky130/phy_analog/ct_rx.lef',
                 lib='netlists/sky130/phy_analog/ct_rx_{c}.lib'),
        ],
        clk_net_pins='wck_root/X u_rx_ck/Q dclk_root/X',
        sdc=BLOCKS['dram_die']['sdc'] + '''
# T18: u_wph self-phase-locking toggle flop (t_dclk_q -> t_w1) must meet strict 1-cycle setup & same-edge hold!
set_multicycle_path 1 -setup -end -through [get_nets *u_wph.t_dclk_q]
set_multicycle_path 0 -hold  -end -through [get_nets *u_wph.t_dclk_q]
''',
    )
    return B

BLOCKS['dram_die_2tile'] = _die_2tile_block()

# controller + CA pins + PHY + read gate + clock bring-up of one channel.
# Every period and window of synth/open_ch_design.sdc times 23 (the factor
# between the ASAP7 and the SKY130 design rate of the DRAM block, 217.4 ps -> 5 ns).
_CH_SRC = """rtl/phy/hbm3_phy_ddr_io.sv rtl/hbm3_800g/hbm3_phy_serializer.sv rtl/hbm3_800g/hbm3_phy_rx_qrate.sv
rtl/hbm3_800g/hbm3_phy_tx_channel.sv rtl/hbm3_800g/hbm3_phy_training.sv rtl/hbm3_800g/hbm3_800g_rst_buf.sv
rtl/hbm3_800g/hbm3_800g_async_fifo.sv rtl/hbm3_800g/hbm3_800g_gearbox_2to1_cdc.sv rtl/hbm3_800g/hbm3_phy_rx_core_fifo.sv
rtl/hbm3_800g/hbm3_phy_rd_center.sv rtl/hbm3_800g/hbm3_phy_zq_cal.sv rtl/hbm3_800g/open_hbm3_phy_top.sv
rtl/hbm3_800g/hbm3_ch_ecc.sv rtl/hbm3_800g/hbm3_ca_tx.sv rtl/hbm3_800g/hbm3_ch_ctrl.sv rtl/hbm3_800g/hbm3_rd_gate.sv
rtl/hbm3_800g/hbm3_phy_rx_ofs_cal.sv rtl/hbm3_800g/hbm3_pll_lock_det.sv rtl/hbm3_800g/hbm3_phy_dcc_cal.sv
rtl/hbm3_800g/open_hbm3_ch_top.sv"""
BLOCKS['ch'] = dict(
    top='open_hbm3_ch_top', src=' '.join(_CH_SRC.split()), inc='rtl/hbm3_800g rtl/phy', util=40, clk_nets=None,
    # timers in CK cycles for CK = 20 ns (the RTL defaults are for the 7 nm CK):
    # refresh interval 3.82 us, refresh time 160 ns
    params=dict(T_REFI=191, T_RFC=8),
    cts_opts='',   # -balance_levels put six delay buffers in front of the clock gates (the wrong direction)
    wck=5.0,
    sdc='''
create_clock -name core_clk -period {core} [get_ports core_clk]
create_clock -name wck      -period {wck} [get_ports wck]
create_clock -name rck      -period {wck} [get_ports rck]
create_clock -name pll_ref_clk -period {ref} [get_ports pll_ref_clk]
create_clock -name pll_fb_clk  -period {ref} [get_ports pll_fb_clk]
create_clock -name dcc_smp_clk -period {smp} [get_ports dcc_smp_clk]
# phy_clk: wck / 4 from the divider flop (50 % duty: its falling edge times the CA DDR outputs)
create_generated_clock -name phy_clk -source [get_ports wck] -divide_by 4 [get_pins u_phyclk.g_ff.u_jc.u/Q_N]
set_multicycle_path -setup 3 -end -from [get_clocks phy_clk] -to [get_clocks wck]
set_multicycle_path -hold  2 -end -from [get_clocks phy_clk] -to [get_clocks wck]
# rck4: the rck pulse of every 4th cycle, from the clock gate of hbm3_800g_clkdiv4 (GATED, SKY130)
create_generated_clock -name rck4 -source [get_ports rck] -edges {{1 2 9}} [get_pins u_rck4div.g_icg.u_icg/GCLK]
set_clock_groups -asynchronous -group [get_clocks core_clk] -group [get_clocks {{phy_clk wck}}] -group [get_clocks {{rck rck4}}] -group [get_clocks pll_ref_clk] -group [get_clocks pll_fb_clk] -group [get_clocks dcc_smp_clk]
set_false_path -from [get_ports {{core_rst_n phy_rst_n train_start}}]
''')


# small test block: 8 DDR output registers (checks of the clock tree tool)
BLOCKS['oddr8'] = dict(top='oddr8', src='rtl/phy/hbm3_phy_ddr_io.sv /tmp/claude-0/oddr8/oddr8.sv', inc='rtl/hbm3_800g rtl/phy',
                       util=30, clk_nets=None, wck=5.0, sdc='create_clock -name wck -period {wck} [get_ports wck]\n')


def sdc_text(B, scale):
    w = B['wck'] * scale
    k = w / 0.217391              # ASAP7 periods (ns) of the channel SDC -> this block
    return B['sdc'].format(wck='%.4f' % w, ck='%.4f' % (4 * w), ckwin='%.4f' % (0.78 * w),
                           core='%.4f' % (0.400 * k), ref='%.4f' % (3.47826 * k), smp='%.4f' % (0.800 * k))


SYNTH_SKIP = re.compile(r'sky130_fd_sc_hd__(probe|lpflow|dly|clkdly|s?e?d[fl]|sdl|ebuf|einv|macro|conb|diode|decap|fill|tap|bufbuf|bufinv|clk|.*_0$|ha_|fa_|fah)')


def filter_lib(src, dst):
    """Liberty for the logic mapper: without the cells the tools must not pick
    (delay cells, clock cells, low-power cells, probes) and without the flops
    (those are mapped before, by dfflibmap, from the full library)."""
    txt = open(src).read()
    o, i = [], 0
    for m in re.finditer(r'^\s*cell\s*\(\s*"?([\w]+)"?\s*\)\s*\{', txt, re.M):
        if m.start() < i:
            continue
        depth, j = 0, m.end() - 1
        while True:
            c = txt[j]
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    break
            j += 1
        o.append(txt[i:m.start()])
        if not SYNTH_SKIP.match(m.group(1)):
            o.append(txt[m.start():j + 1])
        i = j + 1
    o.append(txt[i:])
    open(dst, 'w').write(''.join(o))


def synth(a, B):
    out = lambda n: os.path.join(a.outdir, n)
    period_ps = B['wck'] * a.scale * 1000
    inc = ' '.join('-I%s' % os.path.join(REPO, i) for i in B['inc'].split())
    src = ' '.join(os.path.join(REPO, s) for s in ['rtl/tech/sky130_shim.v'] + B['src'].split())
    lib = out('synth_cells.lib')
    filter_lib(LIB['tt'], lib)
    ys = '''
read_liberty -lib -ignore_miss_dir -setattr blackbox {full}
read_verilog -sv -DSYNTHESIS -DSKY130 -DASAP7_STDCELLS_DEFINED {inc} {src}
{chparam}hierarchy -check -top {top}
synth -top {top}
opt -purge
techmap -map {negmap}
dfflibmap -liberty {full}
opt
abc -liberty {lib} -D {per:.0f} -constr {constr}
# flattened only after mapping: the per-lane copies of the strobe and reset
# flops (separate instances of hbm3_dram_ff) must not be merged into one
# flop by opt_merge (a flat netlist had one flop driving all 80 lanes)
setattr -mod -unset keep_hierarchy
flatten
opt_clean -purge
setundef -zero
hilomap -hicell sky130_fd_sc_hd__conb_1 HI -locell sky130_fd_sc_hd__conb_1 LO
splitnets
opt_clean -purge
check
stat -liberty {full}
write_verilog -noattr -noexpr -nohex -nodec {net}
'''.format(chparam=''.join('chparam -set %s %d %s\n' % (k, v, B['top']) for k, v in B.get('params', {}).items()), lib=lib, full=LIB['tt'], negmap=out('negff.v'), inc=inc, src=src, top=B['top'], per=period_ps, constr=out('abc.constr'), net=out('netlist.vg'))
    # falling-edge flops as real falling-edge cells (the library has them only
    # with a reset pin, tied off here), not as a rising-edge flop behind a
    # shared clock inverter
    open(out('negff.v'), 'w').write('''module \\$_DFF_N_ (input D, C, output Q);
  sky130_fd_sc_hd__dfrtn_1 _TECHMAP_REPLACE_ (.CLK_N(C), .D(D), .RESET_B(1'b1), .Q(Q));
endmodule
''')
    open(out('abc.constr'), 'w').write('set_driving_cell sky130_fd_sc_hd__buf_1\nset_load 0.02\n')
    open(out('synth.ys'), 'w').write(ys)
    r = subprocess.run(['yosys', '-q', '-l', out('synth.log'), '-s', out('synth.ys')], capture_output=True, text=True)
    log = open(out('synth.log')).read()
    if r.returncode:
        print(log[-3000:], r.stderr[-2000:])
        sys.exit(1)
    m = re.findall(r'Number of cells:\s+(\d+)|^\s*(\d+)\s+cells\b', log, re.M)
    ar = re.findall(r"Chip area for (?:top )?module.*?:\s+([\d.]+)", log)
    cells_val = int(m[-1][0] or m[-1][1]) if m else None
    res = dict(block=a.block, top=B['top'], cells=cells_val,
               cell_area_um2=float(ar[-1]) if ar else None, abc_target_ps=period_ps)
    json.dump(res, open(out('synth.json'), 'w'), indent=1)
    print(json.dumps(res, indent=1))
    for w in re.findall(r'^Warning:.*', log, re.M)[:15]:
        print(w)
    # a non-constant async reset value makes yosys drop the register (die22 r4: every macro row
    # select became a constant, docs/SEAM_AUDIT.md F8); stop here instead of routing such a netlist
    bad = re.findall(r'^Warning: Async reset value .* is not constant', log, re.M)
    if bad:
        print('SYNTH FAIL: %d registers with a non-constant async reset value' % len(bad))
        sys.exit(1)
    if B.get('macros'):
        if subprocess.run([sys.executable, os.path.join(REPO, 'scripts', 'die', 'macro_tie_check.py'),
                           out('netlist.vg'), out('macro_tie_check.txt')]).returncode:
            sys.exit(1)


_KEEP = []


_MACRO_ANTENNA_SRC = {
    'dram_macro_16x16x576': ('netlists/sky130/dram_macro/dram_macro_16x16x576_hier.spice.gz', 'dram_macro_16x16x576'),
    'sst_out': ('netlists/sky130/phy_analog/sst_out_lvs.spice', 'sst_out'),
    'ct_rx': ('netlists/sky130/phy_analog/ct_rx_lvs.spice', 'ct_rx'),
}


def _antenna_aware_sc_lef(cache_dir, tie_diff=0.0225):
    """Add ANTENNADIFFAREA on sky130_fd_sc_hd__conb_1 HI/LO (SEAM_AUDIT F32) so OpenROAD antenna repair
    models the tie cell's tap-diffusion rail connection accurately during PnR."""
    dst = os.path.join(cache_dir, 'sky130_fd_sc_hd_merged_ant.lef')
    if os.path.exists(dst):
        return dst
    os.makedirs(cache_dir, exist_ok=True)
    out, cell = [], None
    for line in open(os.path.join(SKY, 'lef', 'sky130_fd_sc_hd_merged.lef')):
        out.append(line)
        tok = line.split()
        if tok[:1] == ['MACRO']:
            cell = tok[1]
        elif tie_diff > 0 and cell == 'sky130_fd_sc_hd__conb_1' and tok[:2] in (['PIN', 'HI'], ['PIN', 'LO']):
            out.append('    ANTENNADIFFAREA %.4f ;\n' % tie_diff)
    open(dst, 'w').writelines(out)
    return dst


def _antenna_aware_macro_lef(cache_dir, m):
    """Inject ANTENNAGATEAREA from the macro's LVS netlist into its LEF (SEAM_AUDIT F32) so
    repair_antennas inserts diodes on nets driving macro gate inputs during PnR."""
    src_lef = os.path.join(REPO, m['lef'])
    spec = _MACRO_ANTENNA_SRC.get(m['name'])
    if not spec or os.environ.get('SKY_NO_MACRO_ANTENNA_LEF'):
        return src_lef
    sp_rel, top_sub = spec
    sp_abs = os.path.join(REPO, sp_rel)
    if not os.path.exists(sp_abs):
        return src_lef
    os.makedirs(cache_dir, exist_ok=True)
    dst = os.path.join(cache_dir, os.path.basename(m['lef']))
    if not os.path.exists(dst) or os.path.getmtime(dst) < max(os.path.getmtime(src_lef), os.path.getmtime(sp_abs)):
        subprocess.run([sys.executable, os.path.join(REPO, 'scripts', 'die', 'macro_antenna_lef.py'),
                        sp_abs, top_sub, src_lef, dst], check=True)
    return dst


def load(o, corner, top=None, netlist=None, odb=None, deff=None, macros=()):
    tech = o.Tech()
    tech.readLef(os.path.join(SKY, 'lef', 'sky130_fd_sc_hd.tlef'))
    ant_cache = os.path.join(REPO, 'build', 'antenna_lefs')
    # die35: model conb_1 physical tap-diffusion ANTENNADIFFAREA (0.0225 um2, Magic SPICE verified)
    # alongside macro ANTENNAGATEAREA so repair_antennas fixes all real gate/macro antennas cleanly
    # without attempting to place diodes inside rowless perimeter sst_out pockets (DPL-0034/GRT-0243).
    if macros and not os.environ.get('SKY_NO_MACRO_ANTENNA_LEF'):
        tech.readLef(_antenna_aware_sc_lef(ant_cache))
    else:
        tech.readLef(os.path.join(SKY, 'lef', 'sky130_fd_sc_hd_merged.lef'))
    seen_lef = set()
    for m in macros:                       # hard macros: abstract (LEF) and pin timing (Liberty)
        if m['name'] not in seen_lef:
            tech.readLef(_antenna_aware_macro_lef(ant_cache, m))
            seen_lef.add(m['name'])
    d = o.Design(tech)
    _KEEP.append(tech)
    if corner == 'all':
        # all three corners at once: timing repair sees setup and hold in every corner
        d.evalTclString('define_corners ss tt ff')
        for c in ('ss', 'tt', 'ff'):
            d.evalTclString('read_liberty -corner %s %s' % (c, LIB[c]))
            seen_lib = set()
            for m in macros:
                if m['name'] not in seen_lib:
                    d.evalTclString('read_liberty -corner %s %s' % (c, os.path.join(REPO, m['lib'].format(c=c))))
                    seen_lib.add(m['name'])
    else:
        tech.readLiberty(LIB[corner])
        seen_lib = set()
        for m in macros:
            if m['name'] not in seen_lib:
                tech.readLiberty(os.path.join(REPO, m['lib'].format(c=corner)))
                seen_lib.add(m['name'])
    if deff:
        d.evalTclString('read_def %s' % deff)
    elif odb:
        d.readDb(odb)
    else:
        d.readVerilog(netlist)
        d.link(top)
    return d


def place_at(d, inst, at, orient='R0', status='FIRM'):
    """instance with the lower left corner of its placed bounding box at 'at' (um)"""
    inst.setOrient(orient)
    inst.setLocation(0, 0)
    bb = inst.getBBox()
    inst.setLocation((d.micronToDBU(at[0]) - bb.xMin()) // 10 * 10, (d.micronToDBU(at[1]) - bb.yMin()) // 10 * 10)
    inst.setPlacementStatus(status)


def tcl_logger(d):
    def run(cmd):
        print('>> ' + cmd.strip().split('\n')[0][:150], flush=True)
        return d.evalTclString(cmd)
    return run


def num(s):
    m = re.search(r'-?\d+\.?\d*(?:[eE][-+]?\d+)?', s or '')
    return float(m.group(0)) if m else None


def margins(t, clocks):
    for c in clocks:
        t('set_clock_uncertainty -setup %g [get_clocks %s]' % (MARGIN['setup'], c))
        t('set_clock_uncertainty -hold %g [get_clocks %s]' % (MARGIN['hold'], c))
    t('set_timing_derate -late %g' % MARGIN['late'])
    t('set_timing_derate -early %g' % MARGIN['early'])


# Signals on met1-met5 (SKY_SIG_TOP to change). The detailed router leaves
# short met3 pieces between a met2->met3 and a met3->met4 via that break the
# met3 minimum area (0.24 um2, rule m3.6): 315 in the DRAM block. They are
# completed in the GDS (scripts/sky130_drc.sh, scripts/klayout_minarea.py).
# Signals on met1-met3 avoid them but leave 34 antenna violations.
def set_rc(t):
    t('source %s' % os.path.join(PLAT, 'setRC.tcl'))
    t('set_routing_layers -signal met1-%s -clock met3-met5' % os.environ.get('SKY_SIG_TOP', 'met5'))
    t('set_global_routing_layer_adjustment met1-met5 0.2')


def report(t, a, clocks, out, tag, extra=None):
    res = dict(corner=a.corner, scale=a.scale, post_layout=bool(a.post), margins=MARGIN, setup={}, hold={})
    for c in clocks:
        for mm, key in (('max', 'setup'), ('min', 'hold')):
            s = t('set p [find_timing_paths -path_delay %s -group_path_count 1 -path_group %s];'
                  'if {[llength $p]} {sta::format_time [[lindex $p 0] slack] 4} else {set x none}' % (mm, c))
            res[key][c] = None if s == 'none' else float(s)
    t('report_checks -path_delay max -group_count 3 -format full_clock_expanded -fields {slew cap fanout} > %s'
      % out('timing_%s_setup.rpt' % tag))
    t('report_checks -path_delay min -group_count 3 -format full_clock_expanded > %s' % out('timing_%s_hold.rpt' % tag))
    # every violating setup endpoint, one line each (for sorting them by register)
    t('report_checks -path_delay max -group_count 5000 -endpoint_count 1 -format end -slack_max 0 > %s' % out('timing_%s_setup_ends.rpt' % tag))
    res['worst_ns'] = dict(setup=num(t('sta::format_time [sta::worst_slack_cmd max] 4')),
                           hold=num(t('sta::format_time [sta::worst_slack_cmd min] 4')))
    res['setup_violations'] = int(num(t('sta::endpoint_violation_count max')) or 0)
    res['hold_violations'] = int(num(t('sta::endpoint_violation_count min')) or 0)
    t('report_check_types -max_slew -max_capacitance -max_fanout -violators > %s' % out('drv_%s.rpt' % tag))
    # the DRV report counted (die25: 819 max-slew violators, up to 5.6 ns, in a report no check
    # read; docs/SEAM_AUDIT.md F12)
    drv, sec = dict(max_slew=0, max_capacitance=0, max_fanout=0), None
    worst = 0.0
    for line in open(out('drv_%s.rpt' % tag)):
        m = re.match(r'max (slew|capacitance|fanout)', line)
        if m:
            sec = 'max_' + m.group(1)
        elif sec and 'VIOLATED' in line:
            drv[sec] += 1
            if sec == 'max_slew':
                worst = max(worst, float(line.split()[2]))
    drv['worst_slew_ns'] = worst
    res['drv'] = drv
    if 'ck' in clocks and 'wck' in clocks:
        # CK at the wck phase sampler (docs/SEAM_AUDIT.md F18): its own slacks, 0.5 ns of
        # uncertainty included; sign-off asks for >= 1 ns on both
        cw = {}
        for mm, key in (('max', 'setup'), ('min', 'hold')):
            s_ = t('set p [find_timing_paths -path_delay %s -from [get_clocks ck] -to [get_clocks wck]];'
                   'if {[llength $p]} {sta::format_time [[lindex $p 0] slack] 4} else {set x none}' % mm)
            cw[key] = None if s_ == 'none' else float(s_)
        res['ck_to_wck'] = cw
        t('report_checks -path_delay min_max -from [get_clocks ck] -to [get_clocks wck] -format full_clock_expanded '
          '-fields {slew cap} > %s' % out('timing_%s_ck_wck.rpt' % tag))
    t('report_checks -unconstrained -path_delay max -group_count 1 > /dev/null')
    if extra:
        res.update(extra)
    json.dump(res, open(out('sta_%s.json' % tag), 'w'), indent=1)
    print(json.dumps(res, indent=1))
    return res


def sta(a, B):
    import openroadpy as o
    out = lambda n: os.path.join(a.outdir, n)
    if a.post:
        d = load(o, a.corner, odb=out('%s.odb' % a.block), macros=B.get('macros', ()))
    else:
        d = load(o, a.corner, B['top'], out('netlist.vg'), macros=B.get('macros', ()))
    t = tcl_logger(d)
    open(out('design_%s.sdc' % a.corner), 'w').write(sdc_text(B, a.scale))
    t('read_sdc %s' % out('design_%s.sdc' % a.corner))
    clocks = t('join [lmap c [all_clocks] {get_name $c}] " "').split()
    margins(t, clocks)
    extra = {}
    tag = a.corner + ('_post' if a.post else '_pre')
    if a.post:
        t('set_propagated_clock [all_clocks]')
        t('read_spef %s' % out('%s.spef' % a.block))
        t('report_clock_skew > %s' % out('skew_%s.rpt' % tag))
        if a.power:
            t('source %s' % os.path.join(PLAT, 'global_connect.tcl'))
            t('global_connect')
            for _inst in d.getBlock().getInsts():
                if _inst.getMaster().isBlock():
                    for _pn in ('VPP', 'VNWL', 'VBLP', 'VPL', 'VDD', 'VSS', 'VDDQ'):
                        _it = _inst.findITerm(_pn)
                        _nt = d.getBlock().findNet(_pn)
                        if _it is not None and _nt is not None and _it.getNet() is None:
                            _it.connect(_nt)
            t('set_power_activity -input -activity 0.2')
            t('report_power > %s' % out('power_%s.rpt' % tag))
            m = re.search(r'^Total\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)', open(out('power_%s.rpt' % tag)).read(), re.M)
            if m:
                extra['power_W'] = dict(internal=float(m.group(1)), switching=float(m.group(2)),
                                        leakage=float(m.group(3)), total=float(m.group(4)))
            t('set_pdnsim_net_voltage -net VDD -voltage %g' % VDD[a.corner])
            sys.stdout.flush()
            fd, keep = os.open(out('irdrop_%s.rpt' % tag), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644), os.dup(1)
            os.dup2(fd, 1)
            try:
                d.evalTclString('analyze_power_grid -net VDD')
            finally:
                os.dup2(keep, 1); os.close(fd); os.close(keep)
            ir = open(out('irdrop_%s.rpt' % tag)).read()
            extra['ir_drop'] = {}
            for k, pat in (('worst_V', r'Worstcase IR drop\s*:\s*(\S+)'), ('average_V', r'Average IR drop\s*:\s*(\S+)'),
                           ('worst_pct', r'Percentage drop\s*:\s*(\S+)')):
                m = re.search(pat, ir)
                if m:
                    extra['ir_drop'][k] = num(m.group(1))
    report(t, a, clocks, out, tag, extra)


def _remove_all_fillers(d, t):
    # every filler out (remove_fillers leaves the decap fillers, which are not of class FILLCELL:
    # detailed placement then failed on them, DPL-0034), no padding
    odb_ = sys.modules['src.odb.odb']
    fill = [i for i in d.getBlock().getInsts() if i.getName().startswith('FILLER_')]
    for i in fill:
        odb_.dbInst_destroy(i)
    print('eco: %d fillers removed' % len(fill))
    t('set_placement_padding -global -left 0 -right 0')


def _post_rsz(d, blk, t, B):
    # buffers the repair placed on the straight line across a macro, legalised to both of its
    # sides: the block's hook puts buffers around the macro instead (die26: 4.4 mm nets, F12)
    if B.get('post_rsz'):
        B['post_rsz'](d, blk, t)
        t('detailed_placement')


def _repair_design(d, B):
    # an error of the repair (e.g. RSZ-0090, a load no buffer can drive) ends the command for the
    # whole design without a failure of the script: the first die was routed without any repair.
    # A margin on slew / cap: the routed nets are longer than the placement estimate (die26:
    # 1.55 ns against 1.5 after routing)
    r = _capture(d, 'repair_design' + (' -max_wire_length %g' % B['max_wire'] if B.get('max_wire') else '')
                 + (' -slew_margin %d -cap_margin %d' % (B['drv_margin'], B['drv_margin']) if B.get('drv_margin') else ''))
    if 'ERROR' in r:
        sys.exit('repair_design failed: ' + r.strip().splitlines()[-1])


def _capture(d, cmd):
    # output of a command that only prints to the tool's log
    import tempfile
    sys.stdout.flush()
    f = tempfile.NamedTemporaryFile(delete=False)
    sys.stderr.flush()
    keep, keep2 = os.dup(1), os.dup(2)
    os.dup2(f.fileno(), 1)
    os.dup2(f.fileno(), 2)          # errors too, wherever the tool's logger writes them
    try:
        d.evalTclString(cmd)
    finally:
        os.dup2(keep, 1); os.close(keep)
        os.dup2(keep2, 2); os.close(keep2)
    txt = open(f.name).read()
    os.unlink(f.name)
    print(txt, end='', flush=True)
    return txt


def pnr(a, B):
    import openroadpy as o
    out = lambda n: os.path.join(a.outdir, n)
    if a.antenna_eco:
        # more antenna rounds on the routed design (<block>.odb): diodes, then
        # the router continues from the existing routes
        d = load(o, 'tt', odb=out('%s.odb' % a.block), macros=B.get('macros', ()))
        t = tcl_logger(d)
        n0 = int(num(open(out('pnr_cells0.txt')).read()))
        set_rc(t)
        _remove_all_fillers(d, t)            # room for the diodes
        _checked(d, 'global_route -congestion_iterations 50 -congestion_report_file %s' % out('congestion.rpt'))
        _route_and_finish(a, B, d, t, out, n0, rounds=a.antenna_eco, first_route=False)
        return
    if a.refill:
        # the fillers of the routed design replaced (B['fillers']); no other change
        d = load(o, 'tt', odb=out('%s.odb' % a.block), macros=B.get('macros', ()))
        t = tcl_logger(d)
        _remove_all_fillers(d, t)
        t('filler_placement {%s}' % B.get('fillers', FILLERS))
        t('check_placement')
        t('source %s' % os.path.join(PLAT, 'global_connect.tcl'))
        t('global_connect')
        for _inst in d.getBlock().getInsts():
            if _inst.getMaster().isBlock():
                for _pn in ('VPP', 'VNWL', 'VBLP', 'VPL', 'VDD', 'VSS', 'VDDQ'):
                    _it = _inst.findITerm(_pn)
                    _nt = d.getBlock().findNet(_pn)
                    if _it is not None and _nt is not None and _it.getNet() is None:
                        _it.connect(_nt)
        d.writeDb(out('%s.odb' % a.block))
        d.writeDef(out('%s.def' % a.block))
        t('write_verilog %s' % out('%s_pnr.vg' % a.block))
        print('refill: fillers replaced (%s)' % B.get('fillers', FILLERS))
        return
    if a.timing_eco:
        # timing + DRV + CK->WCK ECO on the routed design (<block>.def): loading DEF with the fresh
        # bare SC LEF + macro gate-area LEFs ensures repair_antennas sees every macro tie-0 net too.
        deff = out('%s.def' % a.block)
        d = load(o, 'all', deff=deff if os.path.exists(deff) else None,
                 odb=None if os.path.exists(deff) else out('%s.odb' % a.block),
                 macros=B.get('macros', ()))
        t = tcl_logger(d)
        t('set_thread_count %d' % a.threads)
        n0 = int(num(open(out('pnr_cells0.txt')).read()))
        t('read_sdc %s' % out('design_pnr.sdc'))
        margins(t, t('join [lmap c [all_clocks] {get_name $c}] " "').split())
        t('set_dont_use {%s}' % DONT_USE)
        t('set_propagated_clock [all_clocks]')
        set_rc(t)
        if B.get('dont_touch_nets'):
            t('set_dont_touch [get_nets {%s}]' % B['dont_touch_nets'])
        if B.get('fixed_drv_pins'):
            t('set_dont_touch [get_nets -of_objects [get_pins -hierarchical {%s}]]' % B['fixed_drv_pins'])
        # die35: match updated rtl/tech/sky130_shim.v hbm3_ck_dly (ui1=clkinv_4, gb[3]=clkdlybuf4s25_1)
        blk = d.getBlock()
        if blk.findInst('u_core.u_dig.u_wctl.u_ckd.ui1') is not None:
            t('replace_cell u_core.u_dig.u_wctl.u_ckd.ui0 sky130_fd_sc_hd__clkinv_4')
            t('replace_cell u_core.u_dig.u_wctl.u_ckd.ui1 sky130_fd_sc_hd__clkinv_4')
        if blk.findInst('u_core.u_dig.u_wctl.u_ckd.gb[3].ub') is not None:
            t('replace_cell u_core.u_dig.u_wctl.u_ckd.gb\\[3\\].ub sky130_fd_sc_hd__clkdlybuf4s25_1')
        if B.get('fixed_cells'):
            t('set_dont_touch [get_cells -hierarchical {%s}]' % B['fixed_cells'])
        odb_ = sys.modules['src.odb.odb']
        _remove_all_fillers(d, t)
        _checked(d, 'global_route -congestion_iterations 50 -congestion_report_file %s' % out('congestion.rpt'))
        t('estimate_parasitics -global_routing')
        t('read_spef %s' % out('%s.spef' % a.block))
        _repair_design(d, B)
        t('repair_timing -setup -hold -setup_margin %g -hold_margin %g -max_buffer_percent 50' % (a.setup_margin, a.hold_margin))
        t('detailed_placement')
        _post_rsz(d, blk, t, B)
        t('check_placement')
        # the signal routes cleared and routed again from scratch: the repair moves cells and
        # merges / splits nets, and the router continuing from the old routes read them as
        # non-orthogonal wires (DRT-1010)
        nw = 0
        for n in d.getBlock().getNets():
            if n.isSpecial():
                continue
            w = n.getWire()
            if w is not None:
                odb_.dbWire_destroy(w)
                nw += 1
        print('timing eco: routes of %d nets cleared' % nw)
        # written for a separate routing run (pnr --from-grt): repair and routing together took
        # longer than one background job may run (2 h)
        d.writeDb(out('%s_grt.odb' % a.block))
        print('timing eco: wrote %s, route it with pnr --from-grt' % out('%s_grt.odb' % a.block))
        return
    if a.from_grt:
        # detailed routing only: one Liberty corner, no timing graph (the
        # channel's routing needs most of the machine's memory)
        d = load(o, 'all' if a.grt_repair else 'tt', odb=out('%s_grt.odb' % a.block), macros=B.get('macros', ()))
        t = tcl_logger(d)
        t('set_thread_count %d' % a.threads)
        n0 = int(num(open(out('pnr_cells0.txt')).read()))
        set_rc(t)
        _checked(d, 'global_route -congestion_iterations 50 -congestion_report_file %s' % out('congestion.rpt'))
        if a.grt_repair:
            # one more timing repair on the global routes, with the margins of this call (the
            # detailed routes of a first run left -0.13 ns setup / -0.15 ns hold): then routed
            t('read_sdc %s' % out('design_pnr.sdc'))
            margins(t, t('join [lmap c [all_clocks] {get_name $c}] " "').split())
            t('set_dont_use {%s}' % DONT_USE)
            t('set_propagated_clock [all_clocks]')
            t('estimate_parasitics -global_routing')
            t('repair_timing -setup -hold -setup_margin %g -hold_margin %g -max_buffer_percent 50' % (a.setup_margin, a.hold_margin))
            t('detailed_placement')
            t('check_placement')
            _checked(d, 'global_route -congestion_iterations 50 -congestion_report_file %s' % out('congestion.rpt'))
        t('repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 30')
        t('detailed_placement')
        _checked(d, 'global_route -congestion_iterations 50 -congestion_report_file %s' % out('congestion.rpt'))
        _route_and_finish(a, B, d, t, out, n0)
        return
    d = load(o, 'all', B['top'], out('netlist.vg'), macros=B.get('macros', ()))
    t = tcl_logger(d)
    t('set_thread_count %d' % a.threads)
    open(out('design_pnr.sdc'), 'w').write(sdc_text(B, a.scale))
    t('read_sdc %s' % out('design_pnr.sdc'))
    clocks = t('join [lmap c [all_clocks] {get_name $c}] " "').split()
    margins(t, clocks)
    n0 = int(t('llength [get_cells -hierarchical *]'))
    open(out('pnr_cells0.txt'), 'w').write(str(n0))
    t('set_dont_use {%s}' % DONT_USE)
    fp = d.getFloorplan()
    cm = B.get('core_margin', 10.0)
    sp = d.micronToDBU(cm)
    if B.get('die'):
        # fixed die (a core inside a pad ring): the utilisation and aspect ratio that give it
        # (instance area including the hard macros over the core area), core 10 um inside
        x0, y0, x1, y1 = B['die']
        area = 0
        for inst in d.getBlock().getInsts():
            mst = inst.getMaster()
            area += mst.getWidth() * mst.getHeight()
        area /= d.getBlock().getDbUnitsPerMicron() ** 2
        cw, ch = x1 - x0 - 2 * cm, y1 - y0 - 2 * cm
        fp.initFloorplan(100.0 * area / (cw * ch), ch / cw, sp, sp, sp, sp, fp.findSite('unithd'))
    else:
        fp.initFloorplan(float(B['util']), 1.0, sp, sp, sp, sp, fp.findSite('unithd'))
    dbtech = d.getTech().getDB().getTech()
    for ln in open(os.path.join(PLAT, 'make_tracks.tcl')):
        m = re.match(r'make_tracks (\w+) -x_offset (\S+) -x_pitch (\S+) -y_offset (\S+) -y_pitch (\S+)', ln)
        if m and dbtech.findLayer(m.group(1)):
            fp.makeTracks(dbtech.findLayer(m.group(1)), *[d.micronToDBU(float(v)) for v in m.groups()[1:]])
    blk = d.getBlock()
    for m in B.get('macros', ()):
        if 'at' in m:                      # fixed position (um, lower left) and orientation
            inst = blk.findInst(m['inst'])
            if inst is None:
                inst = next((i for i in blk.getInsts() if i.getName().replace('\\', '') == m['inst']), None)
            assert inst is not None, 'macro instance not found: %s' % m['inst']
            place_at(d, inst, m['at'], m.get('orient', 'R0'))
    if B.get('fixed_io'):
        B['fixed_io'](d, blk, t)              # instances and pins at fixed positions (die block)
    else:
        t('place_pins -hor_layers met3 -ver_layers met2')
    t('tapcell -distance 14 -tapcell_master sky130_fd_sc_hd__tapvpwrvgnd_1' +
      (' -halo_width_x 10 -halo_width_y 10' if B.get('macros') else ''))
    t('source %s' % os.path.join(PLAT, 'global_connect.tcl'))
    for m in B.get('macros', ()):
        pat = re.escape(m['inst']) if '[' in m['inst'] else m['inst']
        for net in m.get('supplies', ()):      # the macro's own supplies: nets of their own (to pads)
            t('add_global_connection -net {%s} -inst_pattern {%s} -pin_pattern {^%s$} -power' % (net, pat, net))
    t('global_connect')
    # Direct OpenDB fallback for escaped-bracket multi-tile macro supplies (VPP/VNWL/VBLP/VPL)
    for _inst in d.getBlock().getInsts():
        if _inst.getMaster().isBlock():
            for _pn in ('VPP', 'VNWL', 'VBLP', 'VPL', 'VDD', 'VSS', 'VDDQ'):
                _it = _inst.findITerm(_pn)
                _nt = d.getBlock().findNet(_pn)
                if _it is not None and _nt is not None and _it.getNet() is None:
                    _it.connect(_nt)
    t('source %s' % os.path.join(PLAT, B.get('pdn', 'pdn.tcl')))
    t('pdngen')
    if B.get('power_hook'):
        B['power_hook'](d, blk, t)            # special wires: supplies of the die block
    if a.stop == 'pdn':
        # for analysis: the floorplan with its power grid and special wires, before placement
        d.writeDb(out('%s_pdn.odb' % a.block))
        t('write_def %s' % out('%s_pdn.def' % a.block))
        print('stopped after the power grid: %s' % out('%s_pdn.odb' % a.block))
        return
    set_rc(t)
    if B.get('dont_touch_nets'):
        # analog nets (pads, reference): no buffers, no resizing on them
        t('set_dont_touch [get_nets {%s}]' % B['dont_touch_nets'])
    if B.get('protect_clock_pins'):
        t('set_dont_touch [get_nets -of_objects [get_pins {%s}]]' % B['protect_clock_pins'])
    if B.get('fixed_drv_pins'):
        # loads no buffer brings under the slew limit (the macro's control lines): their drivers
        # are fixed in the netlist; left to the repair they stop it for the whole design (RSZ-0090)
        t('set_dont_touch [get_nets -of_objects [get_pins -hierarchical {%s}]]' % B['fixed_drv_pins'])
    if B.get('fixed_cells'):
        t('set_dont_touch [get_cells -hierarchical {%s}]' % B['fixed_cells'])
    t('global_placement -density %g -pad_left 2 -pad_right 2%s%s' % (a.density, ' -timing_driven' if B.get('timing_driven') else '',
                                                                        B.get('gpl_opts', '')))
    if B.get('post_gpl'):
        B['post_gpl'](d, blk, t)              # cells moved by the floorplan after global placement
    t('estimate_parasitics -placement')
    # long wires (a die core of several mm): buffered every max_wire um
    _repair_design(d, B)
    t('set_placement_padding -global -left 1 -right 1')
    t('detailed_placement')
    _post_rsz(d, blk, t, B)
    if B.get('protect_clock_pins'):
        t('unset_dont_touch [get_nets -of_objects [get_pins {%s}]]' % B['protect_clock_pins'])
    if B.get('clk_net_pins'):
        t('unset_dont_touch [get_nets -of_objects [get_pins {%s}]]' % B['clk_net_pins'])
    cn = ('-clk_nets {%s} ' % B['clk_nets'] if B.get('clk_nets') else '')
    if B.get('clk_net_pins'):
        names = t('join [lmap n [get_nets -of_objects [get_pins {%s}]] {get_full_name $n}] " "' % B['clk_net_pins']).split()
        # database names: the brackets of bus bits escaped
        cn = '-clk_nets {%s} ' % ' '.join(n.replace('[', '\\[').replace(']', '\\]') for n in names)
    if B.get('fixed_cells'):
        # the clock tree connects its leaves to the first cell of a fixed chain (die28: CTS stopped
        # with ODB-0370 on the dont_touch cell and left the trees unfinished, WNS -43 ns)
        t('unset_dont_touch [get_cells -hierarchical {%s}]' % B['fixed_cells'])
    # any error aborts (the ODB-0370 above did not reach the return value of t())
    _checked(d, 'clock_tree_synthesis ' + cn +
      '-root_buf sky130_fd_sc_hd__clkbuf_16 -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8 sky130_fd_sc_hd__clkbuf_16} '
      '-sink_clustering_enable ' + B.get('cts_opts', ''))
    if B.get('fixed_cells'):
        t('set_dont_touch [get_cells -hierarchical {%s}]' % B['fixed_cells'])
    t('set_propagated_clock [all_clocks]')
    if B.get('max_wire'):
        t('repair_clock_nets -max_wire_length %d' % B['max_wire'])
    else:
        t('repair_clock_nets')
    t('detailed_placement')
    t('estimate_parasitics -placement')
    if a.stop == 'cts':
        # for analysis: the placed design with its clock tree, before timing repair
        d.writeDb(out('%s_cts.odb' % a.block))
        print('stopped after the clock tree: %s' % out('%s_cts.odb' % a.block))
        return
    t('repair_timing -setup -hold -setup_margin %g -hold_margin %g -max_buffer_percent 50' % (a.setup_margin, a.hold_margin))
    t('detailed_placement')
    _post_rsz(d, blk, t, B)
    t('check_placement')
    d.writeDb(out('%s_cts.odb' % a.block))
    _checked(d, 'global_route -congestion_iterations 50 -congestion_report_file %s' % out('congestion.rpt'))
    for it in range(1):
        t('estimate_parasitics -global_routing')
        if B.get('max_wire'):
            # the routes are longer than the placement estimate: long wires buffered again
            _repair_design(d, B)
        t('repair_timing -setup -hold -setup_margin %g -hold_margin %g -max_buffer_percent 50' % (a.setup_margin, a.hold_margin))
        t('detailed_placement')
        _post_rsz(d, blk, t, B)
        _checked(d, 'global_route -congestion_iterations 50 -congestion_report_file %s' % out('congestion.rpt'))
    t('repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 30')
    t('detailed_placement')
    _checked(d, 'global_route -congestion_iterations 50 -congestion_report_file %s' % out('congestion.rpt'))
    # checkpoint: detailed routing of the channel needs most of the machine's
    # memory (killed at 12.4 GB with 4 threads); --from-grt continues from here
    d.writeDb(out('%s_grt.odb' % a.block))
    _route_and_finish(a, B, d, t, out, n0)


def _checked(d, cmd):
    # a router run whose errors only reach the log: the Tcl call returns normally after an
    # [ERROR DRT-*] (die27c ECO: DRT-1010 stopped the router at 10 % of iteration 0, the flow
    # went on and wrote a database with the ECO's 12 nets unrouted and a clean pnr.json)
    print('>> ' + cmd[:150], flush=True)
    log = _capture(d, cmd)          # echoed to the log by _capture
    err = [l for l in log.splitlines() if l.startswith('[ERROR')]
    if err:
        sys.exit('%s: %d error(s), first: %s' % (cmd.split()[0], len(err), err[0]))
    return log


def unrouted_nets(blk):
    """signal nets with two or more pins and no routing in the database"""
    bad = []
    for n in blk.getNets():
        if n.isSpecial() or n.getSigType() in ('POWER', 'GROUND'):
            continue
        if len(n.getITerms()) + len(n.getBTerms()) < 2:
            continue
        if n.getWire() is None:
            bad.append(n.getName())
    return bad


def _route_and_finish(a, B, d, t, out, n0, rounds=4, first_route=True, reroute=False):
    t('set_thread_count %d' % a.threads)
    dr = 'detailed_route -output_drc %s -droute_end_iter %d -verbose 1' % (out('drc.rpt'), a.droute_iter)
    if first_route or reroute:
        _checked(d, dr)
    # antenna repair on the real routes: start with ratio_margin 30 + -iterations 5 so 1-2 rounds suffice
    prev_ant, stalled = None, 0
    for it in range(rounds):
        ant_out = _capture(d, 'check_antennas')
        if 'Found 0 net violations' in ant_out:
            break
        mm = re.search(r'Found (\d+) net violations', ant_out)
        cur_ant = int(mm.group(1)) if mm else None
        if cur_ant is not None and prev_ant is not None and cur_ant >= prev_ant:
            stalled += 1
            if stalled >= 2:
                print('antenna repair stalled at %d violations after %d rounds, stopping loop' % (cur_ant, it))
                break
        else:
            stalled = 0
        prev_ant = cur_ant
        t('repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin %d' % (30 + 5 * it))
        t('detailed_placement -max_displacement {500 500}')
        _checked(d, 'check_placement')
        _checked(d, dr)
    # every signal net routed (the router's DRC count says nothing about nets it never touched)
    bad = unrouted_nets(d.getBlock())
    if bad:
        sys.exit('route: %d signal nets without routing, e.g. %s' % (len(bad), ' '.join(bad[:10])))
    print('route: every signal net routed')
    if not first_route:
        t('remove_fillers')
    # the placement padding of the timing repair (1 um each side) does not hold between fillers:
    # cleared, else check_placement fails its padding check (DPL-0033, a full run from synthesis)
    t('set_placement_padding -global -left 0 -right 0')
    t('filler_placement {%s}' % B.get('fillers', FILLERS))
    t('check_placement')
    # power pins of the cells added after the floorplan (clock tree, repair
    # buffers, diodes, fillers): without this they are unconnected in the
    # database (the cells do touch the rails in the layout)
    t('source %s' % os.path.join(PLAT, 'global_connect.tcl'))
    for m in B.get('macros', ()):
        for net in m.get('supplies', ()):
            t('add_global_connection -net {%s} -inst_pattern {%s} -pin_pattern {^%s$} -power' % (net, m['inst'], net))
    t('global_connect')
    # Direct OpenDB fallback for escaped-bracket multi-tile macro supplies (VPP/VNWL/VBLP/VPL)
    for _inst in d.getBlock().getInsts():
        if _inst.getMaster().isBlock():
            for _pn in ('VPP', 'VNWL', 'VBLP', 'VPL', 'VDD', 'VSS', 'VDDQ'):
                _it = _inst.findITerm(_pn)
                _nt = d.getBlock().findNet(_pn)
                if _it is not None and _nt is not None and _it.getNet() is None:
                    _it.connect(_nt)
    ant = _capture(d, 'check_antennas -report_file %s' % out('antenna.rpt'))
    m = re.search(r'Found (\d+) net violations', ant)
    t('define_process_corner -ext_model_index 0 X')
    t('extract_parasitics -ext_model_file %s' % os.path.join(PLAT, 'rcx_patterns.rules'))
    t('write_spef %s' % out('%s.spef' % a.block))
    n1 = int(t('llength [get_cells -hierarchical *]'))
    blk = d.getBlock()
    core, die = blk.getCoreArea(), blk.getDieArea()
    dbu = blk.getDbUnitsPerMicron()
    drc = open(out('drc.rpt')).read() if os.path.exists(out('drc.rpt')) else ''
    res = dict(block=a.block, top=B['top'], scale=a.scale, repair_corners=['ss', 'tt', 'ff'], cells_netlist=n0, cells_after=n1,
               die_um=[die.dx() / dbu, die.dy() / dbu], core_um=[core.dx() / dbu, core.dy() / dbu],
               utilization_target=B['util'], detailed_route_drc_violations=drc.count('violation type'),
               antenna_net_violations=int(m.group(1)) if m else None)
    d.writeDb(out('%s.odb' % a.block))
    d.writeDef(out('%s.def' % a.block))
    t('write_verilog %s' % out('%s_pnr.vg' % a.block))
    json.dump(res, open(out('pnr.json'), 'w'), indent=1)
    print(json.dumps(res, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('step', choices=['synth', 'sta', 'pnr'])
    ap.add_argument('block', choices=sorted(BLOCKS))
    ap.add_argument('outdir')
    ap.add_argument('--corner', default='ss', choices=['ss', 'tt', 'ff'])
    ap.add_argument('--scale', type=float, default=1.0, help='multiplies every clock period and window')
    ap.add_argument('--post', action='store_true', help='sta: routed design with extracted parasitics')
    ap.add_argument('--power', action='store_true', help='sta --post: also power and IR drop')
    ap.add_argument('--density', type=float, default=0.55)
    ap.add_argument('--setup-margin', type=float, default=0.0)
    ap.add_argument('--hold-margin', type=float, default=0.06, help='pnr: hold slack (ns) to repair to before detailed routing; the detailed routes took up to 20 ps of a 20 ps margin')
    ap.add_argument('--droute-iter', type=int, default=20)
    ap.add_argument('--threads', type=int, default=int(os.environ.get('SKY_THREADS', '4')))
    ap.add_argument('--stop', choices=['pdn', 'cts'], help='pnr: stop after the power grid (<block>_pdn.odb) or the clock tree (<block>_cts.odb)')
    ap.add_argument('--refill', action='store_true', help='pnr: replace the fillers of the routed <block>.odb')
    ap.add_argument('--timing-eco', action='store_true', help='pnr: timing repair on the routed <block>.odb (extracted parasitics), then routed again')
    ap.add_argument('--grt-repair', action='store_true', help='pnr --from-grt: timing repair on the global routes first (all corners)')
    ap.add_argument('--from-grt', action='store_true', help='pnr: continue from <block>_grt.odb (before detailed routing)')
    ap.add_argument('--antenna-eco', type=int, default=0, help='pnr: N more antenna rounds on the routed <block>.odb')
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    dict(synth=synth, sta=sta, pnr=pnr)[a.step](a, BLOCKS[a.block])


if __name__ == '__main__':
    sys.exit(main())
