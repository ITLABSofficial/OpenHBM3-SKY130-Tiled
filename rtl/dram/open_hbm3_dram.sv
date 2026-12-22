// ============================================================================
// open_hbm3_dram.sv -- DRAM side of the pin-level channel, synthesizable
//
// The device at the other end of open_hbm3_ch_top's pins: command / address
// receiver, command decoder, bank state, mode register, refresh counter,
// write data path (DDR capture, framing, DBI decode), read data path (DBI
// encode, serializer, output enable) and the interface to the cell array.
// Pin behaviour is the one of tb/hbm3_dram_pin_model.sv, which stays in the
// testbench as the reference: the testbench compares the pins of this
// device with the model in every UI.
//
// Clocks
//   wck    4.6 GHz, from the host; data on both edges
//   ck     1.15 GHz command clock from the host; R / C on both edges
//   dclk   wck / 4, made here. The divider is released a fixed number of wck
//          cycles (CK_PH) after the first rising CK edge seen after reset
//          (CK sampled on the falling wck edge), so dclk rises 3 wck periods
//          after every rising CK edge: in the middle of the time in which
//          both halves of a command word are stable. CK_PH is this device's
//          WCK-to-CK phase setting.
//
// Timing of a command whose first half is on the pins at CK rising edge n
// (E = the wck rising edge that launched it at the host):
//   read data / RDTR beat / training-mode switch : first UI at E + 4 RL wck
//   write data                                   : first UI at E + 4 WL - 1 wck
//                                                  (the host launches write
//                                                  data one wck before the
//                                                  CK-aligned point)
//
// Cell array: hbm3_dram_array (below). In simulation a behavioural sparse
// memory; in synthesis a black box: the array, its sense amplifiers and row
// / column decoders are full-custom (cell and sense amplifier at transistor
// level: spice/dram). Interface: activate / precharge / refresh pulses with
// bank and row, synchronous column write and read of one 576-bit word
// (512 data + 64 ECC bits = one 8-UI burst on 72 lanes).
//
// The command encoding is the one of hbm3_ch_ctrl (this project's own, not
// the JEDEC bit assignment): word {r_fall, r_rise}, [15:13] opcode, [12]
// even parity, [11:0] payload.
// ============================================================================
`ifndef OPEN_HBM3_DRAM_SV
`define OPEN_HBM3_DRAM_SV
`default_nettype none

// ----------------------------------------------------------------------------
// cell array macro
// ----------------------------------------------------------------------------
`ifdef DRAM_SKY130_MACRO
// SKY130 test chip: the full-custom macro (16 banks x 16 rows x 576 bits) and
// its sequencer (rtl/dram/hbm3_dram_macro_seq.sv); the macro is simulated by
// its pin-level model (rtl/dram/hbm3_dram_macro_model.sv)
module hbm3_dram_array (
    input  wire         wck,
    input  wire         clk,
    input  wire         sy,              // wck-domain phase pulse for the sequencer (hbm3_dram_wckctl sy_q)
    input  wire [7:0]   rw_g,            // {wr_en, rd_en} x 4: the digital's copies for the column regions
    input  wire         act_en,
    input  wire [3:0]   act_bank,
    input  wire [13:0]  act_row,
    input  wire [15:0]  pre_bank_oh,
    input  wire         ref_en,
    input  wire [13:0]  ref_row,
    input  wire         wr_en,
    input  wire [3:0]   wr_bank,
    input  wire [5:0]   wr_col,
    input  wire [575:0] wr_data,
    input  wire         rd_en,
    input  wire [3:0]   rd_bank,
    input  wire [5:0]   rd_col,
    output wire [575:0] rd_data
);
    localparam int ROWS = 16;
    wire [16*ROWS-1:0] m_in, m_inb;
    wire [15:0]  m_eq, m_sae, m_saeb, m_csl;
    wire         m_geq, m_gsae, m_gsaeb, m_dsel;
    wire [575:0] m_dl, m_dlb;
    reg          rst_n = 1'b0;
    initial #1 rst_n = 1'b1;
    hbm3_dram_macro_seq #(.ROWS(ROWS), .RB(4)) u_seq (
        .wck(wck), .clk(clk), .sy(sy), .rw_g(rw_g), .rst_n(rst_n),
        .act_en(act_en), .act_bank(act_bank), .act_row(act_row), .pre_bank_oh(pre_bank_oh),
        .ref_en(ref_en), .ref_row(ref_row), .wr_en(wr_en), .wr_bank(wr_bank), .wr_col(wr_col),
        .wr_data(wr_data), .rd_en(rd_en), .rd_bank(rd_bank), .rd_col(rd_col), .rd_data(rd_data),
        .m_in(m_in), .m_inb(m_inb), .m_eq(m_eq), .m_sae(m_sae), .m_saeb(m_saeb), .m_csl(m_csl),
        .m_geq(m_geq), .m_gsae(m_gsae), .m_gsaeb(m_gsaeb), .m_dsel(m_dsel), .m_dl(m_dl), .m_dlb(m_dlb));
    hbm3_dram_macro_model #(.ROWS(ROWS)) u_macro (
        .IN(m_in), .INB(m_inb), .EQ(m_eq), .SAE(m_sae), .SAEB(m_saeb), .CSL(m_csl),
        .GEQ(m_geq), .GSAE(m_gsae), .GSAEB(m_gsaeb), .DSEL(m_dsel), .DL(m_dl), .DLB(m_dlb));
    int     errors = 0;
    longint n_ref = 0;
    always @(posedge clk) begin
        errors <= u_macro.errors;
        if (ref_en) n_ref <= n_ref + 1;
    end
    task automatic inject_flip(input logic [23:0] key, input int bitno);
        u_macro.inject_flip(key, bitno);
    endtask
