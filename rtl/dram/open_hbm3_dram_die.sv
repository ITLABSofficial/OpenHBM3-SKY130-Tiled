// open_hbm3_dram_die -- the SKY130 DRAM test die inside its pad ring (Phase 2): the pad nets of
// scripts/padring/padring.py (die=dram) through the full-custom LVSTL front end to the core
// (open_hbm3_dram_core: digital part, macro sequencer, array macro).
//
//   inputs  wck, ck, r[7:0], c[7:0]      ct_rx (continuous-time receiver against VREF)
//   dq[79:0]                             ct_rx (write data) + sst_out (read data; no termination while idle)
//   dclk_o, locked_o                     sst_out (test outputs)
//   reset_n                              CMOS level (RESET_n), straight to the core
//   vref                                 reference of every receiver (analog pad)
//
// Driver: UP = d & drv_en, DN = !d & drv_en: while the die is not driving its pad is high-impedance
// (no termination: the host's driver source-terminates the line, hbm3_die_tx).
// Trim legs: GUk = UP & PU[k], GDk = DN & PD[k], PU / PD the impedance code (strap, the TT code
// of run_phy.py P1; parameters). WCK-to-CK phase setting ck_ph: strap 2.
`default_nettype none
module open_hbm3_dram_die #(
    parameter int LANES = 80,
    parameter logic [4:0] PU = 5'd16,
    parameter logic [4:0] PD = 5'd18
) (
    input  wire             wck,
    input  wire             reset_n,
    input  wire             ck,
    input  wire [7:0]       r,
    input  wire [7:0]       c,
    inout  wire [LANES-1:0] dq,
    output wire             dclk_o,
    output wire             locked_o,
    input  wire             vref
);
    wire             wck_i, ck_i, drv_en, dclk_i, locked_i;
    wire [7:0]       r_i, c_i;
    wire [LANES-1:0] dq_in, dq_out, drv_en_l;
    ct_rx u_rx_wck (.INP(wck), .INN(vref), .Q(wck_i));
    ct_rx u_rx_ck  (.INP(ck),  .INN(vref), .Q(ck_i));
    genvar i;
    generate
        for (i = 0; i < 8; i++) begin : g_ca
            ct_rx u_rx_r (.INP(r[i]), .INN(vref), .Q(r_i[i]));
            ct_rx u_rx_c (.INP(c[i]), .INN(vref), .Q(c_i[i]));
        end
        for (i = 0; i < LANES; i++) begin : g_dq
            ct_rx u_rx (.INP(dq[i]), .INN(vref), .Q(dq_in[i]));
            hbm3_die_tx #(.PU(PU), .PD(PD)) u_tx (.d(dq_out[i]), .en(drv_en_l[i]), .pad(dq[i]));   // the lane's own enable flop
        end
    endgenerate
    hbm3_die_tx #(.PU(PU), .PD(PD)) u_tx_dclk   (.d(dclk_i),   .en(1'b1), .pad(dclk_o));
    hbm3_die_tx #(.PU(PU), .PD(PD)) u_tx_locked (.d(locked_i), .en(1'b1), .pad(locked_o));
    open_hbm3_dram_core #(.LANES(LANES)) u_core (
        .wck(wck_i), .reset_n(reset_n), .ck(ck_i), .r(r_i), .c(c_i), .ck_ph(2'd2),
        .dq_in(dq_in), .dq_out(dq_out), .drv_en(drv_en), .drv_en_l(drv_en_l), .dclk_o(dclk_i), .locked_o(locked_i));
endmodule

// pre-driver and trim gating of one LVSTL output (standard cells) + the output stage
module hbm3_die_tx #(
    parameter logic [4:0] PU = 5'd16,
    parameter logic [4:0] PD = 5'd18
) (
    input  wire d,
    input  wire en,
    inout  wire pad
);
    // No termination while the die does not drive (die22): the host's 40 ohm driver
    // source-terminates the 45 ohm interposer line. Link SPICE (run_phy.py ODT_CODE=off): eye 400 mV,
    // 0.63 .. 0.78 UI, 0 errors, against 127 mV with a 40 ohm termination; and the host's write
    // current no longer flows into the die's VSS (5 mA per lane at a 1 with 40 ohm: PDNSim 167 mV of
    // VSS rise, a pattern-dependent shift of the pad levels, and via4 junctions over the EM limit).
    // Pull-down (base leg and trim legs) only while driving a 0, pull-up only while driving a 1.
    wire up, dn;
    wire [4:0] gu = {5{up}} & PU;
    wire [4:0] gd;
`ifdef SYNTHESIS
    // pre-driver: strong cells (each drives the gates of its legs, 0.16 pF; and2_1 was at its
    // capacitance limit, 1 ns into the SST); placed at the slice with the lane's output stage
    // (scripts/die/floorplan.py, pad_side)
    sky130_fd_sc_hd__and2_4  u_up (.A(d), .B(en), .X(up));
    sky130_fd_sc_hd__and2b_4 u_dn (.A_N(d), .B(en), .X(dn));
    for (genvar k = 0; k < 5; k++) begin : g_gd
        if (PD[k]) begin : g_drv
            sky130_fd_sc_hd__and2b_4 u_gd (.A_N(d), .B(en), .X(gd[k]));
        end else begin : g_off
            assign gd[k] = 1'b0;
        end
    end
`else
    assign up = d & en;
    assign dn = ~d & en;
    assign gd = {5{dn}} & PD;
`endif
    sst_out u_sst (.UP(up), .DN(dn), .GU0(gu[0]), .GU1(gu[1]), .GU2(gu[2]), .GU3(gu[3]), .GU4(gu[4]),
                   .GD0(gd[0]), .GD1(gd[1]), .GD2(gd[2]), .GD3(gd[3]), .GD4(gd[4]), .PAD(pad));
endmodule
`default_nettype wire
