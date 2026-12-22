// Structural body of hbm3_800g_scheduler_32to16 (included under `ifdef SYNTHESIS).
// See hbm3_800g_sched_struct.svh for the per-channel core.
    localparam int NL    = HBM3_HOST_LANES;      // 32 (the structural core is written for 32 lanes / 16 channels)
    localparam int NC    = HBM3_CHANNELS;
    localparam int NLEAF = 36;
    localparam int WW    = LIVE_VALID_CHECK ? HBM3_HOST_DATA_BITS : (HBM3_ADDR_BITS + HBM3_HOST_DATA_BITS);
    localparam int NSL   = (WW + 8) / 9;

    initial
        if (NL != 32 || NC != 16)
            $fatal(1, "hbm3_800g_scheduler_32to16: structural core requires 32 lanes and 16 channels");

    genvar sl, sc, sb, sk, ss;

    wire [HBM3_ADDR_BITS-1:0]      s_addr  [0:NL-1];
    wire [HBM3_HOST_DATA_BITS-1:0] s_wdata [0:NL-1];
    wire [WW-1:0]                  s_word  [0:NL-1];
    generate for (sl = 0; sl < NL; sl = sl + 1) begin : g_unpack
        assign s_addr[sl]  = host_addr[sl*HBM3_ADDR_BITS +: HBM3_ADDR_BITS];
        assign s_wdata[sl] = host_wdata[sl*HBM3_HOST_DATA_BITS +: HBM3_HOST_DATA_BITS];
        if (LIVE_VALID_CHECK) begin : g_w_live
            assign s_word[sl] = s_wdata[sl];
        end else begin : g_w_katb
            assign s_word[sl] = {s_addr[sl], s_wdata[sl]};
        end
    end endgenerate

    // ---- head bank, dual rail, one copy per pair of channels
    wire [3:0] s_bk  [0:NL-1][0:7];
    wire [3:0] s_bkn [0:NL-1][0:7];
    generate for (sl = 0; sl < NL; sl = sl + 1) begin : g_bank
        for (sc = 0; sc < 8; sc = sc + 1) begin : g_c
            for (sb = 0; sb < 4; sb = sb + 1) begin : g_b
                if (USE_REP_IN) begin : g_rep
                    assign s_bk[sl][sc][sb]  = lane_bank_rep_in[(sl*8 + sc)*4 + sb];
                    assign s_bkn[sl][sc][sb] = lane_bank_n_rep_in[(sl*8 + sc)*4 + sb];
                end else begin : g_loc
                    BUFx2_ASAP7_75t_R u_t (.A(s_addr[sl][sb]), .Y(s_bk[sl][sc][sb]));
                    INVx1_ASAP7_75t_R u_n (.A(s_addr[sl][sb]), .Y(s_bkn[sl][sc][sb]));
                end
            end
        end
    end endgenerate

    // ---- egress_ready copies: k = 0..7 serve lanes 4k..4k+3, k = 8 handshake
    wire [8:0] s_er [0:NC-1];
    generate for (sc = 0; sc < NC; sc = sc + 1) begin : g_er
        for (sk = 0; sk < 9; sk = sk + 1) begin : g_k
            if (USE_REP_IN) begin : g_rep
                assign s_er[sc][sk] = egress_ready_rep_in[sc*9 + sk];
            end else begin : g_loc
                BUFx2_ASAP7_75t_R u_b (.A(egress_ready[sc]), .Y(s_er[sc][sk]));
            end
        end
    end endgenerate

    // ---- per-channel cores
    wire [NL-1:0]        s_oh_hr  [0:NC-1];
    wire [NL*NLEAF-1:0]  s_oh_leaf[0:NC-1];
    wire [NL-1:0]        s_oh_nxt_n [0:NC-1];
    wire [NC-1:0]        s_sv, s_sv_out, s_tf;
    wire [3:0]           s_cur_bank [0:NC-1];
    wire [WW-1:0]        s_eg_word [0:NC-1];

    generate for (sc = 0; sc < NC; sc = sc + 1) begin : g_ch
        wire [NL-1:0]   vc, vcn;
        wire [NL*4-1:0] bk_ch, bkn_ch;
        for (sl = 0; sl < NL; sl = sl + 1) begin : g_l
            if (USE_CH_MATCH_IN) begin : g_m_in
                if (CH_MATCH_QUALIFIED) begin : g_q
                    assign vc[sl]  = lane_ch_match_in[sl*16 + sc];
                    assign vcn[sl] = lane_ch_match_n_in[sl*16 + sc];
                end else begin : g_nq
                    assign vc[sl]  = host_valid[sl] & lane_ch_match_in[sl*16 + sc];
                    assign vcn[sl] = ~vc[sl];
                end
            end else begin : g_m_dec
                assign vc[sl]  = host_valid[sl] & (s_addr[sl][7:4] == sc[3:0]);
                assign vcn[sl] = ~vc[sl];
            end
            assign bk_ch[sl*4 +: 4]  = s_bk[sl][sc/2];
            assign bkn_ch[sl*4 +: 4] = s_bkn[sl][sc/2];
        end

        hbm3_800g_sched_core #(.NLEAF(NLEAF)) u_core (
            .clk(clk_core), .rst_n(rst_n),
            .vc(vc), .vcn(vcn), .bk(bk_ch), .bkn(bkn_ch),
            .er_hs(s_er[sc][8]), .cur_bank(s_cur_bank[sc]),
            .sv(s_sv[sc]), .sv_out(s_sv_out[sc]), .tf(s_tf[sc]),
            .oh_hr(s_oh_hr[sc]), .oh_leaf(s_oh_leaf[sc]), .oh_nxt_n(s_oh_nxt_n[sc])
        );

        // one-hot output mux, 9 bits per select leaf
        for (ss = 0; ss < NSL; ss = ss + 1) begin : g_mux
            localparam int MW = (9*ss + 9 <= WW) ? 9 : (WW - 9*ss);
            wire [NL-1:0]    m_sel;
            wire [NL*MW-1:0] m_d;
            for (sl = 0; sl < NL; sl = sl + 1) begin : g_d
                assign m_sel[sl]         = s_oh_leaf[sc][sl*NLEAF + ss];
                assign m_d[sl*MW +: MW]  = s_word[sl][9*ss +: MW];
            end
            hbm3_800g_ohmux #(.W(MW)) u_mux (.sel(m_sel), .d(m_d), .y(s_eg_word[sc][9*ss +: MW]));
        end

        assign egress_wdata[sc*HBM3_HOST_DATA_BITS +: HBM3_HOST_DATA_BITS] = s_eg_word[sc][HBM3_HOST_DATA_BITS-1:0];

        if (LIVE_VALID_CHECK) begin : g_live
            // Stand-alone configuration (not timing critical): binary lane index and
            // captured address, derived from the structural next one-hot.
            logic [$clog2(NL)-1:0]      sel_lane_q, pos_nxt;
            logic [HBM3_ADDR_BITS-1:0]  sel_addr_q;
            integer li;
            always_comb begin
                pos_nxt = '0;
                for (li = 0; li < NL; li = li + 1)
                    if (!s_oh_nxt_n[sc][li]) pos_nxt = pos_nxt | li[$clog2(NL)-1:0];
            end
            always_ff @(posedge clk_core or negedge rst_n) begin
                if (!rst_n) begin
                    sel_lane_q <= '0;
                    sel_addr_q <= '0;
                end else if (s_tf[sc]) begin
                    sel_lane_q <= pos_nxt;
                    sel_addr_q <= s_addr[pos_nxt];
                end
            end
            assign egress_valid[sc] = s_sv_out[sc] && host_valid[sel_lane_q];
            assign egress_addr[sc*HBM3_ADDR_BITS +: HBM3_ADDR_BITS] = sel_addr_q;
            assign s_cur_bank[sc] = sel_addr_q[3:0];
        end else begin : g_katb
            assign egress_valid[sc] = s_sv_out[sc];
            assign egress_addr[sc*HBM3_ADDR_BITS +: HBM3_ADDR_BITS] =
                s_eg_word[sc][HBM3_HOST_DATA_BITS +: HBM3_ADDR_BITS];
            assign s_cur_bank[sc] = s_eg_word[sc][HBM3_HOST_DATA_BITS +: 4];
        end
        assign egress_bank[sc*4 +: 4] = s_cur_bank[sc];
    end endgenerate