endmodule
`else
module hbm3_dram_array (
    input  wire         wck,                // used by the SKY130 macro sequencer only
    input  wire         clk,
    input  wire         sy,                 // used by the SKY130 macro sequencer only
    input  wire [7:0]   rw_g,               // used by the SKY130 macro sequencer only
    input  wire         act_en,          // open a row: bank, row
    input  wire [3:0]   act_bank,
    input  wire [13:0]  act_row,
    input  wire [15:0]  pre_bank_oh,     // close the rows of these banks
    input  wire         ref_en,          // refresh: in every bank, row {0, ref_row[12:0]} and
    input  wire [13:0]  ref_row,         // row {1, ref_row[12:0]} (one row in each half of the
                                         // bank, two sub-arrays with their own sense amplifiers
                                         // at once); ref_row[13] is not used. With the counter
                                         // stepping by one per REF every row is refreshed once
                                         // in 8192 REF commands: 8192 x tREFI 3.9 us = 32 ms,
                                         // the refresh window of JEDEC HBM3
    input  wire         wr_en,           // column write into the open row of a bank
    input  wire [3:0]   wr_bank,
    input  wire [5:0]   wr_col,
    input  wire [575:0] wr_data,
    input  wire         rd_en,           // column read; rd_data valid after the next clk edge
    input  wire [3:0]   rd_bank,
    input  wire [5:0]   rd_col,
    output reg  [575:0] rd_data
);
`ifndef SYNTHESIS
    // behavioural array: {bank, row, col} -> 576 bits, sparse (hash table)
    localparam int HS = 8192;
    logic [23:0]  mkey [0:HS-1];
    bit           mval [0:HS-1];
    logic [575:0] mdat [0:HS-1];
    bit           open [0:15];
    logic [13:0]  orow [0:15];
    int           errors = 0;
    longint       n_ref = 0;
    initial begin
        for (int i = 0; i < HS; i++) mval[i] = 0;
        for (int b = 0; b < 16; b++) open[b] = 0;
    end
    function automatic int slot(input logic [23:0] k, input bit create);
        int h;
        h = int'((k * 24'h9E3779) % HS);
        for (int i = 0; i < HS; i++) begin
            if (!mval[h]) begin
                if (create) begin mval[h] = 1; mkey[h] = k; return h; end
                return -1;
            end
            if (mkey[h] == k) return h;
            h = (h + 1) % HS;
        end
        return -1;
    endfunction
    always @(posedge clk) begin
        int h;
        for (int b = 0; b < 16; b++) if (pre_bank_oh[b]) open[b] = 0;
        if (act_en) begin
            if (open[act_bank]) begin errors++; $display("[ARRAY] ERROR: activate of open bank %0d", act_bank); end
            open[act_bank] = 1; orow[act_bank] = act_row;
        end
        if (ref_en) begin
            n_ref++;
            // the two rows {0, ref_row[12:0]}, {1, ref_row[12:0]} of every bank are restored
            for (int b = 0; b < 16; b++) if (open[b]) begin errors++; $display("[ARRAY] ERROR: refresh with bank %0d open", b); end
        end
        if (wr_en) begin
            if (!open[wr_bank]) begin errors++; $display("[ARRAY] ERROR: write to closed bank %0d", wr_bank); end
            h = slot({wr_bank, orow[wr_bank], wr_col}, 1);
            mdat[h] = wr_data;
        end
        if (rd_en) begin
            if (!open[rd_bank]) begin errors++; $display("[ARRAY] ERROR: read of closed bank %0d", rd_bank); end
            h = slot({rd_bank, orow[rd_bank], rd_col}, 0);
            rd_data <= (h >= 0) ? mdat[h] : '0;
        end
    end
    task automatic inject_flip(input logic [23:0] key, input int bitno);
        int h;
        h = slot(key, 0);
        if (h >= 0) mdat[h][bitno] = ~mdat[h][bitno];
        else begin errors++; $display("[ARRAY] ERROR: inject_flip: address never written"); end
    endtask
`endif
endmodule
`endif

// ----------------------------------------------------------------------------
// one flop, kept
// ----------------------------------------------------------------------------
(* keep_hierarchy *)
module hbm3_dram_ff (
    input  wire clk,
    input  wire rst_n,
    input  wire d,
    output reg  q
);
    always @(posedge clk or negedge rst_n)
        if (!rst_n) q <= 1'b0;
        else        q <= d;
endmodule

// ----------------------------------------------------------------------------
// W-bit register, kept (a copy that the synthesis must not merge)
// ----------------------------------------------------------------------------
(* keep_hierarchy *)
module hbm3_dram_reg #(parameter int W = 2) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire [W-1:0] d,
    output reg  [W-1:0] q
);
    always @(posedge clk or negedge rst_n)
        if (!rst_n) q <= '0;
        else        q <= d;
endmodule

// ----------------------------------------------------------------------------
// local clock buffer (a placed cell in synthesis, so that the flops behind it
// share their whole clock path)
// ----------------------------------------------------------------------------
(* keep_hierarchy *)
module hbm3_dram_ckbuf (
    input  wire a,
    output wire y
);
`ifdef SYNTHESIS
    BUFx2_ASAP7_75t_R u_b (.A(a), .Y(y));
`else
    assign y = a;
