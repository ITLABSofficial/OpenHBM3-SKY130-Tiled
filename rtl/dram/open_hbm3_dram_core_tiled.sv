// ============================================================================
// open_hbm3_dram_core_tiled.sv -- Modular Multi-Tile (NTILES x 18 KB) SKY130 DRAM Core
//
// Preserves the exact 136-pad external interface, RL=18 / WL=6 protocol timing,
// and unmodified hard macro dram_macro_16x16x576 (16 banks x 16 rows x 576b = 18 KB).
//
// Each tile owns its own local hbm3_dram_macro_seq + 68 macro control drivers
// so sensitive analog DL/DLB and IN/INB nets NEVER leave the local tile cavity.
// Upper row address bits act_row[4 + TB - 1 : 4] select the target tile; a 16-entry
// per-bank tile ownership table (bank_tile_q[0:15]) routes subsequent WR / RD / PRE
// commands to the exact tile holding that bank's open row. REFab refreshes one tile
// per command via ref_row[4 + TB - 1 : 4], keeping peak refresh current equal to 1x.
// ============================================================================
`default_nettype none

module open_hbm3_dram_core_tiled #(
    parameter int LANES  = 80,
    parameter int RL     = 18,
    parameter int WL     = 6,
    parameter int NTILES = 2,
    parameter int TB     = (NTILES > 1) ? $clog2(NTILES) : 1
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
    output wire [LANES-1:0] drv_en_l,
    output wire             dclk_o,
    output wire             locked_o
);
    localparam int ROWS = 16;

    wire         act_en, ref_en, wr_en, rd_en;
    wire [3:0]   act_bank, wr_bank, rd_bank;
    wire [13:0]  act_row, ref_row;
    wire [15:0]  pre_oh;
    wire [5:0]   wr_col, rd_col;
    wire [575:0] wr_data;
    wire [575:0] rd_data;
    wire         sy;
    wire [7:0]   rw_g;

    open_hbm3_dram_dig #(.LANES(LANES), .RL(RL), .WL(WL)) u_dig (
        .wck(wck), .reset_n(reset_n), .ck(ck), .r(r), .c(c), .ck_ph(ck_ph),
        .dq_in(dq_in), .dq_out(dq_out), .drv_en(drv_en), .drv_en_l(drv_en_l),
        .dclk_o(dclk_o), .locked_o(locked_o), .sy_o(sy), .a_rw_g(rw_g),
        .a_act_en(act_en), .a_act_bank(act_bank), .a_act_row(act_row), .a_pre_bank_oh(pre_oh),
        .a_ref_en(ref_en), .a_ref_row(ref_row),
        .a_wr_en(wr_en), .a_wr_bank(wr_bank), .a_wr_col(wr_col), .a_wr_data(wr_data),
        .a_rd_en(rd_en), .a_rd_bank(rd_bank), .a_rd_col(rd_col), .a_rd_data(rd_data)
    );

    // Per-bank tile ownership tracker (dclk domain, F8-safe + T9-safe: 16 independent generate
    // flops packed into bank_tile_flat so Yosys/Icarus/cvc64 never choke on unpacked arrays or
    // genvar bit-slices!) + 1-cycle rd_tile_q aligned to u_dig's dp_q[0] capture at E2.
    wire [16*TB-1:0] bank_tile_flat;
    genvar bi;
    generate
        for (bi = 0; bi < 16; bi = bi + 1) begin : g_bt
            localparam [3:0] BID = bi;
            reg [TB-1:0] bt_q;
            always @(posedge dclk_o or negedge reset_n) begin
                if (!reset_n)
                    bt_q <= {TB{1'b0}};
                else if (act_en && (act_bank == BID))
                    bt_q <= act_row[4 + TB - 1 : 4];
            end
            assign bank_tile_flat[bi*TB +: TB] = bt_q;
        end
    endgenerate

    wire [TB-1:0] act_tile = act_row[4 + TB - 1 : 4];
    wire [TB-1:0] ref_tile = ref_row[4 + TB - 1 : 4];
    wire [TB-1:0] wr_tile  = bank_tile_flat[wr_bank*TB +: TB];
    wire [TB-1:0] rd_tile  = bank_tile_flat[rd_bank*TB +: TB];

    reg [TB-1:0] rd_tile_q;
    always @(posedge dclk_o or negedge reset_n) begin
        if (!reset_n)
            rd_tile_q <= {TB{1'b0}};
        else if (rd_en)
            rd_tile_q <= rd_tile;
    end

    wire [NTILES*576-1:0] tile_rd_flat;

    genvar t;
    generate
        for (t = 0; t < NTILES; t = t + 1) begin : g_tile
            localparam [TB-1:0] TID = t;
            wire         t_act_en = act_en && (act_tile == TID);
            wire         t_ref_en = ref_en && (ref_tile == TID);
            wire         t_wr_en  = wr_en  && (wr_tile  == TID);
            wire         t_rd_en  = rd_en  && (rd_tile  == TID);

            // F27 + T1B fix: exact rw_g bit order [7:4]=wr_en, [3:0]=rd_en using u_dig's 4 kept regional flops!
            wire [7:0]   t_rw_g;
            genvar rg;
            for (rg = 0; rg < 4; rg = rg + 1) begin : g_trwg
                assign t_rw_g[4 + rg] = rw_g[4 + rg] && (wr_tile == TID);
                assign t_rw_g[rg]     = rw_g[rg]     && (rd_tile == TID);
            end

            // Route each bank's PRE pulse strictly to the tile currently owning that bank
            wire [15:0]  t_pre_oh;
            genvar bk;
            for (bk = 0; bk < 16; bk = bk + 1) begin : g_pre
                assign t_pre_oh[bk] = pre_oh[bk] && (bank_tile_flat[bk*TB +: TB] == TID);
            end

            wire [16*ROWS-1:0] m_in, m_inb;
            wire [15:0]  m_eq, m_sae, m_saeb, m_csl;
            wire [15:0]  s_eq, s_sae, s_saeb, s_csl;
            wire         m_geq, m_gsae, m_gsaeb, m_dsel;
            wire         s_geq, s_gsae, s_gsaeb, s_dsel;
            wire [575:0] m_dl, m_dlb;
            wire [575:0] t_rd_word;

            hbm3_dram_macro_seq #(.ROWS(ROWS), .RB(4)) u_seq (
                .wck(wck), .clk(dclk_o), .sy(sy), .rw_g(t_rw_g), .rst_n(reset_n),
                .act_en(t_act_en), .act_bank(act_bank), .act_row({10'd0, act_row[3:0]}),
                .pre_bank_oh(t_pre_oh),
                .ref_en(t_ref_en), .ref_row({10'd0, ref_row[3:0]}),
                .wr_en(t_wr_en), .wr_bank(wr_bank), .wr_col(wr_col), .wr_data(wr_data),
                .rd_en(t_rd_en), .rd_bank(rd_bank), .rd_col(rd_col), .rd_data(t_rd_word),
                .m_in(m_in), .m_inb(m_inb),
                .m_eq(s_eq), .m_sae(s_sae), .m_saeb(s_saeb), .m_csl(s_csl),
                .m_geq(s_geq), .m_gsae(s_gsae), .m_gsaeb(s_gsaeb), .m_dsel(s_dsel),
                .m_dl(m_dl), .m_dlb(m_dlb)
            );
            assign tile_rd_flat[t*576 +: 576] = t_rd_word;

            wire [67:0] s_ctl = {s_eq, s_sae, s_saeb, s_csl, s_geq, s_gsae, s_gsaeb, s_dsel};
            wire [67:0] m_ctl;
            assign {m_eq, m_sae, m_saeb, m_csl, m_geq, m_gsae, m_gsaeb, m_dsel} = m_ctl;
`ifdef SYNTHESIS
            genvar k;
            for (k = 0; k < 68; k = k + 1) begin : g_mdrv
                hbm3_macro_drv u_mdrv (.A(s_ctl[k]), .X(m_ctl[k]));
            end
`else
            assign m_ctl = s_ctl;
`endif

`ifdef SYNTHESIS
            `include "dram_macro_inst.svh"
`else
            hbm3_dram_macro_model #(.ROWS(ROWS)) u_macro (
                .IN(m_in), .INB(m_inb), .EQ(m_eq), .SAE(m_sae), .SAEB(m_saeb), .CSL(m_csl),
                .GEQ(m_geq), .GSAE(m_gsae), .GSAEB(m_gsaeb), .DSEL(m_dsel),
                .DL(m_dl), .DLB(m_dlb)
            );
`endif
        end
    endgenerate

    // Clean digital read-data mux (width-safe + T9 packed part-select for Yosys/Icarus/cvc64)
    assign rd_data = ({1'b0, rd_tile_q} < NTILES) ? tile_rd_flat[rd_tile_q*576 +: 576] : 576'd0;

endmodule
`default_nettype wire
