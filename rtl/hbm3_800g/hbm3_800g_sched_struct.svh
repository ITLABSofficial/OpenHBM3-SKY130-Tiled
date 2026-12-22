// Structural (ASAP7 gate-level) implementation of the 32->16 scheduler core.
// Included by hbm3_800g_scheduler_32to16.sv under `ifdef SYNTHESIS.
//
// Function (identical to the behavioural branch of the scheduler):
//   per channel, among the lanes that are valid, target this channel and are
//   not the lane currently being served, pick in priority order
//     class 0 (H) : round-robin "hi" segment, bank differs from last_bank
//     class 1 (Ld): "lo" segment, bank differs
//     class 2 (Eh): "hi" segment, any bank
//     class 3 (El): "lo" segment, any bank
//   the lowest lane index of the first non-empty class.
//
// Timing structure (core_clk = 400 ps):
//   * only single-stage inverting gates (NAND/NOR/AOI/OAI) on the loop,
//   * every register is a hand-placed DFFASRHQN whose QN pin already carries
//     the polarity its consumers need (D is fed the complement),
//   * state is kept one-hot (no binary lane index on the loop) and as
//     seg (round-robin thermometer) plus s_hi = seg & ~oh,
//   * late "class select" signals enter at the last or second-to-last gate,
//     fanout is handled by replicating the driver, never by a buffer in
//     series on the loop.
`ifndef HBM3_800G_SCHED_STRUCT_SVH
`define HBM3_800G_SCHED_STRUCT_SVH

