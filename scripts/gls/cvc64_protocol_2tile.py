#!/usr/bin/env python3
"""Full-protocol (ACT/WR/RD/PRE/re-open/REFab) independent IEEE-1364 $setuphold +
native-INTERCONNECT cross-check of the routed SKY130 die35 netlist using OSS CVC
(cvc64) with a behavioral Verilog-2001 array macro model (protocol + storage checks).

Usage:
  python3 scripts/gls/cvc64_protocol.py build/gls35
"""
import collections
import os
import re
import subprocess
import sys

G = sys.argv[1] if len(sys.argv) > 1 else "build/gls35"
OUT = os.path.join(G, "cvc64_proto")
CVC = os.environ.get("CVC64", "/home/it/eda_tools/bin/cvc64")
os.makedirs(OUT, exist_ok=True)

# 1. Inject $setuphold on every DFF in cells.v
cells = open(os.path.join(G, "cells.v")).read()


def add_sh(m):
    blk = m.group(0)
    if "CLK_N" in blk.split("\n")[0]:
        sh = ("    $setuphold(negedge CLK_N, posedge D, 0, 0, _sh_n);\n"
              "    $setuphold(negedge CLK_N, negedge D, 0, 0, _sh_n);\n")
    else:
        sh = ("    $setuphold(posedge CLK, posedge D, 0, 0, _sh_n);\n"
              "    $setuphold(posedge CLK, negedge D, 0, 0, _sh_n);\n")
    blk = blk.replace("  reg IQ;", "  reg IQ;\n  reg _sh_n;", 1)
    blk = blk.replace("  endspecify", sh + "  endspecify", 1)
    return blk


cells_sh = re.sub(r"module\s+(sky130_fd_sc_hd__df\w+)\b.*?endmodule", add_sh, cells, flags=re.S)
open(os.path.join(OUT, "cells_sh.v"), "w").write(cells_sh)

# 2. Generate zero-tran pure Verilog-2001 behavioral dram_macro_16x16x576 wrapper + model
bb = re.sub(r"\(\*.*?\*\)", "", open("rtl/dram/dram_macro_16x16x576_bb.v").read(), flags=re.S)
mod_hdr = re.search(r"(module\s+dram_macro_16x16x576\s*\(.*?\);)", bb, re.S).group(1)

wlines = ["`timescale 1ns/1ps", mod_hdr]
wlines.append("    wire [255:0] m_in  = {" + ", ".join(f"IN{b}_{r}" for b in range(15, -1, -1) for r in range(15, -1, -1)) + "};")
wlines.append("    wire [255:0] m_inb = {" + ", ".join(f"INB{b}_{r}" for b in range(15, -1, -1) for r in range(15, -1, -1)) + "};")
wlines.append("    wire [15:0]  m_eq  = {" + ", ".join(f"EQ{b}" for b in range(15, -1, -1)) + "};")
wlines.append("    wire [15:0]  m_sae = {" + ", ".join(f"SAE{b}" for b in range(15, -1, -1)) + "};")
wlines.append("    wire [15:0]  m_saeb= {" + ", ".join(f"SAEB{b}" for b in range(15, -1, -1)) + "};")
wlines.append("    wire [15:0]  m_csl = {" + ", ".join(f"CSL{b}" for b in range(15, -1, -1)) + "};")
wlines.append("    wire [575:0] dl_in = {" + ", ".join(f"DL{i}" for i in range(575, -1, -1)) + "};")
wlines.append("    wire [575:0] dlb_in= {" + ", ".join(f"DLB{i}" for i in range(575, -1, -1)) + "};")
wlines.append("    wire         drive, gio_ok;")
wlines.append("    wire [575:0] gio;")
for i in range(576):
    wlines.append(f"    assign DL{i}  = drive ? (gio_ok ? gio[{i}] : 1'bx) : 1'bz;")
    wlines.append(f"    assign DLB{i} = drive ? (gio_ok ? ~gio[{i}] : 1'bx) : 1'bz;")
