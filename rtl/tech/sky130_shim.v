// SKY130 (sky130_fd_sc_hd) implementation of the standard cells that the RTL
// instantiates by their ASAP7 names under `ifdef SYNTHESIS. With this file
// the same RTL is synthesised for SKY130 (scripts/sky130_flow.py); read it
// with -DASAP7_STDCELLS_DEFINED so that the ASAP7 black boxes are not declared.
//
// Flops are placed as library cells (fixed names: the generated clocks and the
// sampler arcs are tied to them); simple gates are left to the mapper.
//   DFFASRHQNx1  QN <= !D at the rising edge; SETN low -> QN = 0, RESETN low -> QN = 1
//   DFFLQNx1     QN <= !D at the falling edge
//   DFFHQNx1     QN <= !D at the rising edge
module DFFASRHQNx1_ASAP7_75t_R (input CLK, D, RESETN, SETN, output QN);
    wire q_nc;
    sky130_fd_sc_hd__dfbbp_1 u (.CLK(CLK), .D(D), .SET_B(SETN), .RESET_B(RESETN), .Q(q_nc), .Q_N(QN));
endmodule
module DFFLQNx1_ASAP7_75t_R (input CLK, D, output QN);
    wire q_nc;
    sky130_fd_sc_hd__dfbbn_1 u (.CLK_N(CLK), .D(D), .SET_B(1'b1), .RESET_B(1'b1), .Q(q_nc), .Q_N(QN));
endmodule
module DFFHQNx1_ASAP7_75t_R (input CLK, D, output QN);
    wire q_nc;
    sky130_fd_sc_hd__dfxbp_1 u (.CLK(CLK), .D(D), .Q(q_nc), .Q_N(QN));
endmodule
module BUFx2_ASAP7_75t_R   (input A, output Y); sky130_fd_sc_hd__clkbuf_4 u (.A(A), .X(Y)); endmodule
module INVx1_ASAP7_75t_R   (input A, output Y); sky130_fd_sc_hd__clkinv_2 u (.A(A), .Y(Y)); endmodule
module NAND2x1_ASAP7_75t_R (input A, B, output Y);          assign Y = ~(A & B); endmodule
module NAND3x1_ASAP7_75t_R (input A, B, C, output Y);       assign Y = ~(A & B & C); endmodule
module AND2x2_ASAP7_75t_R  (input A, B, output Y);          assign Y = A & B; endmodule
module AND3x1_ASAP7_75t_R  (input A, B, C, output Y);       assign Y = A & B & C; endmodule
module AND4x1_ASAP7_75t_R  (input A, B, C, D, output Y);    assign Y = A & B & C & D; endmodule
module OR2x2_ASAP7_75t_R   (input A, B, output Y);          assign Y = A | B; endmodule
module OR3x1_ASAP7_75t_R   (input A, B, C, output Y);       assign Y = A | B | C; endmodule
module AO22x2_ASAP7_75t_R  (input A1, A2, B1, B2, output Y);         assign Y = (A1 & A2) | (B1 & B2); endmodule
module AOI21x1_ASAP7_75t_R (input A1, A2, B, output Y);     assign Y = ~((A1 & A2) | B); endmodule
module XNOR2x2_ASAP7_75t_R (input A, B, output Y);          assign Y = ~(A ^ B); endmodule
module XOR2x2_ASAP7_75t_R  (input A, B, output Y);          assign Y = A ^ B; endmodule
// AO222: Y = A1&A2 | B1&B2 | C1&C2. The only one in the design is the output
// multiplexer of the DDR output register (A1 = clk, B1 = !clk, C = r & f, the
// consensus term that keeps the output still when both halves carry the
// same bit). Built without a separate clock inverter (B1 is not used: the
// inversion of clk is inside a2bb2o): with a clock inverter in front of the
// multiplexer the clock-tree tool of this OpenROAD build crashed.
//   x = !A1 & f | A1 & r     (a2bb2o: X = !A1_N & !A2_N | B1 & B2, A2_N = !f)
//   Y = r & f | x            (a21o)
module AO222x2_ASAP7_75t_R (input A1, A2, B1, B2, C1, C2, output Y);
    wire fn, x;
    sky130_fd_sc_hd__inv_1    uf (.A(B2), .Y(fn));
    sky130_fd_sc_hd__a2bb2o_1 um (.A1_N(A1), .A2_N(fn), .B1(A1), .B2(A2), .X(x));
    wire y0;
    sky130_fd_sc_hd__a21o_1   uc (.A1(C1), .A2(C2), .B1(x), .X(y0));
    // the clock ends at uc/X (die SDC: set_clock_sense -stop_propagation): the net from this
    // buffer to the pre-driver at the pad (mm long) is data, which the repair buffers and sizes;
    // driven by uc itself it stayed a clock net that the repair skipped (7 ns slew at the pad)
    sky130_fd_sc_hd__buf_2    ub (.A(y0), .X(Y));