`define HC(x) x``_ASAP7_75t_R
// AOI21x1 / OAI21x1 with one input tied off: a NOR2 / NAND2 / inverter with
// roughly 1.5x the drive of NOR2x1 / NAND2x1 / INVx1 (which are the only
// sizes the library has).  Used wherever a net on the loop has real fanout.
// Put the latest input on `a` for SNOR2 and on `b` for SNAND2.
`define SNOR2(name, a, b, y)  `HC(AOI21x1) name (.A1(a), .A2(1'b1), .B(b), .Y(y))
`define SNAND2(name, a, b, y) `HC(OAI21x1) name (.A1(a), .A2(1'b0), .B(b), .Y(y))
`define SNAND3(name, a, b, c, y) `HC(AOI31xp67) name (.A1(a), .A2(b), .A3(c), .B(1'b0), .Y(y))
`define SINV(name, a, y)      `HC(AOI21x1) name (.A1(a), .A2(1'b1), .B(1'b0), .Y(y))

// q resets to 0, q <= ~dn
(* keep_hierarchy *)
module hbm3_800g_ffr0 (input wire clk, input wire rst_n, input wire dn, output wire q);
    `HC(DFFASRHQNx1) u_ff (.CLK(clk), .D(dn), .RESETN(1'b1), .SETN(rst_n), .QN(q));
endmodule

// q resets to 1, q <= ~dn
(* keep_hierarchy *)
module hbm3_800g_ffr1 (input wire clk, input wire rst_n, input wire dn, output wire q);
    `HC(DFFASRHQNx1) u_ff (.CLK(clk), .D(dn), .RESETN(rst_n), .SETN(1'b1), .QN(q));
endmodule

// Group-of-8 priority helper, true-polarity inputs only (late classes).
(* keep_hierarchy *)
module hbm3_800g_enc8_t (
    input  wire [7:0] x,     // copy for first-one / prefix
    input  wire [7:0] xg,    // lightly loaded copy for the group-any path
    output wire [5:0] g,     // six copies of |x (sets: {0,1} {2,5} {3,4})
    output wire [7:0] f8n,   // ~(x[k] & ~|x[k-1:0])
    output wire [7:0] p8     // |x[k:0]
);
    wire x0n, x3n, x6n, x7n;
    `HC(INVx1) u_x0n (.A(x[0]), .Y(x0n));
    `HC(INVx1) u_x3n (.A(x[3]), .Y(x3n));
    `HC(INVx1) u_x6n (.A(x[6]), .Y(x6n));
    `HC(INVx1) u_x7n (.A(x[7]), .Y(x7n));
    // dedicated, lightly loaded gates for the group-any path
    wire [2:0] nA, nB, nC;
    genvar i;
    generate
        for (i = 0; i < 3; i = i + 1) begin : g_n
            `HC(NOR3x1) u_nA (.A(xg[0]), .B(xg[1]), .C(xg[2]), .Y(nA[i]));
            `HC(NOR3x1) u_nB (.A(xg[3]), .B(xg[4]), .C(xg[5]), .Y(nB[i]));
            `HC(NOR2x1) u_nC (.A(xg[6]), .B(xg[7]),            .Y(nC[i]));
        end
        for (i = 0; i < 6; i = i + 1) begin : g_g
            localparam int S = (i < 2) ? 0 : ((i == 2 || i == 5) ? 1 : 2);
            `SNAND3(u_g, nA[S], nB[S], nC[S], g[i]);
        end
    endgenerate
    // first-one / prefix side
    wire nA_f, nA_p, nB_f, nB_p, nC_p, n01, n34, t67;
    `HC(NOR3x1) u_nAf (.A(x[0]), .B(x[1]), .C(x[2]), .Y(nA_f));
    `HC(NOR3x1) u_nAp (.A(x[0]), .B(x[1]), .C(x[2]), .Y(nA_p));
    `HC(NOR3x1) u_nBf (.A(x[3]), .B(x[4]), .C(x[5]), .Y(nB_f));
    `HC(NOR3x1) u_nBp (.A(x[3]), .B(x[4]), .C(x[5]), .Y(nB_p));
    `HC(NOR2x1) u_nCp (.A(x[6]), .B(x[7]),           .Y(nC_p));
    `HC(NOR2x1) u_n01 (.A(x[0]), .B(x[1]),           .Y(n01));
    `HC(NOR2x1) u_n34 (.A(x[3]), .B(x[4]),           .Y(n34));
    `HC(NOR2x1) u_t67 (.A(x[6]), .B(x7n),            .Y(t67));
    assign f8n[0] = x0n;
    `HC(NAND2x1) u_f1 (.A(x[1]), .B(x0n),               .Y(f8n[1]));
    `HC(NAND2x1) u_f2 (.A(x[2]), .B(n01),               .Y(f8n[2]));
    `HC(NAND2x1) u_f3 (.A(x[3]), .B(nA_f),              .Y(f8n[3]));
    `HC(NAND3x1) u_f4 (.A(x[4]), .B(nA_f), .C(x3n),     .Y(f8n[4]));
    `HC(NAND3x1) u_f5 (.A(x[5]), .B(nA_f), .C(n34),     .Y(f8n[5]));
    `HC(NAND3x1) u_f6 (.A(x[6]), .B(nA_f), .C(nB_f),    .Y(f8n[6]));
    `HC(NAND3x1) u_f7 (.A(t67),  .B(nA_f), .C(nB_f),    .Y(f8n[7]));
    assign p8[0] = x[0];
    `HC(INVx1)   u_p1 (.A(n01),                         .Y(p8[1]));
    `HC(INVx1)   u_p2 (.A(nA_p),                        .Y(p8[2]));
    `HC(NAND2x1) u_p3 (.A(nA_p), .B(x3n),               .Y(p8[3]));
    `HC(NAND2x1) u_p4 (.A(nA_p), .B(n34),               .Y(p8[4]));
    `HC(NAND2x1) u_p5 (.A(nA_p), .B(nB_p),              .Y(p8[5]));
    `HC(NAND3x1) u_p6 (.A(nA_p), .B(nB_p), .C(x6n),     .Y(p8[6]));
    `HC(NAND3x1) u_p7 (.A(nA_p), .B(nB_p), .C(nC_p),    .Y(p8[7]));
endmodule

// Group-of-8 priority helper for the early classes: both polarities available.
(* keep_hierarchy *)
module hbm3_800g_enc8_e (
    input  wire [7:0] x,     // true
    input  wire [7:0] xn_g,  // complement, copy for the group-any path
    input  wire [7:0] xn_f,  // complement, copy for first-one / prefix
    output wire [1:0] gn,    // two copies of ~|x
    output wire [7:0] f8,    // x[k] & ~|x[k-1:0]
    output wire [7:0] p8     // |x[k:0]
);
    wire oA, oB, oC;
    `HC(NAND3x1) u_oA (.A(xn_g[0]), .B(xn_g[1]), .C(xn_g[2]), .Y(oA));
    `HC(NAND3x1) u_oB (.A(xn_g[3]), .B(xn_g[4]), .C(xn_g[5]), .Y(oB));
    `HC(NAND2x1) u_oC (.A(xn_g[6]), .B(xn_g[7]),              .Y(oC));
    `HC(NOR3x1)  u_g0 (.A(oA), .B(oB), .C(oC), .Y(gn[0]));
    `HC(NOR3x1)  u_g1 (.A(oA), .B(oB), .C(oC), .Y(gn[1]));
    wire o01, oAf, o34, oBf, u67;
    `HC(NAND2x1) u_o01 (.A(xn_f[0]), .B(xn_f[1]),              .Y(o01));
    `HC(NAND3x1) u_oAf (.A(xn_f[0]), .B(xn_f[1]), .C(xn_f[2]), .Y(oAf));
    `HC(NAND2x1) u_o34 (.A(xn_f[3]), .B(xn_f[4]),              .Y(o34));
    `HC(NAND3x1) u_oBf (.A(xn_f[3]), .B(xn_f[4]), .C(xn_f[5]), .Y(oBf));
    `HC(NAND2x1) u_u67 (.A(x[7]),    .B(xn_f[6]),              .Y(u67));
    assign f8[0] = x[0];
    `HC(NOR2x1) u_f1 (.A(xn_f[1]), .B(x[0]),            .Y(f8[1]));
    `HC(NOR2x1) u_f2 (.A(xn_f[2]), .B(o01),             .Y(f8[2]));
    `HC(NOR2x1) u_f3 (.A(xn_f[3]), .B(oAf),             .Y(f8[3]));
    `HC(NOR3x1) u_f4 (.A(xn_f[4]), .B(oAf), .C(x[3]),   .Y(f8[4]));
    `HC(NOR3x1) u_f5 (.A(xn_f[5]), .B(oAf), .C(o34),    .Y(f8[5]));
    `HC(NOR3x1) u_f6 (.A(xn_f[6]), .B(oAf), .C(oBf),    .Y(f8[6]));
    `HC(NOR3x1) u_f7 (.A(u67),     .B(oAf), .C(oBf),    .Y(f8[7]));
    // prefix-OR, true polarity
    wire nAt, nBt, nCt, n34t;
    `HC(NOR3x1) u_nAt  (.A(x[0]), .B(x[1]), .C(x[2]), .Y(nAt));
    `HC(NOR3x1) u_nBt  (.A(x[3]), .B(x[4]), .C(x[5]), .Y(nBt));
    `HC(NOR2x1) u_nCt  (.A(x[6]), .B(x[7]),           .Y(nCt));
    `HC(NOR2x1) u_n34t (.A(x[3]), .B(x[4]),           .Y(n34t));
    assign p8[0] = x[0];
    `HC(NAND2x1) u_p1 (.A(xn_f[0]), .B(xn_f[1]),              .Y(p8[1]));
    `HC(NAND3x1) u_p2 (.A(xn_f[0]), .B(xn_f[1]), .C(xn_f[2]), .Y(p8[2]));
    `HC(NAND2x1) u_p3 (.A(nAt), .B(xn_f[3]),                  .Y(p8[3]));
    `HC(NAND2x1) u_p4 (.A(nAt), .B(n34t),                     .Y(p8[4]));
    `HC(NAND2x1) u_p5 (.A(nAt), .B(nBt),                      .Y(p8[5]));
    `HC(NAND3x1) u_p6 (.A(nAt), .B(nBt), .C(xn_f[6]),         .Y(p8[6]));
    `HC(NAND3x1) u_p7 (.A(nAt), .B(nBt), .C(nCt),             .Y(p8[7]));
endmodule

// One scheduler channel: candidate cells, 4-class priority select, next-state.
(* keep_hierarchy *)
module hbm3_800g_sched_core #(
    parameter int NLEAF = 36          // select leaves per lane for the output mux (6 flops x 6 buffers)
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire [31:0]   vc,        // lane valid AND head targets this channel
    input  wire [31:0]   vcn,       // complement rail of vc
    input  wire [127:0]  bk,        // head bank, true rail       [lane*4 + bit]
    input  wire [127:0]  bkn,       // head bank, complement rail
    input  wire          er_hs,     // egress_ready (handshake copy)
    input  wire [3:0]    cur_bank,  // bank of the word currently presented on egress
    output wire          sv,        // sel_valid
    output wire          sv_out,    // sel_valid, copy for egress_valid
    output wire          tf,        // take_fresh = load & any candidate
    output wire [31:0]   oh_hr,     // selected-lane one-hot (host_ready copy)
    output wire [32*NLEAF-1:0] oh_leaf, // buffered select copies [lane*NLEAF + leaf]
    output wire [31:0]   oh_nxt_n   // ~next one-hot
);
    genvar l, g, i, c;

    // ------------------------------------------------------------------ state
    wire [31:0] seg, segn, s_hi;
    wire [31:0] seg_c;              // seg, register copy for the candidate cells
    wire [31:0] seg_nxt_n, s_hi_nxt_n;
    wire [31:0] oh_nxt_n2;          // second copy of the D net (flop fanout split)
    wire        sv_nxt_n;

    // ------------------------------------------------- load_b distribution
    wire svn;
    wire [3:0]  lbn0;               // ~load_b = sv & ~er
    wire [15:0] lbA;                // lb, level 1
    wire [3:0]  lbnA;               // ~lb, group level
    wire [15:0] lb_u;               // lb, group-level leaves
    wire [15:0] lb_t;               // lb, leaves for the take_fresh gates
    wire [31:0] lb_l, lbn_l;        // per-lane leaves
    `HC(INVx1)  u_svn   (.A(sv), .Y(svn));
    generate
        for (i = 0; i < 4; i = i + 1) begin : g_lbn0
            `HC(NOR2x1) u_n (.A(svn), .B(er_hs), .Y(lbn0[i]));
            `HC(INVx1)  u_i (.A(lbA[4*i]), .Y(lbnA[i]));
        end
        for (i = 0; i < 16; i = i + 1) begin : g_lbA
            `HC(INVx1) u_a (.A(lbn0[i/4]), .Y(lbA[i]));
            `HC(BUFx2) u_u (.A(lbA[i]),    .Y(lb_u[i]));
            `HC(BUFx2) u_b (.A(lbA[i]),    .Y(lb_t[i]));
        end
        for (l = 0; l < 32; l = l + 1) begin : g_lbl
            `HC(BUFx2) u_b (.A(lbA[l/2]), .Y(lb_l[l]));
            `HC(INVx1) u_n (.A(lb_l[l]),  .Y(lbn_l[l]));
        end
    endgenerate

    // ------------------------------------------------------------ last_bank
    // 16 register copies per rail (each serves 2 lanes) + 1 feedback copy.
    wire [3:0] lbk  [0:16];
    wire [3:0] lbkn [0:15];
    wire acc, accn;
    `HC(AND2x2)  u_acc  (.A(sv), .B(er_hs), .Y(acc));
    `HC(NAND2x1) u_accn (.A(sv), .B(er_hs), .Y(accn));
    generate for (i = 0; i < 4; i = i + 1) begin : g_lb
        wire nxt_n, nxt_t;
        `HC(AOI22x1) u_mn (.A1(acc), .A2(cur_bank[i]), .B1(accn), .B2(lbk[16][i]), .Y(nxt_n));
        `HC(AO22x2)  u_mt (.A1(acc), .A2(cur_bank[i]), .B1(accn), .B2(lbk[16][i]), .Y(nxt_t));
        for (c = 0; c < 17; c = c + 1) begin : g_t
            hbm3_800g_ffr0 u_ff (.clk(clk), .rst_n(rst_n), .dn(nxt_n), .q(lbk[c][i]));
        end
        for (c = 0; c < 16; c = c + 1) begin : g_c
            hbm3_800g_ffr1 u_ff (.clk(clk), .rst_n(rst_n), .dn(nxt_t), .q(lbkn[c][i]));
        end
    end endgenerate

    // -------------------------------------------------------- candidate cells
    wire [31:0] ehn_a, ehn_b, eln_a, eln_b, eh, el, H, Ld, Hg, Lg;
    generate for (l = 0; l < 32; l = l + 1) begin : g_cand
        `HC(NAND2x1) u_eha (.A(vc[l]), .B(s_hi[l]), .Y(ehn_a[l]));
        `HC(NAND2x1) u_ehb (.A(vc[l]), .B(s_hi[l]), .Y(ehn_b[l]));
        `HC(NAND2x1) u_ela (.A(vc[l]), .B(segn[l]), .Y(eln_a[l]));
        `HC(NAND2x1) u_elb (.A(vc[l]), .B(segn[l]), .Y(eln_b[l]));
        `HC(INVx1)   u_eh  (.A(ehn_a[l]), .Y(eh[l]));
        `HC(NOR2x1)  u_el  (.A(vcn[l]), .B(seg_c[l]), .Y(el[l]));
        wire [3:0] xr;
        for (i = 0; i < 4; i = i + 1) begin : g_x
            `HC(AOI22x1) u_x (.A1(bk[l*4+i]),  .A2(lbk[l/2][i]),
                              .B1(bkn[l*4+i]), .B2(lbkn[l/2][i]), .Y(xr[i]));
        end
        wire s01, s23;
        `SNOR2(u_s01, xr[0], xr[1], s01);
        `SNOR2(u_s23, xr[2], xr[3], s23);
        `HC(AOI21x1) u_hg  (.A1(s01), .A2(s23), .B(ehn_b[l]), .Y(Hg[l]));
        `HC(AOI211x1) u_lg (.A1(s01), .A2(s23), .B(seg_c[l]), .C(vcn[l]), .Y(Lg[l]));
        `HC(AOI21x1) u_h   (.A1(s01), .A2(s23), .B(ehn_a[l]), .Y(H[l]));
        `HC(AOI211x1) u_ld (.A1(s01), .A2(s23), .B(seg_c[l]), .C(vcn[l]), .Y(Ld[l]));
    end endgenerate

    // ------------------------------------------------------ group-of-8 encoders
    wire [5:0]  gH [0:3], gL [0:3];
    wire [1:0]  gEhn [0:3], gEln [0:3];
    wire [31:0] fHn, fLn, pH, pL, fEh, fEl, pEh, pEl;
    generate for (g = 0; g < 4; g = g + 1) begin : g_enc
        hbm3_800g_enc8_t u_h  (.x(H[8*g +: 8]),  .xg(Hg[8*g +: 8]), .g(gH[g]), .f8n(fHn[8*g +: 8]), .p8(pH[8*g +: 8]));
        hbm3_800g_enc8_t u_l  (.x(Ld[8*g +: 8]), .xg(Lg[8*g +: 8]), .g(gL[g]), .f8n(fLn[8*g +: 8]), .p8(pL[8*g +: 8]));
        hbm3_800g_enc8_e u_eh (.x(eh[8*g +: 8]), .xn_g(ehn_a[8*g +: 8]), .xn_f(ehn_b[8*g +: 8]),
                               .gn(gEhn[g]), .f8(fEh[8*g +: 8]), .p8(pEh[8*g +: 8]));
        hbm3_800g_enc8_e u_el (.x(el[8*g +: 8]), .xn_g(eln_a[8*g +: 8]), .xn_f(eln_b[8*g +: 8]),
                               .gn(gEln[g]), .f8(fEl[8*g +: 8]), .p8(pEl[8*g +: 8]));
    end endgenerate

    // ---------------------------------------------- class 0 (H) group logic
    // u0[g]      = ~(lb & first H group is g)
    // lblow0n[g] = ~(lb & some H in a lower group)
    // (the "group g has a candidate" term is implied by the per-lane first-one
    //  signal that u0/u1 are combined with, so it is not repeated here)
    wire [1:0] prew0 [1:3];
    wire [3:0] u0 [0:3];
    wire [1:0] lblow0n [1:3];
    wire [1:0] lblow0  [1:3];
    generate
        for (c = 0; c < 2; c = c + 1) begin : g_pw0
            localparam int GC = c ? 2 : 0;
            `HC(INVx1) u_1 (.A(gH[0][GC]), .Y(prew0[1][c]));
            `SNOR2(u_2, gH[0][GC], gH[1][GC], prew0[2][c]);
            `HC(NOR3x1) u_3 (.A(gH[0][GC]), .B(gH[1][GC]), .C(gH[2][GC]), .Y(prew0[3][c]));
        end
        for (c = 0; c < 4; c = c + 1) begin : g_u0
            `HC(INVx1) u_u0 (.A(lb_u[c]), .Y(u0[0][c]));
            `SNAND2(u_u1, lb_u[4+c],  prew0[1][c/2], u0[1][c]);
            `SNAND2(u_u2, lb_u[8+c],  prew0[2][c/2], u0[2][c]);
            `SNAND2(u_u3, lb_u[12+c], prew0[3][c/2], u0[3][c]);
        end
        for (c = 0; c < 2; c = c + 1) begin : g_ll0
            `HC(NAND2x1)   u_ll1 (.A(gH[0][3+c]), .B(lb_u[4+c]), .Y(lblow0n[1][c]));
            `HC(OAI21x1)   u_ll2 (.A1(gH[0][3+c]), .A2(gH[1][3+c]), .B(lb_u[8+c]), .Y(lblow0n[2][c]));
            `HC(OAI31xp67) u_ll3 (.A1(gH[0][3+c]), .A2(gH[1][3+c]), .A3(gH[2][3+c]), .B(lb_u[12+c]), .Y(lblow0n[3][c]));
            `HC(INVx1)     u_lt1 (.A(lblow0n[1][c]), .Y(lblow0[1][c]));
            `HC(INVx1)     u_lt2 (.A(lblow0n[2][c]), .Y(lblow0[2][c]));
            `HC(INVx1)     u_lt3 (.A(lblow0n[3][c]), .Y(lblow0[3][c]));
        end
    endgenerate
    // no0 = no class-0 candidate at all; one AND2 per lane, four NOR copies
    wire [3:0]  nor01_0, nor23_0;
    wire [31:0] no0;
    generate
        for (c = 0; c < 4; c = c + 1) begin : g_n0
            `SNOR2(u_a, gH[0][(c < 2) ? 1 : 5], gH[1][(c < 2) ? 1 : 5], nor01_0[c]);
            `SNOR2(u_b, gH[2][(c < 2) ? 1 : 5], gH[3][(c < 2) ? 1 : 5], nor23_0[c]);
        end
        for (l = 0; l < 32; l = l + 1) begin : g_no0
            `HC(AND2x2) u_a (.A(nor01_0[l/8]), .B(nor23_0[l/8]), .Y(no0[l]));
        end
    endgenerate

    // ---------------------------------------------- class 1 (Ld) group logic
    wire [1:0] prew1 [1:3];
    wire [3:0] u1 [0:3];
    wire [1:0] low1 [1:3];          // some Ld in a lower group (true)
    wire low1_3n;
    `HC(NOR3x1) u_l13n (.A(gL[0][3]), .B(gL[1][3]), .C(gL[2][3]), .Y(low1_3n));
    generate
        for (c = 0; c < 2; c = c + 1) begin : g_pw1
            localparam int GC = c ? 2 : 0;
            `HC(INVx1) u_1 (.A(gL[0][GC]), .Y(prew1[1][c]));
            `SNOR2(u_2, gL[0][GC], gL[1][GC], prew1[2][c]);
            `HC(NOR3x1) u_3 (.A(gL[0][GC]), .B(gL[1][GC]), .C(gL[2][GC]), .Y(prew1[3][c]));
            `HC(BUFx2)   u_l1 (.A(gL[0][3]), .Y(low1[1][c]));
            `HC(OR2x2)   u_l2 (.A(gL[0][3]), .B(gL[1][3]), .Y(low1[2][c]));
            `HC(INVx1)   u_l3 (.A(low1_3n), .Y(low1[3][c]));
        end
        for (c = 0; c < 4; c = c + 1) begin : g_u1
            `HC(INVx1) u_u0 (.A(lb_u[c]), .Y(u1[0][c]));
            `SNAND2(u_u1, lb_u[4+c],  prew1[1][c/2], u1[1][c]);
            `SNAND2(u_u2, lb_u[8+c],  prew1[2][c/2], u1[2][c]);
            `SNAND2(u_u3, lb_u[12+c], prew1[3][c/2], u1[3][c]);
        end
    endgenerate
    wire [3:0]  nor01_1, nor23_1;
    wire [15:0] any1;
    generate
        for (c = 0; c < 4; c = c + 1) begin : g_n1
            `SNOR2(u_a, gL[0][(c < 2) ? 1 : 5], gL[1][(c < 2) ? 1 : 5], nor01_1[c]);
            `SNOR2(u_b, gL[2][(c < 2) ? 1 : 5], gL[3][(c < 2) ? 1 : 5], nor23_1[c]);
        end
        for (c = 0; c < 16; c = c + 1) begin : g_any1
            `SNAND2(u_a, nor01_1[c/4], nor23_1[c/4], any1[c]);
        end
    endgenerate

    // ------------------------------------------- early classes (Eh, El)
    // v2[g] = lb & first Eh group is g ;  v3[g] = lb & no Eh & first El group is g
    wire [3:0] lowany2, lowany3;    // some candidate in a lower group (index 0 unused)
    wire [1:0] v2 [0:3], v3 [0:3];
    wire any2a, any2b;
    wire [2:0] noEh;                // no Eh candidate at all
    wire [8:0] lbno2n;              // ~(lb & no Eh)
    wire       lbno2_g;
    `HC(INVx1)   u_la2_1 (.A(gEhn[0][0]), .Y(lowany2[1]));
    `HC(NAND2x1) u_la2_2 (.A(gEhn[0][0]), .B(gEhn[1][0]), .Y(lowany2[2]));
    `HC(NAND3x1) u_la2_3 (.A(gEhn[0][0]), .B(gEhn[1][0]), .C(gEhn[2][0]), .Y(lowany2[3]));
    `HC(INVx1)   u_la3_1 (.A(gEln[0][0]), .Y(lowany3[1]));
    `HC(NAND2x1) u_la3_2 (.A(gEln[0][0]), .B(gEln[1][0]), .Y(lowany3[2]));
    `HC(NAND3x1) u_la3_3 (.A(gEln[0][0]), .B(gEln[1][0]), .C(gEln[2][0]), .Y(lowany3[3]));
    `SNAND2(u_any2a, gEhn[0][1], gEhn[1][1], any2a);
    `SNAND2(u_any2b, gEhn[2][1], gEhn[3][1], any2b);
    generate
        for (c = 0; c < 3; c = c + 1) begin : g_noeh
            `SNOR2(u_n, any2a, any2b, noEh[c]);
        end
        for (c = 0; c < 9; c = c + 1) begin : g_lbno2n
            `SNAND2(u_n, lb_u[c], noEh[c/3], lbno2n[c]);
        end
    endgenerate
    `SINV(u_lbno2g, lbno2n[8], lbno2_g);
    // the "group has a candidate" term is implied by the per-lane first-one
    // signal these are ANDed with, so only "no candidate in a lower group" is needed
    generate for (c = 0; c < 2; c = c + 1) begin : g_v
        `HC(NOR2x1) u_v20 (.A(lbnA[2+c]), .B(gEhn[0][0]), .Y(v2[0][c]));
        `SNOR2(u_v21, lowany2[1], lbnA[2+c], v2[1][c]);
        `SNOR2(u_v22, lowany2[2], lbnA[2+c], v2[2][c]);
        `SNOR2(u_v23, lowany2[3], lbnA[2+c], v2[3][c]);
        `SNOR2(u_v30, lbno2n[c],   gEln[0][0], v3[0][c]);
        `SNOR2(u_v31, lbno2n[c],   lowany3[1], v3[1][c]);
        `SNOR2(u_v32, lbno2n[2+c], lowany3[2], v3[2][c]);
        `SNOR2(u_v33, lbno2n[2+c], lowany3[3], v3[3][c]);
    end endgenerate
    // thermometer of the early winner, group part: Gk[g] = lb&lowEh[g] | lb&noEh&lowEl[g]
    wire [3:0]  Gk;
    wire [7:0]  lbno2_q;            // lb & no Eh, per-quad leaves
    generate
        for (i = 0; i < 8; i = i + 1) begin : g_lq
            `SINV(u_b, lbno2n[4 + i/2], lbno2_q[i]);
        end
        for (g = 1; g < 4; g = g + 1) begin : g_gk
            `HC(AO22x2) u_gk (.A1(lb_u[9+g]), .A2(lowany2[g]), .B1(lbno2_g), .B2(lowany3[g]), .Y(Gk[g]));
        end
    endgenerate

    // ------------------------------------------------------- take_fresh
    // fresh_any = some lane valid, targeting this channel and not selected
    wire [31:0] ohn, eln_any;
    wire [10:0] fr1;
    wire [3:0]  fr2;
    wire [3:0]  fra, frb;
    wire [15:0] tfn;
    generate
        for (l = 0; l < 32; l = l + 1) begin : g_fr0
            `HC(INVx1)   u_ohn (.A(oh_hr[l]), .Y(ohn[l]));
            `HC(NAND2x1) u_e   (.A(vc[l]), .B(ohn[l]), .Y(eln_any[l]));
        end
        for (i = 0; i < 10; i = i + 1) begin : g_fr1
            `HC(NAND3x1) u_n (.A(eln_any[3*i]), .B(eln_any[3*i+1]), .C(eln_any[3*i+2]), .Y(fr1[i]));
        end
        `HC(NAND2x1) u_fr1_10 (.A(eln_any[30]), .B(eln_any[31]), .Y(fr1[10]));
        `HC(NOR3x1) u_fr2_0 (.A(fr1[0]), .B(fr1[1]), .C(fr1[2]),  .Y(fr2[0]));
        `HC(NOR3x1) u_fr2_1 (.A(fr1[3]), .B(fr1[4]), .C(fr1[5]),  .Y(fr2[1]));
        `HC(NOR3x1) u_fr2_2 (.A(fr1[6]), .B(fr1[7]), .C(fr1[8]),  .Y(fr2[2]));
        `HC(NOR2x1) u_fr2_3 (.A(fr1[9]), .B(fr1[10]),             .Y(fr2[3]));
        for (c = 0; c < 4; c = c + 1) begin : g_fr3
            `HC(NAND2x1) u_a (.A(fr2[0]), .B(fr2[1]), .Y(fra[c]));
            `HC(NAND2x1) u_b (.A(fr2[2]), .B(fr2[3]), .Y(frb[c]));
        end
        for (c = 0; c < 16; c = c + 1) begin : g_tfn
            `HC(AOI22x1) u_t (.A1(lb_t[c]), .A2(fra[c/4]), .B1(lb_t[c]), .B2(frb[c/4]), .Y(tfn[c]));
        end
    endgenerate
    wire tfn_x;
    `HC(AOI22x1) u_tfx (.A1(lb_u[13]), .A2(fra[0]), .B1(lb_u[13]), .B2(frb[0]), .Y(tfn_x));
    `HC(INVx1)   u_tf  (.A(tfn_x), .Y(tf));
    // sel_valid_next = load_b ? fresh_any : sel_valid
    `HC(AOI222xp33) u_svn_nxt (.A1(lb_u[14]), .A2(fra[1]), .B1(lb_u[14]), .B2(frb[1]),
                               .C1(lbnA[0]), .C2(sv), .Y(sv_nxt_n));
    hbm3_800g_ffr0 u_sv     (.clk(clk), .rst_n(rst_n), .dn(sv_nxt_n), .q(sv));
    hbm3_800g_ffr0 u_sv_out (.clk(clk), .rst_n(rst_n), .dn(sv_nxt_n), .q(sv_out));

    // ------------------------------------------------- per-lane next state
    generate for (l = 0; l < 32; l = l + 1) begin : g_ns
        localparam int G = l / 8;
        localparam int K = l % 8;
        localparam int CP = K / 4;

        // ---- one-hot select: oh_next = lb ? winner : oh
        wire c2n, a2, e23n, z;
        `HC(NAND2x1) u_c2n  (.A(lbn_l[l]), .B(oh_hr[l]), .Y(c2n));
        `HC(OAI21x1) u_a2   (.A1(fHn[l]), .A2(u0[G][K/2]), .B(c2n), .Y(a2));
        `HC(AOI22x1) u_e23n (.A1(fEh[l]), .A2(v2[G][CP]), .B1(fEl[l]), .B2(v3[G][CP]), .Y(e23n));
        `HC(OAI22x1) u_z    (.A1(fLn[l]), .A2(u1[G][K/2]), .B1(e23n), .B2(any1[l/2]), .Y(z));
        `HC(AOI21x1) u_ohn1 (.A1(no0[l]), .A2(z), .B(a2), .Y(oh_nxt_n[l]));
        `HC(AOI21x1) u_ohn2 (.A1(no0[l]), .A2(z), .B(a2), .Y(oh_nxt_n2[l]));

        // ---- thermometer terms
        wire kt1n, v1n, zs, lbphn, p0;
        if (G == 0) begin : g_k0
            `HC(AOI22x1)  u_kt1n (.A1(lb_l[l]), .A2(pEh[l]), .B1(lbno2_q[l/4]), .B2(pEl[l]), .Y(kt1n));
            `HC(NAND2x1)  u_v1n  (.A(pL[l]), .B(lb_l[l]), .Y(v1n));
            `HC(AND2x2)   u_p0   (.A(lb_l[l]), .B(pH[l]), .Y(p0));
        end else begin : g_k
            `HC(AOI221x1) u_kt1n (.A1(lb_l[l]), .A2(pEh[l]), .B1(lbno2_q[l/4]), .B2(pEl[l]), .C(Gk[G]), .Y(kt1n));
            `HC(OAI21x1)  u_v1n  (.A1(low1[G][CP]), .A2(pL[l]), .B(lb_l[l]), .Y(v1n));
            `HC(NAND2x1)  u_lbph (.A(lb_l[l]), .B(pH[l]), .Y(lbphn));
            `HC(NAND2x1)  u_p0   (.A(lblow0n[G][CP]), .B(lbphn), .Y(p0));
        end
        `HC(OAI21x1) u_zs (.A1(kt1n), .A2(any1[l/2]), .B(v1n), .Y(zs));

        // seg_next = lb & T[l] | seg & ~take_fresh
        `HC(AOI221x1) u_segn (.A1(no0[l]), .A2(zs), .B1(seg[l]), .B2(tfn[l/2]), .C(p0), .Y(seg_nxt_n[l]));

        // s_hi_next = lb & T[l-1] | ~take_fresh & (lb ? seg : s_hi)
        wire hs;
        `HC(AO22x2) u_hs (.A1(lb_l[l]), .A2(seg[l]), .B1(lbn_l[l]), .B2(s_hi[l]), .Y(hs));
        if (l == 0) begin : g_s0
            `HC(NAND2x1) u_shn (.A(hs), .B(tfn[0]), .Y(s_hi_nxt_n[l]));
        end else if (K == 0) begin : g_sk0
            `HC(AOI221x1) u_shn (.A1(no0[l]), .A2(g_ns[l-1].zs), .B1(hs), .B2(tfn[l/2]),
                                 .C(lblow0[G][0]), .Y(s_hi_nxt_n[l]));
        end else begin : g_sk
            `HC(AOI221x1) u_shn (.A1(no0[l]), .A2(g_ns[l-1].zs), .B1(hs), .B2(tfn[l/2]),
                                 .C(g_ns[l-1].p0), .Y(s_hi_nxt_n[l]));
        end

        // ---- registers
        hbm3_800g_ffr0 u_oh   (.clk(clk), .rst_n(rst_n), .dn(oh_nxt_n[l]),   .q(oh_hr[l]));
        hbm3_800g_ffr1 u_seg  (.clk(clk), .rst_n(rst_n), .dn(seg_nxt_n[l]),  .q(seg[l]));
        hbm3_800g_ffr1 u_segc (.clk(clk), .rst_n(rst_n), .dn(seg_nxt_n[l]),  .q(seg_c[l]));
        hbm3_800g_ffr1 u_shi  (.clk(clk), .rst_n(rst_n), .dn(s_hi_nxt_n[l]), .q(s_hi[l]));
        `HC(INVx1) u_segn_i (.A(seg[l]), .Y(segn[l]));
        for (c = 0; c < NLEAF/6; c = c + 1) begin : g_m
            wire ohm;
            hbm3_800g_ffr0 u_ff (.clk(clk), .rst_n(rst_n),
                                 .dn((c < 3) ? oh_nxt_n[l] : oh_nxt_n2[l]), .q(ohm));
            for (i = 0; i < 6; i = i + 1) begin : g_b
                `HC(BUFx2) u_b (.A(ohm), .Y(oh_leaf[l*NLEAF + c*6 + i]));
            end
        end
    end endgenerate
endmodule

// One-hot 32:1 AND-OR mux, W bits sharing one set of select leaves.
(* keep_hierarchy *)
module hbm3_800g_ohmux #(
    parameter int W = 9
) (
    input  wire [31:0]     sel,     // one-hot (or all zero)
    input  wire [32*W-1:0] d,       // [lane*W + bit]
    output wire [W-1:0]    y
);
    genvar b, j;
    generate for (b = 0; b < W; b = b + 1) begin : g_b
        wire [15:0] a;
        wire [5:0]  n;
        wire [1:0]  r;
        for (j = 0; j < 16; j = j + 1) begin : g_a
            `HC(AOI22xp5) u_a (.A1(d[(2*j)*W + b]),   .A2(sel[2*j]),
                               .B1(d[(2*j+1)*W + b]), .B2(sel[2*j+1]), .Y(a[j]));
        end
        `HC(NAND3x1) u_n0 (.A(a[0]),  .B(a[1]),  .C(a[2]),  .Y(n[0]));
        `HC(NAND3x1) u_n1 (.A(a[3]),  .B(a[4]),  .C(a[5]),  .Y(n[1]));
        `HC(NAND3x1) u_n2 (.A(a[6]),  .B(a[7]),  .C(a[8]),  .Y(n[2]));
        `HC(NAND3x1) u_n3 (.A(a[9]),  .B(a[10]), .C(a[11]), .Y(n[3]));
        `HC(NAND2x1) u_n4 (.A(a[12]), .B(a[13]),            .Y(n[4]));
        `HC(NAND2x1) u_n5 (.A(a[14]), .B(a[15]),            .Y(n[5]));
        `HC(NOR3x1)  u_r0 (.A(n[0]), .B(n[1]), .C(n[2]), .Y(r[0]));
        `HC(NOR3x1)  u_r1 (.A(n[3]), .B(n[4]), .C(n[5]), .Y(r[1]));
        `SNAND2(u_y, r[0], r[1], y[b]);
    end endgenerate
endmodule

// host_ready for one lane: OR over the 16 channels of (selected & egress_ready).
(* keep_hierarchy *)
module hbm3_800g_hr16 (
    input  wire [15:0] sel_oh,
    input  wire [15:0] er,
    output wire        hr
);
    wire [7:0] a;
    wire [3:0] n;
    wire [1:0] r;
    genvar j;
    generate
        for (j = 0; j < 8; j = j + 1) begin : g_a
            `HC(AOI22x1) u_a (.A1(sel_oh[2*j]), .A2(er[2*j]), .B1(sel_oh[2*j+1]), .B2(er[2*j+1]), .Y(a[j]));
        end
        for (j = 0; j < 4; j = j + 1) begin : g_n
            `HC(NAND2x1) u_n (.A(a[2*j]), .B(a[2*j+1]), .Y(n[j]));
        end
    endgenerate
    `HC(NOR2x1)  u_r0 (.A(n[0]), .B(n[1]), .Y(r[0]));
    `HC(NOR2x1)  u_r1 (.A(n[2]), .B(n[3]), .Y(r[1]));
    `SNAND2(u_hr, r[0], r[1], hr);
endmodule

`endif