wlines.append("""    hbm3_dram_macro_model u_model (
        .IN(m_in), .INB(m_inb), .EQ(m_eq), .SAE(m_sae), .SAEB(m_saeb), .CSL(m_csl),
        .GEQ(GEQ), .GSAE(GSAE), .GSAEB(GSAEB), .DSEL(DSEL),
        .DL_IN(dl_in), .DLB_IN(dlb_in), .DRIVE(drive), .GIO_OK(gio_ok), .GIO(gio)
    );
endmodule
""")
open(os.path.join(OUT, "dram_macro_notran.v"), "w").write("\n".join(wlines))

v2k_model = """`timescale 1ns/1ps
module hbm3_dram_macro_model (
    input  wire [255:0] IN,
    input  wire [255:0] INB,
    input  wire [15:0]  EQ,
    input  wire [15:0]  SAE,
    input  wire [15:0]  SAEB,
    input  wire [15:0]  CSL,
    input  wire         GEQ,
    input  wire         GSAE,
    input  wire         GSAEB,
    input  wire         DSEL,
    input  wire [575:0] DL_IN,
    input  wire [575:0] DLB_IN,
    output wire         DRIVE,
    output reg          GIO_OK,
    output reg  [575:0] GIO
);
    reg [575:0] mem   [0:255];
    reg [575:0] lat   [0:15];
    reg         sensed [0:15];
    reg         wl_on  [0:255];
    reg         sae_on [0:15];
    integer     errors, wr_count, rd_count, act_count, pre_count, ii, bb;

    initial begin
        errors = 0; wr_count = 0; rd_count = 0; act_count = 0; pre_count = 0;
        GIO = 576'd0; GIO_OK = 1'b0;
        for (ii = 0; ii < 256; ii = ii + 1) begin mem[ii] = 576'd0; wl_on[ii] = 1'b0; end
        for (bb = 0; bb < 16; bb = bb + 1) begin lat[bb] = 576'd0; sensed[bb] = 1'b0; sae_on[bb] = 1'b0; end
    end

    function integer open_count;
        input integer b;
        integer r, n;
        begin
            n = 0;
            for (r = 0; r < 16; r = r + 1) if (IN[b*16 + r] === 1'b1) n = n + 1;
            open_count = n;
        end
    endfunction

    function integer open_row;
        input integer b;
        integer r, row;
        begin
            row = -1;
            for (r = 0; r < 16; r = r + 1) if (IN[b*16 + r] === 1'b1) row = r;
            open_row = row;
        end
    endfunction

    genvar gb, gi;
    generate
        for (gb = 0; gb < 16; gb = gb + 1) begin : g_bank
            always @(posedge SAE[gb]) if (SAE[gb] === 1'b1) begin : sae_r
                integer n, r;
                sae_on[gb] = 1'b1;
                n = open_count(gb);
                r = open_row(gb);
                if (EQ[gb] !== 1'b0) begin errors = errors + 1; $display("[MACRO] ERROR t=%0t: bank %0d SAE with EQ on", $time, gb); end
                if (n != 1) begin errors = errors + 1; $display("[MACRO] ERROR t=%0t: bank %0d SAE with %0d rows open", $time, gb, n); end
                else begin
                    lat[gb] = mem[gb*16 + r]; sensed[gb] = 1'b1; act_count = act_count + 1;
                    $display("[MACRO] ACT bank=%0d row=%0d t=%0t", gb, r, $time);
                end
            end
            always @(negedge SAE[gb]) if (sae_on[gb] && SAE[gb] === 1'b0) begin
                sae_on[gb] = 1'b0;
                if (open_count(gb) != 0) begin errors = errors + 1; $display("[MACRO] ERROR t=%0t: bank %0d SAE off with row open", $time, gb); end
                sensed[gb] = 1'b0;
            end
            always @(negedge CSL[gb]) begin
                if (DSEL === 1'b1 && GSAE === 1'b0) begin
                    if (!sensed[gb]) begin errors = errors + 1; $display("[MACRO] ERROR t=%0t: bank %0d write without sensed row", $time, gb); end
                    if ((^DL_IN) === 1'bx || DL_IN !== ~DLB_IN) begin errors = errors + 1; $display("[MACRO] ERROR t=%0t: bank %0d write with undriven DL", $time, gb); end
                    else begin
                        lat[gb] = DL_IN; wr_count = wr_count + 1;
                        $display("[MACRO] WR bank=%0d dl_lo=%h dl_hi=%h t=%0t", gb, DL_IN[63:0], DL_IN[575:512], $time);
                    end
                end
            end
        end
        for (gi = 0; gi < 256; gi = gi + 1) begin : g_row
            always @(posedge IN[gi]) if (IN[gi] === 1'b1) begin
                wl_on[gi] = 1'b1;
                if (INB[gi] !== 1'b1 && INB[gi] !== 1'b0) begin errors = errors + 1; $display("[MACRO] ERROR t=%0t: row %0d INB undef", $time, gi); end
                if (EQ[gi / 16] !== 1'b0) begin errors = errors + 1; $display("[MACRO] ERROR t=%0t: bank %0d row %0d WL with EQ on", $time, gi/16, gi%16); end
            end
            always @(negedge IN[gi]) if (wl_on[gi] && IN[gi] === 1'b0) begin
                wl_on[gi] = 1'b0;
                if (SAE[gi / 16] === 1'b1 && sensed[gi / 16]) begin
                    mem[gi] = lat[gi / 16]; pre_count = pre_count + 1;
                    $display("[MACRO] PRE bank=%0d row=%0d mem_lo=%h t=%0t", gi/16, gi%16, mem[gi][63:0], $time);
                end else begin
                    errors = errors + 1; $display("[MACRO] ERROR t=%0t: bank %0d row %0d WL off without SAE", $time, gi/16, gi%16);
                end
            end
        end
    endgenerate

    always @(posedge GSAE) begin : gsae_r
        integer n, b0, b;
        n = 0; b0 = -1;
        for (b = 0; b < 16; b = b + 1) if (CSL[b] === 1'b1) begin n = n + 1; b0 = b; end
        if (n != 1) begin errors = errors + 1; GIO_OK = 1'b0; $display("[MACRO] ERROR t=%0t: GSAE with %0d CSL open", $time, n); end
        else begin
            GIO = lat[b0]; GIO_OK = sensed[b0]; rd_count = rd_count + 1;
            $display("[MACRO] RD bank=%0d gio_lo=%h gio_hi=%h t=%0t", b0, GIO[63:0], GIO[575:512], $time);
            if (!sensed[b0]) begin errors = errors + 1; $display("[MACRO] ERROR t=%0t: RD without sensed row bank=%0d", $time, b0); end
        end
    end

    assign DRIVE = (DSEL === 1'b1) && (GSAE === 1'b1);
endmodule
"""
open(os.path.join(OUT, "hbm3_dram_macro_model_v2k.v"), "w").write(v2k_model)