endmodule
// driver of one control pin of the array macro (dram_macro_16x16x576: CSL / EQ / SAE / SAEB of a
// bank, DSEL / GEQ / GSAE / GSAEB, 2.8 .. 3.6 pF each, the gates of all 576 columns on one line):
// the strongest buffer of the library, right at the pin. No buffer can bring such a load under
// the library's slew limit (1.5 ns; RSZ-0090: buf_16 gives 2.8 ns at TT), so these nets are
// excluded from the repair (scripts/sky130_flow.py, 'fixed_drv_pins'), which else stops at them
module hbm3_macro_drv (input A, output X);
    sky130_fd_sc_hd__buf_16   u (.A(A), .X(X));
endmodule
// CK into the wck phase sampler (rtl/dram/open_hbm3_dram.sv hbm3_dram_wckctl): clkbuf_16, the
// cell of the wck clock tree, so that the delay tracks the tree's insertion to the sampler over
// SS / TT / FF. A clkbuf_16 is slower on a falling than on a rising output (die28, SS: 0.26 against
// 0.18 ns a stage); 12 in a row put the falling CK edge 1.1 ns behind the rising one and left
// 0.75 ns setup on the falling and 1.01 ns hold on the rising edge with 0.5 ns ck->wck uncertainty
// and 10 % OCV derate (docs/SEAM_AUDIT.md F18). Here an inverter in front of each half of the chain
// sends every CK edge through one half rising and the other half falling (and through one inverter
// in each direction): both edges see the same delay (die29, SS: rising CK setup 1.67 / hold 0.97,
// falling 1.23 / 1.37 ns, the same 3.06 ns nominal for both). clkinv_1 instead of clkinv_4 (die30):
// +0.10 ns at SS (offline: a pair 0.307 against 0.204 ns), centring the edges between the wck falls.
// Kept by the flow (fixed_drv_pins, fixed_cells).
// die35: H_A=5 on the first half (5x clkbuf_16) and H_B=4 on the second half (3x clkbuf_16 +
// T18: With u_wctl_pre + u_dclk on wck_pre_root (~0.1 ns right next to u_rx_wck & u_rx_ck),
// ck_n samples CK on negedge wck_pre_root (~2.6 ns) directly -> two matched clkinv_4 inverters
// give ~+1.7 ns setup and ~+1.8 ns hold across ALL corners (SS/TT/FF) and ALL die sizes (2x..20x)!
module hbm3_ck_dly (input A, output X);
    wire p0;
    sky130_fd_sc_hd__clkinv_4 ui0 (.A(A), .Y(p0));
    sky130_fd_sc_hd__clkinv_4 ui1 (.A(p0), .Y(X));
endmodule
module NOR2x1_ASAP7_75t_R  (input A, B, output Y);          assign Y = ~(A | B); endmodule
module NOR3x1_ASAP7_75t_R  (input A, B, C, output Y);       assign Y = ~(A | B | C); endmodule
module AND5x1_ASAP7_75t_R  (input A, B, C, D, E, output Y); assign Y = A & B & C & D & E; endmodule
