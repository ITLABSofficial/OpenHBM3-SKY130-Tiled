// ============================================================================
// tb_tiled_dram.sv -- Self-Checking Multi-Tile SKY130 HBM3 DRAM Testbench
//
// Parameterizable for ANY NTILES (2 = 36 KB, 4 = 72 KB, 8 = 144 KB, 20 = 360 KB).
// Verifies:
//   1. Cross-Tile Address Aliasing: same (bank, local_row) written with unique
//      576-bit patterns across ALL NTILES tiles, then read back in reverse order
//      (proves Tile i NEVER overwrites Tile j).
//   2. Multi-Bank Simultaneous Open-Row Interleaving: different banks open on
//      different tiles concurrently, interleaved WR/RD/PRE (proves bank_tile_q).
//   3. Walking-1 / Checkerboard 576-bit Data Integrity across tiles (0 bit-swaps).
//   4. REFab multi-tile refresh sweep (0 macro errors, 0 X).
// ============================================================================
`timescale 1ps/1ps
`default_nettype none

module tb_tiled_dram #(
    parameter int NTILES = 2
);
    localparam int LANES  = 80;
    localparam int RL     = 18;
    localparam int WL     = 6;
    localparam int WCK_H  = 2500;   // 5.0 ns WCK = 200 MHz (400 Mb/s/pin SKY130)

    reg              wck = 1'b0;
    reg              ck  = 1'b0;
    reg              reset_n = 1'b0;
    reg  [7:0]       r = 8'd0;
    reg  [7:0]       c = 8'd0;
    reg  [LANES-1:0] dq_in = {LANES{1'b0}};
    wire [LANES-1:0] dq_out;
    wire             drv_en;
    wire [LANES-1:0] drv_en_l;
    wire             dclk_o;
    wire             locked_o;

    always #WCK_H wck = ~wck;
    // CK = WCK / 4 (20 ns period, 10 ns half-period)
    always #(4*WCK_H) ck = ~ck;

    open_hbm3_dram_core_tiled #(.LANES(LANES), .RL(RL), .WL(WL), .NTILES(NTILES)) u_dut (
        .wck(wck), .reset_n(reset_n), .ck(ck), .r(r), .c(c), .ck_ph(2'd2),
        .dq_in(dq_in), .dq_out(dq_out), .drv_en(drv_en), .drv_en_l(drv_en_l),
        .dclk_o(dclk_o), .locked_o(locked_o)
    );

    // Build 16-bit even-parity command word: {op[2:0], parity, payload[11:0]}
    function automatic [15:0] mk_cmd(input [2:0] op, input [11:0] pay);
        reg p;
        begin
            p = ^{op, pay};
            mk_cmd = {op, p, pay};
        end
    endfunction

    // Send one CK-cycle command pair (row_cmd on R[7:0], col_cmd on C[7:0]), then return bus to NOP
    task automatic send_cmd(input [15:0] rcmd, input [15:0] ccmd);
        begin
            @(negedge ck); #500;
            r = rcmd[7:0];  c = ccmd[7:0];
            @(posedge ck); #500;
            r = rcmd[15:8]; c = ccmd[15:8];
        end
    endtask

    task automatic send_cmd_nop(input [15:0] rcmd, input [15:0] ccmd);
        begin
            send_cmd(rcmd, ccmd);
            @(negedge ck); #500;
            r = 8'd0; c = 8'd0;
        end
    endtask

    task automatic idle_ck(input int n);
        integer k;
        begin
            for (k = 0; k < n; k = k + 1) send_cmd(16'd0, 16'd0);
        end
    endtask

    task automatic do_act(input [3:0] bank, input [13:0] row);
        begin
            send_cmd(mk_cmd(3'd1, {bank, row[13:6]}), 16'd0);
            send_cmd(mk_cmd(3'd2, {row[5:0], 6'd0}),  16'd0);
            idle_ck(3);
        end
    endtask

    task automatic do_pre(input [3:0] bank);
        begin
            send_cmd(mk_cmd(3'd3, {bank, 8'd0}), 16'd0);
            idle_ck(3);
        end
    endtask

    task automatic do_refab;
        begin
            send_cmd(mk_cmd(3'd5, 12'd0), 16'd0);
            idle_ck(5);
        end
    endtask

    // Generate deterministic 576-bit word for (tile, bank, row, mode)
    function automatic [575:0] gen_word(input int tile, input int bank, input int row, input int mode);
        reg [575:0] w;
        integer i;
        begin
            w = 576'd0;
            if (mode == 0) begin
                // Unique per-(tile, bank, row) pseudorandom-like pattern
                for (i = 0; i < 18; i = i + 1)
                    w[i*32 +: 32] = ((tile + 1) * 32'h1357_9BDF) ^ ((bank + 3) * 32'h0403_0201) ^
                                    ((row + 7) * 32'hA5A5_5A5A) ^ (i * 32'h0101_0101);
            end else if (mode == 1) begin
                // Checkerboard A5 / 5A
                w = (tile[0]) ? {72{8'h5A}} : {72{8'hA5}};
            end else begin
                // Walking-1 across 576 bits (shifted by tile*19 + bank*3)
                w = 576'd1 << ((tile * 19 + bank * 3 + row) % 576);
            end
            gen_word = w;
        end
    endfunction

    // Drive 8-UI DDR write burst onto dq_in (DBI lanes 64..71 = 0, data 0..63, ECC 72..79)
    task automatic do_wr(input [3:0] bank, input [5:0] col, input [575:0] word);
        integer u, l;
        reg [LANES-1:0] beat [0:7];
        begin
            for (u = 0; u < 8; u = u + 1) begin
                beat[u] = {LANES{1'b0}};
                for (l = 0; l < 64; l = l + 1) beat[u][l] = word[l*8 + u];
                for (l = 0; l < 8;  l = l + 1) beat[u][72 + l] = word[512 + l*8 + u];
            end
            send_cmd_nop(16'd0, mk_cmd(3'd2, {bank, col, 2'd0}));
            // Host launches write data at 4*WL - 1 wck edges after CK posedge
            repeat (4*WL - 4) @(posedge wck);
            for (u = 0; u < 8; u = u + 2) begin
                @(posedge wck); #400; dq_in = beat[u];
                @(negedge wck); #400; dq_in = beat[u+1];
            end
            @(posedge wck); #400; dq_in = {LANES{1'b0}};
            idle_ck(4);
        end
    endtask

    integer errs = 0;
    integer checks = 0;

    // Issue RD and capture 8-UI DDR burst when drv_en asserts
    task automatic do_rd_check(input [3:0] bank, input [5:0] col, input [575:0] exp, input string tag);
        integer u, l, timeout;
        reg [LANES-1:0] cap [0:7];
        reg [575:0] got;
        begin
            send_cmd_nop(16'd0, mk_cmd(3'd1, {bank, col, 2'd0}));
            @(posedge drv_en);
            for (u = 0; u < 8; u = u + 2) begin
                #1000; cap[u]   = dq_out;
                @(negedge wck); #1000; cap[u+1] = dq_out;
                if (u < 6) @(posedge wck);
            end
            // Decode DBI + unpack 576-bit word
            got = 576'd0;
            for (l = 0; l < 64; l = l + 1)
                for (u = 0; u < 8; u = u + 1)
                    got[l*8 + u] = cap[u][l] ^ cap[u][64 + l/8];
            for (l = 0; l < 8; l = l + 1)
                for (u = 0; u < 8; u = u + 1)
                    got[512 + l*8 + u] = cap[u][72 + l];
            checks = checks + 1;
            if (got !== exp) begin
                $display("[FAIL] %s: mismatch!\n  EXP=%0144h\n  GOT=%0144h", tag, exp, got);
                errs = errs + 1;
            end
            idle_ck(4);
        end
    endtask

    integer t, b;
    reg [575:0] pat;
    initial begin
        reset_n = 1'b0;
        repeat (20) @(posedge wck);
        @(negedge ck); #500;
        reset_n = 1'b1;
        // Wait for phase lock
        repeat (40) @(posedge ck);
        if (!locked_o) begin
            $display("[FAIL] locked_o did not assert!");
            $finish;
        end
        $display("[INFO] NTILES=%0d (%0d KB raw) locked_o=1; starting tests...", NTILES, NTILES * 18);

        // --- TEST 1: Cross-Tile Address Aliasing (same bank=0, local_row=5 across ALL tiles) ---
        for (t = 0; t < NTILES; t = t + 1) begin
            do_act(4'd0, (t << 4) | 14'd5);
            do_wr(4'd0, 6'd0, gen_word(t, 0, 5, 0));
            do_pre(4'd0);
        end
        // Read back in REVERSE tile order to prove zero aliasing / overwrite
        for (t = NTILES - 1; t >= 0; t = t - 1) begin
            do_act(4'd0, (t << 4) | 14'd5);
            do_rd_check(4'd0, 6'd0, gen_word(t, 0, 5, 0), $sformatf("ALIAS_T%0d", t));
            do_pre(4'd0);
        end

        // --- TEST 2: Multi-Bank Simultaneous Open-Row Interleaving across Tiles ---
        for (b = 0; b < 4; b = b + 1) begin
            t = b % NTILES;
            do_act(b[3:0], (t << 4) | 14'd9);
        end
        for (b = 0; b < 4; b = b + 1) begin
            t = b % NTILES;
            do_wr(b[3:0], 6'd0, gen_word(t, b, 9, 1));
        end
        for (b = 3; b >= 0; b = b - 1) begin
            t = b % NTILES;
            do_rd_check(b[3:0], 6'd0, gen_word(t, b, 9, 1), $sformatf("INTERLEAVE_B%0d_T%0d", b, t));
        end
        for (b = 0; b < 4; b = b + 1) do_pre(b[3:0]);

        // --- TEST 3: Walking-1 576-bit Integrity across tiles ---
        for (t = 0; t < NTILES; t = t + 1) begin
            do_act(4'd7, (t << 4) | 14'd12);
            do_wr(4'd7, 6'd0, gen_word(t, 7, 12, 2));
            do_rd_check(4'd7, 6'd0, gen_word(t, 7, 12, 2), $sformatf("WALK1_T%0d", t));
            do_pre(4'd7);
        end

        // --- TEST 4: Multi-Tile REFab Sweep (all banks closed) ---
        for (t = 0; t < NTILES * 2; t = t + 1) do_refab();

        // Re-verify Test 1 data survived REFab intact!
        for (t = 0; t < NTILES; t = t + 1) begin
            do_act(4'd0, (t << 4) | 14'd5);
            do_rd_check(4'd0, 6'd0, gen_word(t, 0, 5, 0), $sformatf("POST_REF_T%0d", t));
            do_pre(4'd0);
        end

        // --- TEST 5: Back-to-Back Cross-Tile RD (Consecutive CK cycles: Bank 0 Tile 0 -> Bank 1 Tile 1) ---
        if (NTILES >= 2) begin
            do_act(4'd2, (14'd0 << 4) | 14'd3);
            do_act(4'd3, (14'd1 << 4) | 14'd3);
            do_wr(4'd2, 6'd0, gen_word(0, 2, 3, 0));
            do_wr(4'd3, 6'd0, gen_word(1, 3, 3, 0));
            // Issue RD(Bank 2, Tile 0) and on the VERY NEXT CK cycle issue RD(Bank 3, Tile 1)!
            send_cmd(16'd0, mk_cmd(3'd1, {4'd2, 6'd0, 2'd0}));
            send_cmd_nop(16'd0, mk_cmd(3'd1, {4'd3, 6'd0, 2'd0}));
            begin : b2b_cap
                integer u2, l2, to2;
                reg [LANES-1:0] cap0 [0:7];
                reg [LANES-1:0] cap1 [0:7];
                reg [575:0] g0, g1;
                @(posedge drv_en);
                for (u2 = 0; u2 < 8; u2 = u2 + 2) begin
                    #1000; cap0[u2]   = dq_out;
                    @(negedge wck); #1000; cap0[u2+1] = dq_out;
                    @(posedge wck);
                end
                for (u2 = 0; u2 < 8; u2 = u2 + 2) begin
                    #1000; cap1[u2]   = dq_out;
                    @(negedge wck); #1000; cap1[u2+1] = dq_out;
                    if (u2 < 6) @(posedge wck);
                end
                g0 = 576'd0; g1 = 576'd0;
                for (l2 = 0; l2 < 64; l2 = l2 + 1)
                    for (u2 = 0; u2 < 8; u2 = u2 + 1) begin
                        g0[l2*8 + u2] = cap0[u2][l2] ^ cap0[u2][64 + l2/8];
                        g1[l2*8 + u2] = cap1[u2][l2] ^ cap1[u2][64 + l2/8];
                    end
                for (l2 = 0; l2 < 8; l2 = l2 + 1)
                    for (u2 = 0; u2 < 8; u2 = u2 + 1) begin
                        g0[512 + l2*8 + u2] = cap0[u2][72 + l2];
                        g1[512 + l2*8 + u2] = cap1[u2][72 + l2];
                    end
                checks = checks + 2;
                if (g0 !== gen_word(0, 2, 3, 0)) begin $display("[FAIL] B2B_RD_T0 mismatch!"); errs = errs + 1; end
                if (g1 !== gen_word(1, 3, 3, 0)) begin $display("[FAIL] B2B_RD_T1 mismatch!"); errs = errs + 1; end
            end
            idle_ck(4);
            do_pre(4'd2);
            do_pre(4'd3);
        end

        $display("TILED_DRAM_TB_SUMMARY: NTILES=%0d (%0d KB) checks=%0d errors=%0d",
                 NTILES, NTILES * 18, checks, errs);
        if (errs == 0) $display("PASS");
        else           $display("FAIL");
        $finish;
    end
endmodule
`default_nettype wire
