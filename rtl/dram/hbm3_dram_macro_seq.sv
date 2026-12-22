// ============================================================================
// hbm3_dram_macro_seq.sv -- drives the SKY130 DRAM macro (scripts/dram_macro)
//
// Same interface as hbm3_dram_array (open_hbm3_dram.sv), so it replaces the
// behavioural array: it turns the ACT / PRE / REF / WR / RD pulses of the
// digital part into the pins of the full-custom macro and returns the read
// word. Synthesizable (standard cells); the macro is a hard macro.
//
// Macro (dram_macro_16x16x576): 16 banks x ROWS rows x one 576-bit word per
// row (test capacity: 147 456 bits for ROWS = 16). Pins:
//   IN / INB[b*ROWS + r]  row select of the word-line driver (true and complement)
//   EQ[b]   bit-line equaliser, SAE[b] / SAEB[b] sense-amplifier enables,
//   CSL[b]  column gate of bank b onto the global data lines
//   GEQ, GSAE, GSAEB, DSEL  data-line amplifier: equalise, latch, select to DL / DLB
//   DL / DLB[575:0]  data-line pins: written through tristate drivers, read
//
// Capacity: only act_row[RB-1:0] is decoded and the column address is not
// (one word per row); the other address bits are flagged in simulation.
//
// Timing (wck = dclk / 4; P1..P3 = wck rising edges, P1 three wck after the dclk
// edge that launched the request (sy); the digital captures rd_data two dclk
// edges later). Taken from the transistor-level runs of the macro netlist
// (spice/sky130/run_macro.py):
//   ACT   P1 EQ off   P2 IN on (word-line ~2 ns later)   P0 SAE on (10 ns after IN)
//   PRE   P1 IN off                                      P3 SAE off    next P1 EQ on
//   REF   ACT of row ref_row in every bank, PRE three dclk cycles later
// EQ is off one wck before IN: each EQ line (2.8 .. 3.6 pF) has a buf_16 and reaches the macro
// 1.3 .. 2 ns after the row selects of the same edge (die24 routed: FF IN <= 2.1 ns, EQ >= 3.4 ns
// after wck), so with both at P1 the word line rose with the equaliser still on (timed GLS,
// SEAM_AUDIT F11).
//   WR    P1 GEQ off, data on DL / DLB   P1n DSEL on   P2 CSL on   P3n CSL off
//         P0 drivers and DSEL off        P0n GEQ on
//   RD    P1 GEQ off   P1n CSL on   P2n GSAE on   P3 CSL off, DSEL on
//         P0n rd_data captured, GSAE / DSEL off, GEQ on
// (P1n etc.: the falling wck edge after P1.) One column operation per dclk
// cycle, back to back.
// ============================================================================
`ifndef HBM3_DRAM_MACRO_SEQ_SV
`define HBM3_DRAM_MACRO_SEQ_SV
`default_nettype none

module hbm3_dram_macro_seq #(
    parameter int ROWS = 16,
    parameter int RB   = 4                     // log2(ROWS)
) (
    input  wire                 wck,
    input  wire                 clk,            // dclk
    input  wire                 sy,             // wck-domain phase pulse (hbm3_dram_wckctl sy_q)
    input  wire [7:0]           rw_g,           // {wr_en, rd_en} x 4: copies for the column regions
    input  wire                 rst_n,
    // from the digital part (hbm3_dram_array interface)
    input  wire                 act_en,
    input  wire [3:0]           act_bank,
    input  wire [13:0]          act_row,
    input  wire [15:0]          pre_bank_oh,
    input  wire                 ref_en,
    input  wire [13:0]          ref_row,
    input  wire                 wr_en,
    input  wire [3:0]           wr_bank,
    input  wire [5:0]           wr_col,
    input  wire [575:0]         wr_data,
    input  wire                 rd_en,
    input  wire [3:0]           rd_bank,
    input  wire [5:0]           rd_col,
    output reg  [575:0]         rd_data,
    // to the macro
    output wire [16*ROWS-1:0]   m_in,
    output wire [16*ROWS-1:0]   m_inb,
    output reg  [15:0]          m_eq,
    output reg  [15:0]          m_sae,
    output reg  [15:0]          m_saeb,
    output reg  [15:0]          m_csl,
    output reg                  m_geq,
    output reg                  m_gsae,
    output reg                  m_gsaeb,
    output reg                  m_dsel,
    inout  wire [575:0]         m_dl,
    inout  wire [575:0]         m_dlb
);
    // ---- phase of wck within the dclk cycle --------------------------------
    // From sy, a wck-domain pulse of the die's phase logic (hbm3_dram_wckctl sy_q, the decode of
    // the lanes' load strobe, high in the wck cycle after the rising dclk edge E at the divider).
    // One kept flop here (sy_m), one per region (sy_r: four for the banks, four for the column
    // groups, and the central counter's own), one in every phase copy: every copy loads 2 at E + 3,
    // so P1 is the
    // wck edge E + 3 at every corner, three wck after the dclk edge that launched the command (as
    // the lanes' load strobe). die30 and earlier sampled the dclk clock net on the falling wck edge
    // instead: P1 came 1 wck after E at TT / FF and 2 wck after at SS (the sampled edge moved with
    // the dclk tree's insertion), the commands from dclk reach the sequencer up to 8.9 ns (TT) /
    // 15.7 ns (SS) after E, and the SDC's 4-wck multicycle path hid it (docs/SEAM_AUDIT.md F24)
    // die31: sy_m drove the 33 copies across the core in one wck (SS -1.18 ns at the 4.25 ns
    // placement clock); the regional flop splits that wire into two wck paths
    wire sy_m, sy_rc;
    wire [3:0] sy_rb, sy_rg;
    hbm3_dram_ff u_sym (.clk(wck), .rst_n(rst_n), .d(sy), .q(sy_m));
    hbm3_dram_ff u_syc (.clk(wck), .rst_n(rst_n), .d(sy_m), .q(sy_rc));
    genvar gs;
    for (gs = 0; gs < 4; gs = gs + 1) begin : g_sy
        hbm3_dram_ff u_syb (.clk(wck), .rst_n(rst_n), .d(sy_m), .q(sy_rb[gs]));   // banks 4gs .. 4gs+3
        hbm3_dram_ff u_syg (.clk(wck), .rst_n(rst_n), .d(sy_m), .q(sy_rg[gs]));   // groups 4gs .. 4gs+3
    end
    reg sy_c;
    reg [1:0] ph;                   // 1 at P1, 2 at P2, 3 at P3, 0 at P0
    // ph_f: a copy of ph for the falling-edge column controls only (kept in synthesis), so that
    // their half-cycle paths start next to them and not on the net of ph across the die core
    // (instances of the keep_hierarchy registers of open_hbm3_dram.sv: yosys merges equal flops
    // otherwise, also flops written as separate always blocks)
    wire [1:0] ph_nx = sy_c ? 2'd2 : ph + 2'd1;              // P1: next is P2
    // the copies advance from ph (rising-edge flops only, no half-cycle path from the falling-edge
    // pulse): they equal ph from one wck cycle after the alignment after reset on, long
    // before the first command
    wire [1:0] ph_cp = ph + 2'd1;
    wire [1:0] ph_f;
    hbm3_dram_reg #(.W(2)) u_phf (.clk(wck), .rst_n(rst_n), .d(ph_cp), .q(ph_f));
    always @(posedge wck or negedge rst_n)
        if (!rst_n) begin sy_c <= 1'b0; ph <= 2'd0; end
        else begin sy_c <= sy_rc; ph <= ph_nx; end
    // the current wck rising edge is P1. Decoded from the phase counter (rising-edge flops: a
    // full wck cycle to every load), not from a decode of a falling-edge sample only half a
    // cycle before (die22: that half cycle did not reach the row and column registers along the
    // 3.2 mm and 1.6 mm edges of the macro). Once sy
    // has aligned ph (one dclk cycle after the divider starts, long before the first command) ph
    // is 1 at every P1.
    wire p1 = (ph == 2'd1);
    wire p2 = (ph == 2'd2);
    wire p3 = (ph == 2'd3);
    wire p0 = (ph == 2'd0);

    // ---- rows -------------------------------------------------------------
    // per bank: the row registers of a bank sit with its word-line inputs along the 1.6 mm left
    // edge of the macro; every bank has its own copy of the phase counter (keep_hierarchy
    // register instance), so that P1 / P3 reach its registers within a wck cycle. The refresh
    // state machine is per bank too (die23: one shared copy reached the 512 row registers along
    // the edge 3.2 ns late at SS, and ph reached it 1.8 ns late); all copies take the same ref_en /
    // ref_row at the same P1 and stay equal.
    reg  [15:0] act_p, pre_p, eq_p;
    reg  [RB-1:0] row_q [0:15];
    genvar gb;
    for (gb = 0; gb < 16; gb = gb + 1) begin : g_bank
        // the bank's own phase counter (same alignment as ph, from its region's sy_rb flop: one wck
        // to every copy, timed as any wck path): no wire from the central counter across the macro
        wire [1:0] ph_b;
        wire [3:0] oh_b;                // ph_b one-hot, its own flops (no decode after them)
        hbm3_dram_phase u_phb (.wck(wck), .rst_n(rst_n), .sy(sy_rb[gb / 4]), .ph(ph_b), .oh(oh_b));
        wire p1_b = oh_b[1];
        wire p2_b = oh_b[2];
        wire p3_b = oh_b[3];
        wire p0_b = oh_b[0];
        // the bank's copy of the refresh state machine (keep_hierarchy register: not merged)
        // the row is held one-hot and the states 0 / 3 as their own flags (die32: ref_r -> IN / INB
        // through a 4-to-16 decode and ref_st -> in_h, SS -0.16 ns at 5 ns)
        wire [1:0]      ref_st;
        wire [ROWS-1:0] ref_h;
        wire            ref_z, ref_3;
        reg  [1:0]      ref_st_d;
        reg  [ROWS-1:0] ref_h_d;
        always @(*) begin
            ref_st_d = ref_st; ref_h_d = ref_h;
            if (p1_b)
                case (ref_st)
                    2'd0: if (ref_en) begin ref_h_d = {{(ROWS-1){1'b0}}, 1'b1} << ref_row[RB-1:0]; ref_st_d = 2'd1; end
                    2'd1: ref_st_d = 2'd2;
                    2'd2: ref_st_d = 2'd3;
                    default: ref_st_d = 2'd0;
                endcase
        end
        // ref_z / ref_3 reset to 0 although ref_st resets to 0: the first P1 after reset comes
        // dclk cycles later, by then they equal (ref_st == 0) / (ref_st == 3)
        hbm3_dram_reg #(.W(4 + ROWS)) u_refb (.clk(wck), .rst_n(rst_n),
            .d({ref_st_d, ref_st_d == 2'd0, ref_st_d == 2'd3, ref_h_d}), .q({ref_st, ref_z, ref_3, ref_h}));
        wire ref_act = ref_z && ref_en;                // refresh: activate row ref_row of every bank
        wire ref_pre = ref_3;                          // precharge three cycles later (row open
                                                       // from P2, sensed from P0: 5 wck of restore)
        // the bank's row selects are its own registers (not slices of the shared output vector
        // written from 16 always blocks: yosys then sees a non-constant async reset value for the
        // whole vector and the routed die22 netlist had every IN / INB pin tied to a constant)
        reg [ROWS-1:0] in_q, inb_q;
        reg            in_p;            // ACT / REF taken at P1: open the row at P2
        // its row, one-hot: decoded at P1 from act_row / ref_row (dclk paths, three wck), so that the
        // P1 -> P2 path into in_q / inb_q is an OR, not a 4-to-16 decode (die31: in_r -> inb_q,
        // six gates, SS -0.44 ns at 5 ns)
        reg [ROWS-1:0] in_h;
        assign m_in[gb*ROWS +: ROWS] = in_q;
        assign m_inb[gb*ROWS +: ROWS] = inb_q;
        always @(posedge wck or negedge rst_n)
            if (!rst_n) begin
                in_q <= '0; inb_q <= '1; m_eq[gb] <= 1'b1;
                m_sae[gb] <= 1'b0; m_saeb[gb] <= 1'b1; in_p <= 1'b0; in_h <= '0;
                act_p[gb] <= 1'b0; pre_p[gb] <= 1'b0; eq_p[gb] <= 1'b0; row_q[gb] <= '0;
            end else begin
                if (p1_b) begin
                    if (eq_p[gb]) begin m_eq[gb] <= 1'b1; eq_p[gb] <= 1'b0; end
                    if (pre_bank_oh[gb]) begin
                        in_q <= '0; inb_q <= '1;
                        pre_p[gb] <= 1'b1;
                    end
                    // ACT / REF: equaliser off now, the row select one wck later (P2)
                    if (act_en && act_bank == gb) begin
                        m_eq[gb] <= 1'b0; in_p <= 1'b1; in_h <= {{(ROWS-1){1'b0}}, 1'b1} << act_row[RB-1:0];
                        row_q[gb] <= act_row[RB-1:0];
                    end
                    if (ref_act) begin
                        m_eq[gb] <= 1'b0; in_p <= 1'b1; in_h <= {{(ROWS-1){1'b0}}, 1'b1} << ref_row[RB-1:0];
                    end
                    if (ref_pre) begin
                        in_q <= in_q & ~ref_h; inb_q <= inb_q | ref_h;
                        pre_p[gb] <= 1'b1;
                    end
                end
                if (p2_b && in_p) begin
                    in_q <= in_q | in_h; inb_q <= inb_q & ~in_h;
                    in_p <= 1'b0; act_p[gb] <= 1'b1;
                end
                if (p0_b && act_p[gb]) begin m_sae[gb] <= 1'b1; m_saeb[gb] <= 1'b0; act_p[gb] <= 1'b0; end
                if (p3_b && pre_p[gb]) begin
                    m_sae[gb] <= 1'b0; m_saeb[gb] <= 1'b1; pre_p[gb] <= 1'b0; eq_p[gb] <= 1'b1;
                end
            end
    end

    // ---- columns ----------------------------------------------------------
    // half steps of a column operation: h0 = P1, h1 = falling edge after P1,
    // h2 = P2, ... h6 = P0, h7 = falling edge after P0. Each control is the AND
    // of a flop on the rising and a flop on the falling wck edge, so that its
    // window can open and close on either edge:
    //   RD  GEQ off h0..h7, CSL h1..h4, GSAE h3..h7, DSEL h4..h7, capture at h7
    //   WR  GEQ off h0..h7, drivers h0..h6, DSEL h1..h6, CSL h2..h5
    reg         op_rd, op_wr;
    reg  [3:0]  cb;
    // copies for the falling-edge controls (as ph_f): op_rd, op_wr, cb change only at P1
    wire        op_rd_f, op_wr_f;
    wire [3:0]  cb_f;
    hbm3_dram_reg #(.W(6)) u_opf (.clk(wck), .rst_n(rst_n),
        .d(p1 ? {rd_en, wr_en, wr_en ? wr_bank : rd_bank} : {op_rd_f, op_wr_f, cb_f}),
        .q({op_rd_f, op_wr_f, cb_f}));
    // the bank as a one-hot word, decoded on the rising edge: the falling-edge CSL register only
    // copies it (no decode in its half cycle)
    wire [15:0] cbh_f;
    hbm3_dram_reg #(.W(16)) u_cbh (.clk(wck), .rst_n(rst_n),
        .d(p1 ? (16'd1 << (wr_en ? wr_bank : rd_bank)) : cbh_f), .q(cbh_f));
    reg         geq_p, dsel_p;
    reg  [15:0] csl_p;
    always @(posedge wck or negedge rst_n)
        if (!rst_n) begin
            op_rd <= 1'b0; op_wr <= 1'b0; cb <= '0;
            geq_p <= 1'b1; dsel_p <= 1'b0; csl_p <= '0;
        end else begin
            if (p1) begin                                           // h0
                op_rd <= rd_en; op_wr <= wr_en;
                cb <= wr_en ? wr_bank : rd_bank;
                geq_p <= !(rd_en || wr_en);
                dsel_p <= wr_en;
                csl_p <= '0;
                if (rd_en) csl_p[rd_bank] <= 1'b1;
            end
            if (p2 && op_wr) csl_p[cb] <= 1'b1;                     // h2
            if (p3 && op_rd) begin csl_p <= '0; dsel_p <= 1'b1; end // h4
            if (p0) begin                                           // h6
                geq_p <= 1'b1;
                if (op_wr) begin dsel_p <= 1'b0; csl_p <= '0; end
            end
        end
    // falling-edge column controls. Their next value is computed on the rising edge before
    // (from the values ph_f, op_*_f and cbh_f take at that edge) into fnx; the falling-edge
    // registers only copy it, so that no logic sits in their half cycle (SS: the decode missed
    // it by 0.35 ns after routing). Same sequence as a case on ph_f at the falling edge:
    //   ph 2 (h1): GEQ off, CSL on (read or write), DSEL on (write)
    //   ph 3 (h3): GSAE and DSEL on (read)       ph 0 (h5): CSL off
    //   ph 1 (h7): GEQ on, DSEL and GSAE off (the read word is captured in the groups)
    reg         geq_n, dsel_n, gsae_n;
    reg  [15:0] csl_n;
    reg  [18:0] fnx;
    wire        ord_nx = p1 ? rd_en : op_rd_f;           // op_rd_f / op_wr_f / cbh_f after this edge
    wire        owr_nx = p1 ? wr_en : op_wr_f;
    wire [15:0] cbh_nx = p1 ? (16'd1 << (wr_en ? wr_bank : rd_bank)) : cbh_f;
    reg         g_v, d_v, s_v;
    reg  [15:0] c_v;
    always @(*) begin
        // hold: fnx itself, which the falling-edge flops copied half a cycle ago (equal to them at
        // this edge; die32: the feedback from gsae_n was a half-cycle path, SS -0.31 ns)
        {g_v, d_v, s_v, c_v} = fnx;
        case (ph_cp)
            2'd2: begin
                if (ord_nx || owr_nx) begin g_v = 1'b0; c_v = cbh_nx; end
                if (owr_nx) d_v = 1'b1;
            end
            2'd3: if (ord_nx) begin s_v = 1'b1; d_v = 1'b1; end
            2'd0: c_v = '0;
            2'd1: begin g_v = 1'b1; d_v = 1'b0; s_v = 1'b0; end
        endcase
    end
    always @(posedge wck or negedge rst_n)
        if (!rst_n) fnx <= {1'b1, 1'b0, 1'b0, 16'd0};
        else        fnx <= {g_v, d_v, s_v, c_v};
    always @(negedge wck or negedge rst_n)
        if (!rst_n) {geq_n, dsel_n, gsae_n, csl_n} <= {1'b1, 1'b0, 1'b0, 16'd0};
        else        {geq_n, dsel_n, gsae_n, csl_n} <= fnx;
    always @(*) begin
        m_csl   = csl_p & csl_n;
        m_geq   = geq_p & geq_n;
        m_dsel  = dsel_p & dsel_n;
        m_gsae  = gsae_n;
        m_gsaeb = !gsae_n;
    end
    // write data and drivers, in 16 groups of 36 columns along the 3.2 mm bottom edge of the
    // macro; every group has its own P1 register (kept apart in synthesis) next to its loads
    localparam int NG = 16, GW = 576 / NG;
    // read: the same drivers precharge DL and DLB to VDD from P1 to P2 (rp_g), released a wck
    // before DSEL opens at P3. The macro passes its data onto DL through an n-channel switch
    // (DSEL): a 0 pulls the precharged line down hard, a 1 leaves it at VDD; without the
    // precharge a 1 reached VDD - Vt at most (~1.0 V at SS) and from a low line only VDD / 2 +
    // 0.08 V at the capture (spice/sky130/run_macro.py DIE_IO=1, M2; docs/SEAM_AUDIT.md F13)
    reg  [575:0] wd;
    reg  [NG-1:0] we_g, rp_g;
    genvar gg;
    for (gg = 0; gg < NG; gg = gg + 1) begin : g_wr
        // the group's own phase counter (as the banks'): P1 / P0 of the group from it
        wire [1:0] ph_g;
        wire [3:0] oh_g;
        hbm3_dram_phase u_phg (.wck(wck), .rst_n(rst_n), .sy(sy_rg[gg / 4]), .ph(ph_g), .oh(oh_g));
        wire p1_g = oh_g[1];
        wire wr_g = rw_g[4 + gg / 4];   // the region's copies of wr_en / rd_en (equal to them)
        wire rd_e = rw_g[gg / 4];
        always @(posedge wck or negedge rst_n)
            if (!rst_n) begin we_g[gg] <= 1'b0; rp_g[gg] <= 1'b0; wd[gg*GW +: GW] <= '0; end
            else begin
                if (p1_g) begin
                    we_g[gg] <= wr_g || rd_e;
                    rp_g[gg] <= rd_e && !wr_g;
                    if (wr_g) wd[gg*GW +: GW] <= wr_data[gg*GW +: GW];
                    else if (rd_e) wd[gg*GW +: GW] <= '1;
                end else if (oh_g[2] && rp_g[gg]) begin
                    we_g[gg] <= 1'b0;
                    rp_g[gg] <= 1'b0;
                end else if (oh_g[0]) we_g[gg] <= 1'b0;
            end
        // read capture at h7 (the falling edge after P0) only: the digital part takes the word at
        // a later dclk edge. The enable is local to the group: the group's own copies of the phase
        // and of the read flag (rising edge, full cycle from P1), a falling-edge flop set at h5
        // (ph == 0 there; a half cycle, but on wires inside the group) and the capture at h7, a
        // full cycle after it
        wire       rd_g, capn_g;
        hbm3_dram_ff  u_rdg (.clk(wck), .rst_n(rst_n), .d(p1_g ? rd_e : rd_g), .q(rd_g));
        hbm3_dram_ffn u_capn (.clk(wck), .rst_n(rst_n), .d(oh_g[0] && rd_g), .q(capn_g));
        always @(negedge wck or negedge rst_n)
            if (!rst_n) rd_data[gg*GW +: GW] <= '0;
            else if (capn_g) rd_data[gg*GW +: GW] <= m_dl[gg*GW +: GW];
    end
    // tristate standard cells (the data lines float while the macro drives them during a read)
    genvar gi;
`ifdef SYNTHESIS
    for (gi = 0; gi < 576; gi = gi + 1) begin : g_drv
        wire we_b = !we_g[gi / GW];
        sky130_fd_sc_hd__ebufn_2 u_dl  (.A(wd[gi]),  .TE_B(we_b), .Z(m_dl[gi]));
        sky130_fd_sc_hd__ebufn_2 u_dlb (.A(!wd[gi] || rp_g[gi / GW]), .TE_B(we_b), .Z(m_dlb[gi]));
    end
