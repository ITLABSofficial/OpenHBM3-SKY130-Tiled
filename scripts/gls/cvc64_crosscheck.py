#!/usr/bin/env python3
"""Independent IEEE-1364 $setuphold + native-INTERCONNECT cross-check of a routed SKY130 die
using OSS CVC (cvc64) on build/gls35/die_gl.v + die_{ss,ff}_n.sdf + per-lane write deskew.

Usage:
  python3 scripts/gls/cvc64_crosscheck.py build/gls35
"""
import os
import re
import subprocess
import sys

G = sys.argv[1] if len(sys.argv) > 1 else "build/gls35"
OUT = os.path.join(G, "cvc64")
CVC = os.environ.get("CVC64", "/home/it/eda_tools/bin/cvc64")
os.makedirs(OUT, exist_ok=True)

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

bb = open("rtl/dram/dram_macro_16x16x576_bb.v").read()
stub = re.sub(r"\(\*.*?\*\)", "", bb, flags=re.S)
open(os.path.join(OUT, "dram_macro_stub.v"), "w").write("`timescale 1ns/1ps\n" + stub + "\n")

fail = 0
for corner, flag, dmode, sdf_mode in [
    ("ss", "", "+maxdelays", "MAXIMUM"),
    ("ff", "+define+SDF_FF", "+mindelays", "MINIMUM"),
]:
    src = os.path.join(G, f"die_{corner}_n.sdf")
    dst = os.path.join(OUT, f"die_{corner}_cvc.sdf")
    n_diode = n_topout = 0
    with open(src) as fin, open(dst, "w") as fout:
        for line in fin:
            if "(INTERCONNECT " in line:
                if "/DIODE " in line:
                    n_diode += 1
                    continue
                parts = line.split()
                if len(parts) >= 3 and "/" not in parts[2]:
                    n_topout += 1
                    continue
            fout.write(line)

    dsk = []
    for ln in open(os.path.join(G, f"deskew_{corner}.txt")):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        p = ln.split()
        if len(p) >= 2:
            dsk.append(float(p[1]))
    assert len(dsk) == 80, f"expected 80 deskew lines, got {len(dsk)}"
    dly_assigns = "\n".join(
        f"  always @(dq_src[{i}]) dq_dly[{i}] <= #({dsk[i]/1000.0:.3f}) dq_src[{i}];"
        for i in range(80)
    )
    tb = f"""`timescale 1ns/1ps
module tb_cvc64_die35;
  reg        wck = 0, ck = 0, reset_n = 0;
  reg  [7:0] r = 8'hff, c = 8'hff;
  reg [79:0] dq_src = 80'h0, dq_dly = 80'h0;
  reg        dq_oe = 0;
  wire [79:0] dq = dq_oe ? dq_dly : 80'bz;
  wire       dclk_o, locked_o, vref = 1'b0;

{dly_assigns}

  open_hbm3_dram_die u_dut (
    .wck(wck), .reset_n(reset_n), .ck(ck), .r(r), .c(c),
    .dq(dq), .dclk_o(dclk_o), .locked_o(locked_o), .vref(vref)
  );

  always #2.5 wck = ~wck;
  initial begin #1.25; forever #10.0 ck = ~ck; end

  integer dclk_x = 0, dq_x = 0;
  reg post_reset = 0;
  always @(dclk_o) if (post_reset && (dclk_o === 1'bx)) dclk_x = dclk_x + 1;
  always @(dq) if (post_reset && (^dq === 1'bx) && (dq !== 80'bz)) dq_x = dq_x + 1;

  initial begin
    $sdf_annotate("{dst}", u_dut, , , "{sdf_mode}");
    reset_n = 0; #200.0; reset_n = 1; #200.0; post_reset = 1;
    dq_oe = 1;
    repeat (80) begin @(wck); dq_src = ~dq_src ^ 80'hA5A5_5A5A_F0F0_0F0F_C3C3; end
    @(posedge wck); dq_oe = 0; #400.0;
    $display("CVC64_DESKEWED_{corner.upper()}: locked_o=%b dclk_x=%0d dq_x=%0d", locked_o, dclk_x, dq_x);
    $finish;
  end
endmodule
"""
    tbp = os.path.join(OUT, f"tb_{corner}_dsk.v")
    open(tbp, "w").write(tb)
    cmd = (f"{CVC} +interp {flag} {dmode} {tbp} {G}/die_gl.v {OUT}/cells_sh.v "
           f"scripts/gls/io_models_sdf.v {OUT}/dram_macro_stub.v")
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    out = r.stdout + "\n" + r.stderr
    open(os.path.join(OUT, f"cvc64_{corner}_dsk.log"), "w").write(out)
    viols = re.findall(r"now (\d+) ps \[566\] timing violation in (\S+) \(diff\. (\d+) ps\)\n\s+([^\n]+)", out)
    post = [v for v in viols if int(v[0]) >= 200000]
    summ = [l for l in out.splitlines() if "CVC64_DESKEWED" in l]
    print(f"cvc64 {corner.upper()}: rc={r.returncode} post_reset_setuphold={len(post)} "
          f"(dropped {n_diode} diode, {n_topout} top-out) | {summ}")
    if r.returncode != 0 or len(post) != 0 or not any("locked_o=1 dclk_x=0 dq_x=0" in s for s in summ):
        fail = 1
sys.exit(fail)
