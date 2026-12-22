// ============================================================================
// open_hbm3_dram_die_tiled.sv -- Modular Multi-Tile (NTILES x 18 KB) SKY130 DRAM Die
//
// Identical 136-pad external pinout to open_hbm3_dram_die (zero extra pads!).
// Instantiates open_hbm3_dram_core_tiled #(NTILES=NTILES) behind the same
// 98 x ct_rx + 82 x sst_out LVSTL analog front-end.
// ============================================================================
`default_nettype none

module open_hbm3_dram_die_tiled #(
    parameter int LANES  = 80,
    parameter int NTILES = 2,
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
        for (i = 0; i < 8; i = i + 1) begin : g_ca
            ct_rx u_rx_r (.INP(r[i]), .INN(vref), .Q(r_i[i]));
            ct_rx u_rx_c (.INP(c[i]), .INN(vref), .Q(c_i[i]));
        end
        for (i = 0; i < LANES; i = i + 1) begin : g_dq
            ct_rx u_rx (.INP(dq[i]), .INN(vref), .Q(dq_in[i]));
            hbm3_die_tx #(.PU(PU), .PD(PD)) u_tx (.d(dq_out[i]), .en(drv_en_l[i]), .pad(dq[i]));
        end
    endgenerate

    hbm3_die_tx #(.PU(PU), .PD(PD)) u_tx_dclk   (.d(dclk_i),   .en(1'b1), .pad(dclk_o));
    hbm3_die_tx #(.PU(PU), .PD(PD)) u_tx_locked (.d(locked_i), .en(1'b1), .pad(locked_o));

    open_hbm3_dram_core_tiled #(.LANES(LANES), .NTILES(NTILES)) u_core (
        .wck(wck_i), .reset_n(reset_n), .ck(ck_i), .r(r_i), .c(c_i), .ck_ph(2'd2),
        .dq_in(dq_in), .dq_out(dq_out), .drv_en(drv_en), .drv_en_l(drv_en_l),
        .dclk_o(dclk_i), .locked_o(locked_i)
    );
endmodule
`default_nettype wire