`else
    for (gi = 0; gi < 576; gi = gi + 1) begin : g_drv
        assign m_dl[gi]  = we_g[gi / GW] ? wd[gi]  : 1'bz;
        assign m_dlb[gi] = we_g[gi / GW] ? (~wd[gi] | rp_g[gi / GW]) : 1'bz;
    end
`endif

`ifndef SYNTHESIS
    always @(posedge clk) begin
        if (act_en && act_row[13:RB] != '0)
            $display("[MACRO-SEQ] row %0d beyond the %0d rows of the test macro: aliases row %0d", act_row, ROWS, act_row[RB-1:0]);
        if ((wr_en && wr_col != 0) || (rd_en && rd_col != 0))
            $display("[MACRO-SEQ] column %0d: the test macro has one word per row (aliases column 0)", wr_en ? wr_col : rd_col);
    end
`endif
endmodule

`default_nettype wire
`endif

// falling-edge flop kept as its own instance (as hbm3_dram_ff of open_hbm3_dram.sv: yosys merges
// equal flops otherwise)
(* keep_hierarchy *)
module hbm3_dram_ffn (
    input  wire clk,
    input  wire rst_n,
    input  wire d,
    output reg  q
);
    always @(negedge clk or negedge rst_n)
        if (!rst_n) q <= 1'b0;
        else        q <= d;
endmodule

// phase of wck within the dclk cycle (as ph of hbm3_dram_macro_seq: aligned by the wck-domain
// pulse via sy_m and a regional flop, P1 at E + 3): one per bank and per column group, kept apart in synthesis
(* keep_hierarchy *)
module hbm3_dram_phase (
    input  wire       wck,
    input  wire       rst_n,
    input  wire       sy,
    output reg  [1:0] ph,
    output reg  [3:0] oh            // one-hot of ph (oh[k] = (ph == k)), registered
);
    reg c;
    wire [1:0] nx = c ? 2'd2 : ph + 2'd1;
    always @(posedge wck or negedge rst_n)
        if (!rst_n) begin c <= 1'b0; ph <= 2'd0; oh <= 4'b0001; end
        else begin c <= sy; ph <= nx; oh <= 4'b0001 << nx; end
endmodule