`endif
endmodule

// ----------------------------------------------------------------------------
// one data lane, wck domain: DDR capture + 8-UI framing, 8-UI serializer
// ----------------------------------------------------------------------------
(* keep_hierarchy *)
module hbm3_dram_lane (
    input  wire       wck,
    input  wire       rst_g_n,           // group reset (released one wck after the block reset)
    input  wire       cap_g_i,           // group strobe, one wck before: take the 8 UIs (write framing)
    input  wire       load_g_i,          // group strobe, one wck before: load the next beat (read)
    input  wire [7:0] tx_i,              // beat to send, bit u = UI u (dclk domain, stable at load)
    input  wire       pad_i,
    output wire       pad_o,
    output reg  [7:0] rx_o               // captured beat, bit u = UI u
);
    // UIs that start at a rising wck edge are taken at the next falling
    // edge, the others at the next rising edge
    // strobes: two kept copies each (4 loads per copy at 4.6 GHz)
    wire [1:0] cap_i, load_i;
    // reset of this lane: released one wck after the group reset (a kept
    // flop per lane; one net to 2 800 flops does not meet recovery at 4.6 GHz).
    // The lane is idle until the first strobe, many cycles later.
    wire rst_n;
    hbm3_dram_ff u_rst (.clk(wck), .rst_n(rst_g_n), .d(1'b1), .q(rst_n));
    hbm3_dram_ff u_c0 (.clk(wck), .rst_n(rst_n), .d(cap_g_i),  .q(cap_i[0]));
    hbm3_dram_ff u_c1 (.clk(wck), .rst_n(rst_n), .d(cap_g_i),  .q(cap_i[1]));
    hbm3_dram_ff u_l0 (.clk(wck), .rst_n(rst_n), .d(load_g_i), .q(load_i[0]));
    hbm3_dram_ff u_l1 (.clk(wck), .rst_n(rst_n), .d(load_g_i), .q(load_i[1]));
    // The two pad samplers and the flop that takes the falling-edge sample
    // back to the rising edge (a half-cycle path, 108.7 ps) are clocked from
    // one local buffer: after clock-tree synthesis the two ends of that path
    // were on different branches of the tree in many lanes, and the
    // on-chip-variation derate of the unshared branches cost 20 ps in SS.
    wire lck;
    hbm3_dram_ckbuf u_lck (.a(wck), .y(lck));
    reg       n_q, p_q, n1_q;
    reg [8:1] hh_q;
    wire [8:0] h_q = {hh_q, n1_q};       // h_q[0] newest
    always @(negedge lck) n_q <= pad_i;
    always @(posedge lck) begin
        p_q  <= pad_i;
        n1_q <= n_q;
    end
    always @(posedge wck or negedge rst_n)
        if (!rst_n) begin hh_q <= '0; rx_o <= '0; end
        else begin
            hh_q <= {h_q[6:0], p_q};
            if (cap_i[0]) rx_o[3:0] <= {h_q[5], h_q[6], h_q[7], h_q[8]};
            if (cap_i[1]) rx_o[7:4] <= {h_q[1], h_q[2], h_q[3], h_q[4]};
        end
    reg [7:0] sh_q;
    always @(posedge wck or negedge rst_n)
        if (!rst_n) sh_q <= '0;
        else begin
            sh_q[3:0] <= load_i[0] ? tx_i[3:0] : sh_q[5:2];
            sh_q[7:4] <= load_i[1] ? tx_i[7:4] : {2'b00, sh_q[7:6]};
        end
    hbm3_phy_oddr u_o (.clk(wck), .rst_n(rst_n), .d_rise(sh_q[0]), .d_fall(sh_q[1]), .q(pad_o));
endmodule

// ----------------------------------------------------------------------------
// wck / 4 (as the host's hbm3_800g_clkdiv4: the clock output comes from its
// own flop u_jc, not from the feedback flop)
// ----------------------------------------------------------------------------
(* keep_hierarchy *)
module hbm3_dram_clkdiv4 (
    input  wire clk,
    input  wire rst_n,
    output wire clk_div4
);
`ifdef SYNTHESIS
    wire qa_n, qb, qb_n;
    DFFASRHQNx1_ASAP7_75t_R u_ja (.CLK(clk), .D(qb_n), .SETN(1'b1), .RESETN(rst_n), .QN(qa_n));
    DFFASRHQNx1_ASAP7_75t_R u_jb (.CLK(clk), .D(qa_n), .SETN(rst_n), .RESETN(1'b1), .QN(qb));
    INVx1_ASAP7_75t_R       u_ib (.A(qb), .Y(qb_n));
    DFFASRHQNx1_ASAP7_75t_R u_jc (.CLK(clk), .D(qa_n), .SETN(rst_n), .RESETN(1'b1), .QN(clk_div4));
`else
    reg a_q, d_q;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin a_q <= 1'b0; d_q <= 1'b0; end
        else        begin a_q <= ~d_q; d_q <= a_q; end
    assign clk_div4 = d_q;
`endif
endmodule

// ----------------------------------------------------------------------------
// wck-domain control: reset synchroniser, WCK-to-CK phase, divider release,
// strobe decode. Own module so that it can take its own Vt flavour.
// ----------------------------------------------------------------------------
// ----------------------------------------------------------------------------
// T18: Parallel-root self-phase-locking wck control (scalable to 2x/4x/8x/20x tiles)
//   1) hbm3_dram_wckctl_pre: lives next to u_rx_wck on wck_pre_root (~0 ns insertion)
//      with u_dclk -> 0 skew on go_q->u_dclk/RESET_B and +2 ns CK->WCK margin at all PVT!
//   2) hbm3_dram_wck_phase: lives inside the wck CTS domain, self-locks ph_q/capd_q/
//      loadd_q/sy_q directly to dclk CTS via normal data toggle flop t_dclk_q -> t_w1.
// ----------------------------------------------------------------------------
(* keep_hierarchy *)
module hbm3_dram_wckctl_pre (
    input  wire       wck,
    input  wire       reset_n,
    input  wire       ck,
    input  wire [1:0] ck_ph,
    output reg        go_q
);
    reg rs1, rs2;
    always @(posedge wck or negedge reset_n)
        if (!reset_n) begin rs1 <= 1'b0; rs2 <= 1'b0; end
        else          begin rs1 <= 1'b1; rs2 <= rs1; end
    wire wrst_pre_n = rs2;

    reg       ck_n, ck_s1, ck_s2, rise_q, seen_q, sel_q;
    reg [3:0] sh_q;
    wire      first = rise_q && !seen_q;
    wire      tap   = (ck_ph == 2'd2) ? sh_q[0] : (ck_ph == 2'd3) ? sh_q[1] : (ck_ph == 2'd0) ? sh_q[2] : sh_q[3];
    wire      ck_dly;
`ifdef SKY130
    hbm3_ck_dly u_ckd (.A(ck), .X(ck_dly));
`else
    assign ck_dly = ck;
`endif
    always @(negedge wck) ck_n <= ck_dly;
    always @(posedge wck or negedge wrst_pre_n)
        if (!wrst_pre_n) begin
            ck_s1 <= 1'b1; ck_s2 <= 1'b1; rise_q <= 1'b0; seen_q <= 1'b0; sel_q <= 1'b0; go_q <= 1'b0;
            sh_q <= 4'd0;
        end else begin
            ck_s1  <= ck_n;
            ck_s2  <= ck_s1;
            rise_q <= ck_s1 && !ck_s2;
            if (first) seen_q <= 1'b1;
            sh_q   <= {sh_q[2:0], first};
            sel_q  <= tap;
            if (sel_q) go_q <= 1'b1;
        end
endmodule

(* keep_hierarchy *)
module hbm3_dram_wck_phase (
    input  wire       wck,
    input  wire       dclk,
    input  wire       reset_n,
    output wire       wrst_n,
    output reg  [1:0] capd_q,
    output reg  [1:0] loadd_q,
    output reg        sy_q
);
    reg rs1, rs2;
    always @(posedge wck or negedge reset_n)
        if (!reset_n) begin rs1 <= 1'b0; rs2 <= 1'b0; end
        else          begin rs1 <= 1'b1; rs2 <= rs1; end
    assign wrst_n = rs2;

    // Normal data toggle flop in dclk CTS domain -> sampled by wck CTS domain (both ~matched trees!)
    reg t_dclk_q;
    always @(posedge dclk or negedge wrst_n)
        if (!wrst_n) t_dclk_q <= 1'b0;
        else         t_dclk_q <= ~t_dclk_q;

    reg       t_w1, t_w2, ph_lock;
    reg [1:0] ph_q;
    always @(posedge wck or negedge wrst_n)
        if (!wrst_n) begin
            t_w1 <= 1'b0; t_w2 <= 1'b0; ph_lock <= 1'b0; ph_q <= 2'd0;
            capd_q <= 2'b00; loadd_q <= 2'b00; sy_q <= 1'b0;
        end else begin
            t_w1 <= t_dclk_q;
            t_w2 <= t_w1;
            if (t_w1 ^ t_w2) begin
                ph_q    <= 2'd2;
                ph_lock <= 1'b1;
                capd_q  <= 2'b11;
                sy_q    <= 1'b0;
                loadd_q <= 2'b00;
            end else if (ph_lock) begin
                ph_q    <= ph_q + 2'd1;
                capd_q  <= {2{ph_q == 2'd1}};
                sy_q    <= (ph_q == 2'd2);
                loadd_q <= {2{ph_q == 2'd3}};
            end
        end
endmodule

// Legacy monolithic wckctl retained for reference
(* keep_hierarchy *)
module hbm3_dram_wckctl (
    input  wire       wck,
    input  wire       reset_n,
    input  wire       ck,
    input  wire [1:0] ck_ph,
    output wire       wrst_n,
    output reg        go_q,
    output reg  [1:0] capd_q,            // strobe decode, registered (two copies each)
    output reg  [1:0] loadd_q,
    output reg        sy_q               // one wck before loadd_q: the array sequencer's phase pulse
);
    reg rs1, rs2;
    always @(posedge wck or negedge reset_n)
        if (!reset_n) begin rs1 <= 1'b0; rs2 <= 1'b0; end
        else          begin rs1 <= 1'b1; rs2 <= rs1; end
    assign wrst_n = rs2;

    reg       ck_n, ck_s1, ck_s2, rise_q, seen_q, sel_q;
    reg [3:0] sh_q;
    reg [1:0] ph_q;
    // the first rising CK edge starts a one-hot shift; go_q is set
    // 4 + ((ck_ph + 2) mod 4) wck edges after the edge that saw it
    wire      first = rise_q && !seen_q;
    wire      tap   = (ck_ph == 2'd2) ? sh_q[0] : (ck_ph == 2'd3) ? sh_q[1] : (ck_ph == 2'd0) ? sh_q[2] : sh_q[3];
    // CK into the phase sampler: on SKY130 through a fixed chain of 10 clkbuf_16 (the cell of the
    // wck clock tree) split by two inverters so that rising and falling CK see the same delay
    // (rtl/tech/sky130_shim.v hbm3_ck_dly): CK arrives about when the wck tree's own insertion
    // delays the sampling fall edge, half a wck from the edges on both sides at every corner.
    // Without it (die27b) CK came through 2 buffers, the wck fall through 8, and at SS the fall
    // edge before the intended one took the new CK (hold -0.46 ns): the die phase moved one wck
    // (docs/SEAM_AUDIT.md F18). Zero delay in RTL simulation.
    wire      ck_dly;
`ifdef SKY130
    hbm3_ck_dly u_ckd (.A(ck), .X(ck_dly));
`else
    assign ck_dly = ck;
`endif
    always @(negedge wck) ck_n <= ck_dly;
    always @(posedge wck or negedge wrst_n)
        // ck_s1 / ck_s2 reset to 1: only a sampled 0 -> 1 of CK counts as the first rising edge.
        // Reset to 0 they took a CK that was already high at the reset release for a rising edge
        // at the release itself: with CK running before RESET_n goes high, a quarter of the
        // release times put the die phase one wck off (docs/SEAM_AUDIT.md F19,
        // tb/tb_hbm3_dram_wckctl_reset.sv)
        if (!wrst_n) begin
            ck_s1 <= 1'b1; ck_s2 <= 1'b1; rise_q <= 1'b0; seen_q <= 1'b0; sel_q <= 1'b0; go_q <= 1'b0;
            sh_q <= '0; ph_q <= 2'd2; capd_q <= '0; loadd_q <= '0; sy_q <= 1'b0;
        end else begin
            ck_s1  <= ck_n;
            ck_s2  <= ck_s1;
            rise_q <= ck_s1 && !ck_s2;
            if (first) seen_q <= 1'b1;
            sh_q   <= {sh_q[2:0], first};
            sel_q  <= tap;
            if (sel_q) go_q <= 1'b1;
            // ph_q = 3 in the wck cycle before the rising dclk edge
            ph_q    <= go_q ? ph_q + 2'd1 : 2'd2;
            // lanes capture at the edge where ph_q == 1, load where ph_q == 3.
            // Four registers lie in between (this one, the group flop, the
            // flop of the lane pair, the lane flop), so the decode is taken
            // four phases earlier = at the same phase
            capd_q  <= {2{go_q && (ph_q == 2'd1)}};
            loadd_q <= {2{go_q && (ph_q == 2'd3)}};
            // high in the wck cycle of the rising dclk edge E (at the divider), one wck before
            // loadd_q; the sequencer takes it through three more flops (sy_m, the regional flop, the
            // copy's) and has P1 at E + 3 (hbm3_dram_macro_seq, SEAM_AUDIT F24)
            sy_q    <= go_q && (ph_q == 2'd2);
        end
endmodule

// output enable of the data drivers (wck domain)
(* keep_hierarchy *)
module hbm3_dram_oen (
    input  wire wck,
    input  wire rst_n,
    input  wire load_e,
    input  wire txen,
    output wire drv_en,
    output wire en_h_o      // the enable one cycle ahead: the per-lane copies take it
);
    reg en_h, en_q;
    always @(posedge wck or negedge rst_n)
        if (!rst_n) begin en_h <= 1'b0; en_q <= 1'b0; end
        else begin
            if (load_e) en_h <= txen;
            en_q <= en_h;
        end
    assign drv_en = en_q;
    assign en_h_o = en_h;
endmodule

// ----------------------------------------------------------------------------
// digital part of the device (everything but the cell array)
// ----------------------------------------------------------------------------
module open_hbm3_dram_dig #(
    parameter int LANES  = 80,
    parameter int RL     = 18,
    parameter int WL     = 6,
    // auto precharge timing (dclk = CK cycles, the controller's values) and the self-refresh
    // interval (dclk cycles; 191 = tREFI 3.9 us at the 49 MHz dclk of the SKY130 die)
    parameter int T_RAS  = 38,
    parameter int T_RTP  = 6,
    parameter int T_WR   = 18,
    parameter int T_SREF = 191
) (
    input  wire             wck,
    input  wire             reset_n,     // RESET_n pin (asynchronous)
    input  wire             ck,
    input  wire [7:0]       r,
    input  wire [7:0]       c,
    input  wire [1:0]       ck_ph,       // WCK-to-CK phase setting (strap / fuse); 2 = dclk rises 3 wck after CK
    input  wire [LANES-1:0] dq_in,
    output wire [LANES-1:0] dq_out,
    output wire             drv_en,
    output wire [LANES-1:0] drv_en_l,    // drv_en, one copy per lane (the die: a flop at every pad)
    output wire             dclk_o,      // internal clock (also the array clock)
    output wire             locked_o,    // divider released
    output wire             sy_o,        // wck-domain phase pulse for the array sequencer
    // cell array
    output wire             a_act_en,
    output wire [3:0]       a_act_bank,
    output wire [13:0]      a_act_row,
    output wire [15:0]      a_pre_bank_oh,
    output wire             a_ref_en,
    output wire [13:0]      a_ref_row,
    output wire             a_wr_en,
    output wire [3:0]       a_wr_bank,
    output wire [5:0]       a_wr_col,
    output wire [575:0]     a_wr_data,
    output wire             a_rd_en,
    output wire [7:0]       a_rw_g,      // {a_wr_en, a_rd_en} x 4, own flops: one copy per column region
    output wire [3:0]       a_rd_bank,
    output wire [5:0]       a_rd_col,
    input  wire [575:0]     a_rd_data
);
    // ------------------------------------- reset, CK phase (T18 parallel-root clock architecture)
    wire       wrst_n, go_q;
    wire [1:0] capd_q, loadd_q;
    wire       dclk;
    hbm3_dram_wckctl_pre u_wctl_pre (.wck(wck), .reset_n(reset_n), .ck(ck), .ck_ph(ck_ph), .go_q(go_q));
    hbm3_dram_clkdiv4    u_dclk     (.clk(wck), .rst_n(go_q), .clk_div4(dclk));
    hbm3_dram_wck_phase  u_wph      (.wck(wck), .dclk(dclk), .reset_n(reset_n),
                                     .wrst_n(wrst_n), .capd_q(capd_q), .loadd_q(loadd_q), .sy_q(sy_o));
    assign dclk_o   = dclk;
    assign locked_o = go_q;

    // reset of the dclk domain: released after the divider runs
    reg dr1, dr2;
    always @(posedge dclk or negedge wrst_n)
        if (!wrst_n) begin dr1 <= 1'b0; dr2 <= 1'b0; end
        else         begin dr1 <= 1'b1; dr2 <= dr1; end
    wire drst_n = dr2;

    // --------------------------------------------------- CA receiver
    // first half at the rising, second half at the falling CK edge; both
    // stable around the rising dclk edge
    // The first half is copied at the falling edge too: the word {hi, lo} is then stable for a
    // whole CK period (falling edge to falling edge), not only from the falling to the next rising
    // edge. The dclk edge comes from wck (the CK edge sampled by wck, the divider and the dclk
    // tree), so its place against CK moves with the clock-tree latencies: in the die27 SS timed GLS it
    // landed past the next rising edge (rw_q took the next word's first half, its parity failed and the
    // MRS was dropped; docs/SEAM_AUDIT.md F15). Same word, same latency, twice the window.
    reg [7:0] r_lo, c_lo, r_hi, c_hi, r_lh, c_lh;
    always @(posedge ck) begin r_lo <= r; c_lo <= c; end
    always @(negedge ck) begin r_hi <= r; c_hi <= c; r_lh <= r_lo; c_lh <= c_lo; end
    reg [15:0] rw_q, cw_q;
    always @(posedge dclk or negedge drst_n)
        if (!drst_n) begin rw_q <= '0; cw_q <= '0; end
        else         begin rw_q <= {r_hi, r_lh}; cw_q <= {c_hi, c_lh}; end

    // ------------------------------------------------ decode, bank state
    // stage 1: parity and opcode decode, registered (parity tree + decode +
    // the first command logic did not fit in one cycle)
    wire        r_ok   = !(^rw_q);                   // even parity
    wire        c_ok   = !(^cw_q);
    wire [2:0]  r_op   = r_ok ? rw_q[15:13] : 3'd0;  // a word with bad parity is ignored
    wire [2:0]  c_op   = c_ok ? cw_q[15:13] : 3'd0;
    // low-power state (row opcode 7, payload [1:0]: 0 PDE, 1 PDX, 2 SRE, 3 SRX): in power-down or
    // self refresh every command but the matching exit is ignored
    reg         pd_q, sr_q;
    wire        lp_w   = pd_q || sr_q;
    reg         is_act1, is_act2, is_pre, is_prea, is_ref, is_refpb, is_mrs, is_rd, is_wr, is_rdtr, is_ap, is_lp, bad_q;
    reg [11:0]  rp_q, cp_q;                          // payloads
    always @(posedge dclk or negedge drst_n)
        if (!drst_n) begin
            is_act1 <= 1'b0; is_act2 <= 1'b0; is_pre <= 1'b0; is_prea <= 1'b0; is_ref <= 1'b0; is_refpb <= 1'b0;
            is_mrs <= 1'b0; is_rd <= 1'b0; is_wr <= 1'b0; is_rdtr <= 1'b0; is_ap <= 1'b0; is_lp <= 1'b0;
            bad_q <= 1'b0; rp_q <= '0; cp_q <= '0;
        end else begin
            is_act1  <= !lp_w && (r_op == 3'd1); is_act2 <= !lp_w && (r_op == 3'd2);
            is_pre   <= !lp_w && (r_op == 3'd3); is_prea <= !lp_w && (r_op == 3'd4);
            // REF payload [0]: 0 all banks (REFab), 1 the bank in [11:8] (REFpb)
            is_ref   <= !lp_w && (r_op == 3'd5) && !rw_q[0];
            is_refpb <= !lp_w && (r_op == 3'd5) &&  rw_q[0];
            is_mrs   <= !lp_w && (r_op == 3'd6);
            is_lp    <= (r_op == 3'd7);
            // column opcodes 4 / 5: RDA / WRA (read / write with auto precharge)
            is_rd    <= !lp_w && (c_op == 3'd1 || c_op == 3'd4);
            is_wr    <= !lp_w && (c_op == 3'd2 || c_op == 3'd5);
            is_ap    <= !lp_w && (c_op == 3'd4 || c_op == 3'd5);
            is_rdtr  <= !lp_w && (c_op == 3'd3);
            bad_q    <= !r_ok || !c_ok;
            rp_q     <= rw_q[11:0];
            cp_q     <= cw_q[11:0];
        end

    reg         act_pend_q;
    reg [3:0]   act_bank_q;
    reg [7:0]   act_hi_q;
    reg [13:0]  ref_row_q;
    reg [15:0]  perr_q;                              // parity errors seen (saturating)
    // array strobes (registered)
    reg         a_act_q, a_ref_q;
    reg [3:0]   a_act_bank_q;
    reg [13:0]  a_act_row_q, a_ref_row_q;
    reg [15:0]  a_pre_q;
    // auto precharge (RDA / WRA), per bank: the row closes when tRAS has passed since the ACT and
    // tRTP since the RDA / WL + 1 + tWR since the WRA (the controller's values, dclk cycles; as a
    // JEDEC device, the precharge waits for tRAS)
    reg [5:0]   ras_q   [0:15];
    reg [4:0]   apw_q   [0:15];
    reg [15:0]  ap_q;
    // per-bank refresh: ACT of the bank's next refresh row, PRE two dclk cycles later (the same
    // array sequence as REFab in one bank); one refresh-row counter per bank
    reg [13:0]  pb_row_q [0:15];
    reg [15:0]  pbp1_q, pbp2_q;
    // self refresh: an all-bank refresh every T_SREF dclk cycles from the device's own counter
    reg [15:0]  sref_q;
    always @(posedge dclk or negedge drst_n)
        if (!drst_n) begin
            act_pend_q <= 1'b0; act_bank_q <= '0; act_hi_q <= '0; ref_row_q <= '0; perr_q <= '0;
            a_act_q <= 1'b0; a_ref_q <= 1'b0; a_act_bank_q <= '0; a_act_row_q <= '0; a_ref_row_q <= '0; a_pre_q <= '0;
            ap_q <= '0; pbp1_q <= '0; pbp2_q <= '0; pd_q <= 1'b0; sr_q <= 1'b0; sref_q <= '0;
            for (int b = 0; b < 16; b++) begin ras_q[b] <= '0; apw_q[b] <= '0; pb_row_q[b] <= '0; end
        end else begin
            a_act_q <= 1'b0; a_ref_q <= 1'b0;
            if (bad_q && !(&perr_q)) perr_q <= perr_q + 16'd1;
            if (is_act1) begin act_pend_q <= 1'b1; act_bank_q <= rp_q[11:8]; act_hi_q <= rp_q[7:0]; end
            else         act_pend_q <= 1'b0;
            if (is_act2 && act_pend_q) begin
                a_act_q <= 1'b1; a_act_bank_q <= act_bank_q; a_act_row_q <= {act_hi_q, rp_q[11:6]};
            end
            for (int b = 0; b < 16; b++) begin
                if (is_act1 && rp_q[11:8] == 4'(b)) ras_q[b] <= 6'(T_RAS - 1);
                else if (ras_q[b] != 0)             ras_q[b] <= ras_q[b] - 6'd1;
                if (is_ap && cp_q[11:8] == 4'(b))   apw_q[b] <= is_wr ? 5'(WL + 1 + T_WR - 1) : 5'(T_RTP - 1);
                else if (apw_q[b] != 0)             apw_q[b] <= apw_q[b] - 5'd1;
            end
            pbp1_q <= is_refpb ? (16'd1 << rp_q[11:8]) : 16'd0;
            pbp2_q <= pbp1_q;
            begin : pre_mask
                logic [15:0] m;
                m = pbp2_q;
                if (is_pre)  m = m | (16'd1 << rp_q[11:8]);
                if (is_prea) m = '1;
                for (int b = 0; b < 16; b++)
                    if (ap_q[b] && ras_q[b] == 0 && apw_q[b] == 0) m[b] = 1'b1;
                a_pre_q <= m;
                for (int b = 0; b < 16; b++)
                    if (is_ap && cp_q[11:8] == 4'(b)) ap_q[b] <= 1'b1;
                    else if (m[b])                    ap_q[b] <= 1'b0;
            end
            if (is_refpb) begin
                a_act_q <= 1'b1; a_act_bank_q <= rp_q[11:8]; a_act_row_q <= pb_row_q[rp_q[11:8]];
                pb_row_q[rp_q[11:8]] <= pb_row_q[rp_q[11:8]] + 14'd1;
            end
            if (is_ref || (sr_q && sref_q == 16'(T_SREF - 1))) begin
                a_ref_q <= 1'b1; a_ref_row_q <= ref_row_q; ref_row_q <= ref_row_q + 14'd1;
            end
            sref_q <= (sr_q && sref_q != 16'(T_SREF - 1)) ? sref_q + 16'd1 : 16'd0;
            if (is_lp)
                case (rp_q[1:0])
                2'd0: if (!sr_q) pd_q <= 1'b1;   // PDE
                2'd1: pd_q <= 1'b0;              // PDX
                2'd2: if (!pd_q) sr_q <= 1'b1;   // SRE (the controller has closed every bank)
                2'd3: sr_q <= 1'b0;              // SRX
                endcase
        end

    // ------------------------------------------------------ write path
    // Stage 0 = the command word register (cw_q), stage 1 = the decoded
    // command. The framed burst is in the lanes' rx_o from 2 wck after dclk
    // edge WL; taken into dclk at edge WL + 1, written at edge WL + 2.
    localparam int WP = WL;                          // stages 2 .. WL + 1
    reg [WP-1:0]   wv_q;
    reg [9:0]      wa_q [0:WP-1];                    // {bank, col}
    wire [LANES*8-1:0] rx_w;
    reg [LANES*8-1:0]  wd_q;
    reg            a_wr_q;
    reg [3:0]      a_wr_bank_q;
    reg [5:0]      a_wr_col_q;
    reg [575:0]    a_wr_data_q;
    integer wi;
    // data registers: no reset (only read when their valid bit says so; a
    // reset on these would add 1 152 loads to the reset tree)
    always @(posedge dclk) begin
        wd_q <= rx_w;
        // undo DBI: lane l of byte group l / 8, DBI lane 64 + l / 8; ECC lanes 72..79 as they are
        for (int l = 0; l < 64; l++)
            for (int u = 0; u < 8; u++)
                a_wr_data_q[l*8 + u] <= wd_q[l*8 + u] ^ wd_q[(64 + l/8)*8 + u];
        for (int k = 0; k < 8; k++)
            for (int u = 0; u < 8; u++)
                a_wr_data_q[512 + k*8 + u] <= wd_q[(72 + k)*8 + u];
    end
    always @(posedge dclk or negedge drst_n)
        if (!drst_n) begin
            wv_q <= '0; a_wr_q <= 1'b0; a_wr_bank_q <= '0; a_wr_col_q <= '0;
            for (wi = 0; wi < WP; wi = wi + 1) wa_q[wi] <= '0;
        end else begin
            wv_q    <= {wv_q[WP-2:0], is_wr};
            wa_q[0] <= {cp_q[11:8], cp_q[7:2]};
            for (wi = 1; wi < WP; wi = wi + 1) wa_q[wi] <= wa_q[wi-1];
            a_wr_q  <= wv_q[WP-1];
            {a_wr_bank_q, a_wr_col_q} <= wa_q[WP-1];
        end

    // ------------------------------------------------------- read path
    // Read / RDTR / MRS at stage 0. The beat is loaded into the serializers
    // at dclk edge RL - 1 from tx_q (updated at edge RL - 2). The array is
    // read with the decoded command (the row may be precharged tRTP later):
    // the word is valid after edge 2 and waits in a pipeline up to stage RL - 3.
    // What the beat is, is decided centrally at stage RL - 5 and fanned out
    // through kept registers: per group of 8 lanes at stage RL - 4, per lane
    // at stage RL - 3 (one select register driving 640 multiplexers was the
    // slowest path).  sel: 0 nothing, 1 array word, 2 constant byte.
    localparam int RP = RL - 7;                      // command pipe: stages 2 .. RL - 6
    localparam int NGL = (LANES + 7) / 8;
    reg [RP-1:0]   rv_q, tv_q, mv_q;                 // read, RDTR, mode switch
    reg [1:0]      mm_q [0:RP-1];
    reg [1:0]      mode_q;                           // mode of the beat at stage RL - 5
    reg            par_q;                            // beat parity for the A / B pattern
    reg [1:0]      c_sel_q;
    reg [7:0]      c_pat_q;
    localparam int DP = RL - 5;                      // data stages 3 .. RL - 3
    reg [575:0]    dp_q [0:DP-1];
    reg [LANES*8-1:0] tx_q;
    reg            txen_q;
    integer ri;
    // DBI encode of the array word
    reg [LANES*8-1:0] enc_w;
    always @* begin
        enc_w = '0;
        for (int g = 0; g < 8; g++)
            for (int u = 0; u < 8; u++) begin
                logic [3:0] ones;
                ones = 4'd0;
                for (int k = 0; k < 8; k++) ones = ones + {3'd0, dp_q[DP-1][(g*8+k)*8 + u]};
                enc_w[(64 + g)*8 + u] = (ones > 4'd4);
                for (int k = 0; k < 8; k++) enc_w[(g*8+k)*8 + u] = dp_q[DP-1][(g*8+k)*8 + u] ^ (ones > 4'd4);
            end
        for (int k = 0; k < 8; k++)
            for (int u = 0; u < 8; u++) enc_w[(72 + k)*8 + u] = dp_q[DP-1][512 + k*8 + u];
    end
    // mode after the switch that is about to take effect
    wire [1:0] mode_nx = mv_q[RP-1] ? mm_q[RP-1] : mode_q;
    wire [7:0] pat_w   = (mode_nx == 2'd1) ? 8'h55
                       : (mode_nx == 2'd3) ? 8'h7E
                       : (par_q ? 8'hA5 : 8'h39);
    wire [2*NGL-1:0] g_sel;
    wire [8*NGL-1:0] g_pat, l_pat;
    wire [2*LANES-1:0] l_sel;
    genvar gg, gl2;
    generate
        for (gg = 0; gg < NGL; gg = gg + 1) begin : g_txg
            hbm3_dram_reg #(.W(2)) u_sel (.clk(dclk), .rst_n(drst_n), .d(c_sel_q), .q(g_sel[2*gg +: 2]));
            hbm3_dram_reg #(.W(8)) u_pat (.clk(dclk), .rst_n(drst_n), .d(c_pat_q), .q(g_pat[8*gg +: 8]));
            hbm3_dram_reg #(.W(8)) u_pa2 (.clk(dclk), .rst_n(drst_n), .d(g_pat[8*gg +: 8]), .q(l_pat[8*gg +: 8]));
        end
        for (gl2 = 0; gl2 < LANES; gl2 = gl2 + 1) begin : g_txl
            hbm3_dram_reg #(.W(2)) u_sel (.clk(dclk), .rst_n(drst_n), .d(g_sel[2*(gl2/8) +: 2]), .q(l_sel[2*gl2 +: 2]));
        end
    endgenerate
    // data pipeline: no reset (the beat is only selected when its command is
    // at the same stage)
    integer di;
    always @(posedge dclk) begin
        dp_q[0] <= a_rd_data;
        for (di = 1; di < DP; di = di + 1) dp_q[di] <= dp_q[di-1];
    end
    always @(posedge dclk or negedge drst_n)
        if (!drst_n) begin
            rv_q <= '0; tv_q <= '0; mv_q <= '0; mode_q <= '0; c_sel_q <= '0; c_pat_q <= '0;
            par_q <= 1'b0; tx_q <= '0; txen_q <= 1'b0;
            for (ri = 0; ri < RP; ri = ri + 1) mm_q[ri] <= '0;
        end else begin
            rv_q <= {rv_q[RP-2:0], is_rd};
            tv_q <= {tv_q[RP-2:0], is_rdtr};
            mv_q <= {mv_q[RP-2:0], is_mrs};
            mm_q[0] <= rp_q[1:0];
            for (ri = 1; ri < RP; ri = ri + 1) mm_q[ri] <= mm_q[ri-1];
            // stage RL - 5
            par_q   <= ~par_q;
            mode_q  <= mode_nx;
            c_sel_q <= rv_q[RP-1] ? 2'd1 : (tv_q[RP-1] || mode_nx != 2'd0) ? 2'd2 : 2'd0;
            c_pat_q <= tv_q[RP-1] ? 8'h7E : pat_w;
            // stage RL - 2
            for (int ll = 0; ll < LANES; ll++)
                tx_q[ll*8 +: 8] <= (l_sel[2*ll +: 2] == 2'd1) ? enc_w[ll*8 +: 8]
                                 : (l_sel[2*ll +: 2] == 2'd2) ? l_pat[8*(ll/8) +: 8] : 8'h00;
            txen_q <= (l_sel[1:0] != 2'd0);
        end

    assign a_act_en = a_act_q;   assign a_act_bank = a_act_bank_q; assign a_act_row = a_act_row_q;
    assign a_pre_bank_oh = a_pre_q;
    assign a_ref_en = a_ref_q;   assign a_ref_row = a_ref_row_q;
    assign a_wr_en  = a_wr_q;    assign a_wr_bank = a_wr_bank_q;   assign a_wr_col = a_wr_col_q;
    assign a_wr_data = a_wr_data_q;
    assign a_rd_en  = is_rd;     assign a_rd_bank = cp_q[11:8];    assign a_rd_col = cp_q[7:2];
    // a_wr_en / a_rd_en again, one kept flop pair per column region of the sequencer (4 x 4 groups
    // along the 3.2 mm data-line edge): the long wire is the 20 ns dclk path into these flops, not
    // the dclk -> wck path out of them (die33: one is_rd flop drove all 16 groups, SS -1.06 ns)
    for (genvar k = 0; k < 4; k = k + 1) begin : g_rwg
        hbm3_dram_ff u_wrg (.clk(dclk), .rst_n(drst_n), .d(wv_q[WP-1]), .q(a_rw_g[4 + k]));
        hbm3_dram_ff u_rdg (.clk(dclk), .rst_n(drst_n), .d(!lp_w && (c_op == 3'd1 || c_op == 3'd4)), .q(a_rw_g[k]));
    end

    // ---------------------------------------------------- lanes (wck)
    // strobes: decoded from the phase two wck cycles before, then one kept
    // flop per group of 8 lanes, then two kept flops in every lane
    localparam int NG = (LANES + 7) / 8;
    localparam int NP2 = (LANES + 1) / 2;
    wire [NG-1:0] cap_g, load_g, rst_g;
    wire [NP2-1:0] cap_p, load_p;
    wire          load_e;
    genvar g, l;
    generate
        for (g = 0; g < NG; g = g + 1) begin : g_stb
            hbm3_dram_ff u_cap  (.clk(wck), .rst_n(wrst_n), .d(capd_q[g % 2]),  .q(cap_g[g]));
            hbm3_dram_ff u_load (.clk(wck), .rst_n(wrst_n), .d(loadd_q[g % 2]), .q(load_g[g]));
            hbm3_dram_ff u_rst  (.clk(wck), .rst_n(wrst_n), .d(1'b1),           .q(rst_g[g]));
        end
        // one more kept flop per pair of lanes (after placement the hop from
        // a group flop to its 8 lanes, 32 loads, was the slowest wck path)
        for (g = 0; g < NP2; g = g + 1) begin : g_stp
            hbm3_dram_ff u_cap  (.clk(wck), .rst_n(rst_g[g/4]), .d(cap_g[g/4]),  .q(cap_p[g]));
            hbm3_dram_ff u_load (.clk(wck), .rst_n(rst_g[g/4]), .d(load_g[g/4]), .q(load_p[g]));
        end
        for (l = 0; l < LANES; l = l + 1) begin : g_lane
            // the lane's own output enable, the same logic as hbm3_dram_oen from the lane pair's
            // load strobe (die10/11: one en_h flop to the 80 lanes' copies, 4.7 ns of repeaters)
            hbm3_dram_lane_en u_en (.wck(wck), .rst_n(rst_g[l/8]), .load_p(load_p[l/2]), .txen(txen_q), .en(drv_en_l[l]));
            hbm3_dram_lane u_lane (
                .wck(wck), .rst_g_n(rst_g[l/8]), .cap_g_i(cap_p[l/2]), .load_g_i(load_p[l/2]),
                .tx_i(tx_q[l*8 +: 8]), .pad_i(dq_in[l]), .pad_o(dq_out[l]), .rx_o(rx_w[l*8 +: 8]));
        end
    endgenerate
    hbm3_dram_ff u_load_e (.clk(wck), .rst_n(wrst_n), .d(load_p[0]), .q(load_e));
    // output enable: switches with the first UI of the beat
    hbm3_dram_oen u_oen (.wck(wck), .rst_n(wrst_n), .load_e(load_e), .txen(txen_q), .drv_en(drv_en), .en_h_o());
endmodule

// one lane's copy of the output enable, as hbm3_dram_oen (load_e taken from the lane pair's load
// strobe load_p, one wck later as u_load_e does), widened by one wck on each side:
// drv_en_l[l] = drv_en | drv_en one wck before | one wck after.
// The pad gate (UP = d & en, DN = !(d & en)) and the first UI of the beat switch on the same wck
// edge; after routing the enable reaches the pad up to ~1 ns (SS) after the data
// (scripts/die/io_timing.py, dq_oe_minus_data_ns_max), which would cut a leading 1. A disabled
// stage drives low (the pull-down legs as the termination) and the data outside a beat is 0, so
// the wider enable is the same level at the pin; it is on a whole wck before the first UI.
// The reference drv_en (the bus direction of the testbench) is unchanged.
(* keep_hierarchy *)
module hbm3_dram_lane_en (
    input  wire wck,
    input  wire rst_n,
    input  wire load_p,
    input  wire txen,
    output reg  en
);
    reg le, eh, ed;
    wire eh_nx = le ? txen : eh;
    always @(posedge wck or negedge rst_n)
        if (!rst_n) begin le <= 1'b0; eh <= 1'b0; ed <= 1'b0; en <= 1'b0; end
        else begin
            le <= load_p;
            eh <= eh_nx;
            ed <= eh;
            en <= eh_nx | eh | ed;
        end
endmodule

// ----------------------------------------------------------------------------
// device = digital part + cell array
// ----------------------------------------------------------------------------
module open_hbm3_dram #(
    parameter int LANES = 80,
    parameter int RL    = 18,
    parameter int WL    = 6
) (
    input  wire             wck,
    input  wire             reset_n,
    input  wire             ck,
    input  wire [7:0]       r,
    input  wire [7:0]       c,
    input  wire [1:0]       ck_ph,
    input  wire [LANES-1:0] dq_in,
    output wire [LANES-1:0] dq_out,
    output wire             drv_en,
    output wire             dclk_o,
    output wire             locked_o
);
    wire         act_en, ref_en, wr_en, rd_en;
    wire [3:0]   act_bank, wr_bank, rd_bank;
    wire [13:0]  act_row, ref_row;
    wire [15:0]  pre_oh;
    wire [5:0]   wr_col, rd_col;
    wire [575:0] wr_data, rd_data;
    wire         sy;
    wire [7:0]   rw_g;
    open_hbm3_dram_dig #(.LANES(LANES), .RL(RL), .WL(WL)) u_dig (
        .wck(wck), .reset_n(reset_n), .ck(ck), .r(r), .c(c), .ck_ph(ck_ph),
        .dq_in(dq_in), .dq_out(dq_out), .drv_en(drv_en), .dclk_o(dclk_o), .locked_o(locked_o), .sy_o(sy), .a_rw_g(rw_g),
        .a_act_en(act_en), .a_act_bank(act_bank), .a_act_row(act_row), .a_pre_bank_oh(pre_oh),
        .a_ref_en(ref_en), .a_ref_row(ref_row),
        .a_wr_en(wr_en), .a_wr_bank(wr_bank), .a_wr_col(wr_col), .a_wr_data(wr_data),
        .a_rd_en(rd_en), .a_rd_bank(rd_bank), .a_rd_col(rd_col), .a_rd_data(rd_data));
    hbm3_dram_array u_array (
        .wck(wck), .clk(dclk_o), .sy(sy), .rw_g(rw_g),
        .act_en(act_en), .act_bank(act_bank), .act_row(act_row), .pre_bank_oh(pre_oh),
        .ref_en(ref_en), .ref_row(ref_row),
        .wr_en(wr_en), .wr_bank(wr_bank), .wr_col(wr_col), .wr_data(wr_data),
        .rd_en(rd_en), .rd_bank(rd_bank), .rd_col(rd_col), .rd_data(rd_data));
endmodule

`default_nettype wire
`endif