`ifdef HBM3_GL_SIM
    // Simulation-only probes with the names the behavioural branch has, so that
    // testbenches which look into the scheduler also run on the structural branch.
    logic [NC-1:0]         sel_valid;
    logic [$clog2(NL)-1:0] sel_lane [0:NC-1];
    always @* begin : p_gl_probe
        integer pc, pl;
        for (pc = 0; pc < NC; pc = pc + 1) begin
            sel_valid[pc] = s_sv[pc];
            sel_lane[pc]  = '0;
            for (pl = 0; pl < NL; pl = pl + 1)
                if (s_oh_hr[pc][pl]) sel_lane[pc] = pl[$clog2(NL)-1:0];
        end
    end
`endif

    // ---- host_ready
    generate for (sl = 0; sl < NL; sl = sl + 1) begin : g_hr
        wire [NC-1:0] hr_sel, hr_er;
        for (sc = 0; sc < NC; sc = sc + 1) begin : g_c
            assign hr_sel[sc] = s_oh_hr[sc][sl];
            assign hr_er[sc]  = s_er[sc][sl/4];
        end
        wire hr_raw;
        hbm3_800g_hr16 u_hr (.sel_oh(hr_sel), .er(hr_er), .hr(hr_raw));
        if (LIVE_VALID_CHECK) begin : g_live
            assign host_ready[sl] = hr_raw && host_valid[sl];
        end else begin : g_nolive
            assign host_ready[sl] = hr_raw;
        end
    end endgenerate