# 3. Map every DFF in die_gl.v to its D net so we can distinguish internal flops from
#    the intentionally false-pathed self-drive loopback (u_sst/PAD -> u_rx/INP -> pad_i / mxrep_n_*)
inst_d = {}
mx_is_rx = set()
gl_lines = open(os.path.join(G, "die_gl.v")).readlines()
for idx, ln in enumerate(gl_lines):
    m = re.match(r"^\s*sky130_fd_sc_hd__df\S+\s+(\S+)\s*\(.*?\.D\(([^)]+)\)", ln)
    if m:
        inst_d[m.group(1)] = m.group(2).strip()
    if "u_lane.pad_i" in ln and "mxrep_" in ln:
        # mxrep_k_0 (.A(...pad_i), .X(mxrep_n_k_0)) -> mxrep_k_1 (.A(mxrep_n_k_0), .X(mxrep_n_k_1))
        m2 = re.search(r"mxrep_(\d+)_0", ln)
        if m2:
            mx_is_rx.add(f"mxrep_n_{m2.group(1)}_0")
            mx_is_rx.add(f"mxrep_n_{m2.group(1)}_1")

fail = 0
for corner, flag, dmode, sdf_mode in [
    ("ss", "", "+maxdelays", "MAXIMUM"),
    ("tt", "", "+typdelays", "TYPICAL"),
    ("ff", "+define+SDF_FF", "+mindelays", "MINIMUM"),
]:
    src = os.path.join(G, f"die_{corner}_n.sdf")
    dst = os.path.join(OUT, f"die_{corner}_cvc.sdf")
    with open(src) as fin, open(dst, "w") as fout:
        for line in fin:
            if "(INTERCONNECT " in line:
                if "/DIODE " in line:
                    continue
                parts = line.split()
                if len(parts) >= 3 and "/" not in parts[2]:
                    continue
            fout.write(line)

    dsk_w, dsk_r = [], []
    for ln in open(f"{G}/deskew_{corner}.txt"):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        p = ln.split()
        if len(p) >= 3:
            dsk_w.append(float(p[1]))
            dsk_r.append(float(p[2]))
    assert len(dsk_w) == 80 and len(dsk_r) == 80

    dly_w = "\n".join(
        f"  always @(dq_src[{i}]) dq_dly[{i}] <= #({dsk_w[i]/1000.0:.3f}) dq_src[{i}];\n"
        f"  always @(dq_oe) dq_oe_dly[{i}] <= #({dsk_w[i]/1000.0:.3f}) dq_oe;\n"
        f"  assign dq[{i}] = dq_oe_dly[{i}] ? dq_dly[{i}] : 1'bz;"
        for i in range(80)
    )
    dly_r = "\n".join(
        f"  always @(dq[{i}]) dq_rx[{i}] <= #({dsk_r[i]/1000.0:.3f}) dq[{i}];"
        for i in range(80)
    )

    tb = f"""`timescale 1ns/1ps
module tb_cvc64_proto;
  reg        wck = 0, ck = 0, reset_n = 0;
  reg  [7:0] r = 8'h00, c = 8'h00;
  reg [79:0] dq_src = 80'h0, dq_dly = 80'h0, dq_oe_dly = 80'h0, dq_rx = 80'h0;
  reg        dq_oe = 0;
  wire [79:0] dq;
  wire       dclk_o, locked_o, vref = 1'b0;

{dly_w}
{dly_r}

  open_hbm3_dram_die_tiled u_dut (
    .wck(wck), .reset_n(reset_n), .ck(ck), .r(r), .c(c),
    .dq(dq), .dclk_o(dclk_o), .locked_o(locked_o), .vref(vref)
  );

  always #2.5 wck = ~wck;
  initial begin #1.25; forever #10.0 ck = ~ck; end

  integer dclk_x = 0, dq_real_x = 0, xi;
  reg post_reset = 0;
  always @(dclk_o) if (post_reset && (dclk_o === 1'bx)) dclk_x = dclk_x + 1;
  always @(dq) if (post_reset) begin
    for (xi = 0; xi < 80; xi = xi + 1)
      if (dq[xi] === 1'bx) dq_real_x = dq_real_x + 1;
  end

  function [15:0] mk_cmd;
    input [2:0]  op;
    input [11:0] pay;
    reg   [15:0] tmp;
    begin
      tmp = {{op, 1'b0, pay}};
      tmp[12] = ^tmp;
      mk_cmd = tmp;
    end
  endfunction

  task send_ck;
    input [15:0] rw;
    input [15:0] cw;
    begin
      @(negedge ck);
      #2.5;
      r = rw[7:0];  c = cw[7:0];
      @(posedge ck);
      #2.5;
      r = rw[15:8]; c = cw[15:8];
    end
  endtask

  task idle_ck;
    input integer n;
    integer k;
    begin
      for (k = 0; k < n; k = k + 1) send_ck(16'h0000, 16'h0000);
    end
  endtask

  reg [79:0] wr_ui [0:7];

  task build_pattern;
    input integer seed;
    integer u, byte_i;
    reg [7:0] bval;
    begin
      for (u = 0; u < 8; u = u + 1) begin
        wr_ui[u] = 80'd0;
        for (byte_i = 0; byte_i < 8; byte_i = byte_i + 1) begin
          case ((seed + u + byte_i) & 3)
            0: bval = 8'h33;
            1: bval = 8'h55;
            2: bval = 8'h66;
            3: bval = 8'h99;
          endcase
          wr_ui[u][byte_i*8 +: 8] = bval;
        end
        wr_ui[u][71:64] = 8'h00; // DBI=0 (weight 4 per byte)
        wr_ui[u][79:72] = 8'hA5 ^ (seed + u);
      end
    end
  endtask

  task do_wr_burst;
    input [3:0] bank;
    input [5:0] col;
    input integer seed;
    integer k;
    begin
      build_pattern(seed);
      send_ck(16'h0000, mk_cmd(3'd2, {{bank, 2'd0, col}}));
      fork
        begin idle_ck(10); end
        begin
          // Turn on dq_oe early (driving 0) so bus settles cleanly before burst (exact E + 4*WL - 1 = 23 WCK)
          repeat (21) @(posedge wck);
          dq_src = 80'd0; dq_oe = 1'b1;
          repeat (2) @(posedge wck);
          for (k = 0; k < 8; k = k + 1) begin
            dq_src = wr_ui[k];
            @(wck);
          end
          dq_src = 80'd0;
          repeat (2) @(posedge wck);
          dq_oe = 1'b0;
        end
      join
    end
  endtask

  // Capture read burst beats on dq_rx: scan in 0.25 ns steps until wr_ui[0] aligns
  // (equivalent to host DCDL read-strobe centring), then verify all 8 UIs x 80 lanes at 2.5 ns UI pitch!
  integer rd_beats_matched = 0;
  integer rd_beats_checked = 0;

  task do_rd_and_check;
    input [3:0] bank;
    input [5:0] col;
    input integer seed;
    integer k, found_start, matched, step;
    begin
      build_pattern(seed);
      send_ck(16'h0000, mk_cmd(3'd1, {{bank, 2'd0, col}}));
      fork
        begin idle_ck(24); end
        begin
          found_start = 0;
          for (step = 0; step < 1800 && !found_start; step = step + 1) begin
            #0.25;
            if (!dq_oe && dq_rx === wr_ui[0]) begin
              // Move 0.75 ns into the center of UI 0, then verify all 8 UIs at exact 2.50 ns pitch
              #0.75;
              found_start = 1;
              matched = (dq_rx === wr_ui[0]) ? 1 : 0;
              for (k = 1; k < 8; k = k + 1) begin
                #2.50;
                if (dq_rx === wr_ui[k]) matched = matched + 1;
              end
              rd_beats_checked = rd_beats_checked + 8;
              rd_beats_matched = rd_beats_matched + matched;
              $display("[PIN_RD] bank=%0d seed=%0d matched=%0d/8 UIs (640 data+DBI+ECC bits) t=%0t", bank, seed, matched, $time);
            end
          end
          if (!found_start) begin
            rd_beats_checked = rd_beats_checked + 8;
            $display("[PIN_RD] ERROR bank=%0d seed=%0d start beat not seen!", bank, seed);
          end
        end
      join
    end
  endtask

  initial begin
    $sdf_annotate("{dst}", u_dut, , , "{sdf_mode}");
    reset_n = 0; r = 8'h00; c = 8'h00;
    #200.0;
    reset_n = 1;
    #200.0;
    post_reset = 1;
    idle_ck(6);

    // 1) TILE 0: ACT Bank 0 Row 3 (tile=0, local=3) -> WR (seed=1) -> RD (pin-checked!) -> PRE
    send_ck(mk_cmd(3'd1, {{4'd0, 8'd0}}), 16'h0000);
    send_ck(mk_cmd(3'd2, {{6'd3, 6'd0}}), 16'h0000);
    idle_ck(16);
    do_wr_burst(4'd0, 6'd0, 1);
    idle_ck(10);
    do_rd_and_check(4'd0, 6'd0, 1);
    send_ck(mk_cmd(3'd3, {{4'd0, 8'd0}}), 16'h0000);
    idle_ck(16);

    // 2) TILE 1 ALIASING TEST: ACT SAME Bank 0 Row 19 (tile=1, SAME local=3!) -> WR (seed=2) -> RD -> PRE
    send_ck(mk_cmd(3'd1, {{4'd0, 8'd0}}), 16'h0000);
    send_ck(mk_cmd(3'd2, {{6'd19, 6'd0}}), 16'h0000);
    idle_ck(16);
    do_wr_burst(4'd0, 6'd0, 2);
    idle_ck(10);
    do_rd_and_check(4'd0, 6'd0, 2);
    send_ck(mk_cmd(3'd3, {{4'd0, 8'd0}}), 16'h0000);
    idle_ck(16);

    // 3) DUAL-TILE INTERLEAVED OPEN BANKS:
    //    Re-open Tile 0 Bank 0 Row 3 (proves Tile 1 write did NOT corrupt Tile 0!)
    //    AND simultaneously open Tile 1 Bank 5 Row 27 (tile=1, local=11) -> WR -> RD both tiles -> PRE -> REFab
    send_ck(mk_cmd(3'd1, {{4'd0, 8'd0}}), 16'h0000);
    send_ck(mk_cmd(3'd2, {{6'd3, 6'd0}}), 16'h0000);
    idle_ck(16);
    send_ck(mk_cmd(3'd1, {{4'd5, 8'd0}}), 16'h0000);
    send_ck(mk_cmd(3'd2, {{6'd27, 6'd0}}), 16'h0000);
    idle_ck(16);
    do_wr_burst(4'd5, 6'd0, 3);
    idle_ck(10);
    do_rd_and_check(4'd0, 6'd0, 1); // Tile 0 (seed 1)
    idle_ck(8);
    do_rd_and_check(4'd5, 6'd0, 3); // Tile 1 (seed 3)
    send_ck(mk_cmd(3'd3, {{4'd0, 8'd0}}), 16'h0000);
    idle_ck(16);
    send_ck(mk_cmd(3'd3, {{4'd5, 8'd0}}), 16'h0000);
    idle_ck(16);
    send_ck(mk_cmd(3'd5, 12'd0), 16'h0000); // REFab (tile 0)
    idle_ck(16);
    send_ck(mk_cmd(3'd5, 12'd0), 16'h0000); // REFab (tile 1)
    idle_ck(12);

    // 4) POST-REFAB RETENTION CHECK on Tile 1 Bank 0 Row 19 (seed 2)
    send_ck(mk_cmd(3'd1, {{4'd0, 8'd0}}), 16'h0000);
    send_ck(mk_cmd(3'd2, {{6'd19, 6'd0}}), 16'h0000);
    idle_ck(16);
    do_rd_and_check(4'd0, 6'd0, 2);
    send_ck(mk_cmd(3'd3, {{4'd0, 8'd0}}), 16'h0000);
    idle_ck(12);

    $display("CVC64_PROTO_{corner.upper()}: locked_o=%b dclk_x=%0d dq_x=%0d rd_matched=%0d/%0d",
      locked_o, dclk_x, dq_real_x, rd_beats_matched, rd_beats_checked);
    $finish;
  end
endmodule
"""
    tbp = os.path.join(OUT, f"tb_{corner}_proto.v")
    open(tbp, "w").write(tb)
    cmd = (f"{CVC} +interp {flag} {dmode} {tbp} {G}/die_gl.v {OUT}/cells_sh.v "
           f"scripts/gls/io_models_sdf.v {OUT}/dram_macro_notran.v {OUT}/hbm3_dram_macro_model_v2k.v")
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    out = r.stdout + "\n" + r.stderr
    logp = os.path.join(OUT, f"cvc64_{corner}_proto.log")
    open(logp, "w").write(out)

    viols = re.findall(r"now (\d+) ps \[566\] timing violation in tb_cvc64_proto\.u_dut\.(\S+) \(diff\. (\d+) ps\)\n\s+([^\n]+)", out)
    post_internal = []
    post_loopback = 0
    for t, inst, diff, kind in viols:
        if int(t) < 200000:
            continue
        dnet = inst_d.get(inst, "UNKNOWN")
        if "u_lane.pad_i" in dnet or dnet in mx_is_rx:
            post_loopback += 1
        else:
            post_internal.append((t, inst, dnet, diff, kind))

    macro_errs = [l for l in out.splitlines() if "[MACRO] ERROR" in l]
    pin_rds = [l for l in out.splitlines() if "[PIN_RD]" in l]
    summ = [l for l in out.splitlines() if "CVC64_PROTO_" in l]
    print(f"cvc64_proto {corner.upper()}: rc={r.returncode} internal_setuphold={len(post_internal)} "
          f"rd_loopback_falsepath={post_loopback} macro_err={len(macro_errs)} | {summ}")
    for l in pin_rds:
        print(" ", l)
    if post_internal:
        print("  INTERNAL VIOLATIONS:", post_internal[:5])
    if r.returncode != 0 or len(post_internal) != 0 or len(macro_errs) != 0 or not any("rd_matched=40/40" in s and "dq_x=0" in s and "locked_o=1" in s for s in summ):
        fail = 1

sys.exit(fail)
