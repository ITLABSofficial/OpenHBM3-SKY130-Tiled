// ============================================================================
// hbm3_dram_macro_model.sv -- pin-level model of the SKY130 DRAM macro
// (scripts/dram_macro/dram_layout.py, dram_macro_16x16x576), simulation only.
//
// It does what the transistor-level runs of the macro netlist show
// (spice/sky130/run_macro.py, run_subarray.py) and flags every use of the
// pins that the circuit would not survive:
//   rising SAE[b]   the open row of bank b is sensed into the bank's latches;
//                   needs EQ[b] low and exactly one IN of the bank high
//   falling IN      the row is restored from the latches; needs SAE high
//                   (else the row is lost)
//   falling CSL[b]  with DSEL high, GSAE low and the data lines driven:
//                   write of DL into the latches of bank b
//   rising GSAE     the data-line amplifier latches the word of the bank
//                   whose CSL is high; with DSEL high it drives DL / DLB
//   retention       a row not restored for longer than T_RET is lost
// ============================================================================
`ifndef HBM3_DRAM_MACRO_MODEL_SV
`define HBM3_DRAM_MACRO_MODEL_SV
`timescale 1ns/1ps
`default_nettype none

module hbm3_dram_macro_model #(
    parameter int  ROWS  = 16,
    parameter real T_RET = 1.0e8              // ns: 100 ms (SPICE: 0.10 s at 100 C)
) (
    input  wire [16*ROWS-1:0] IN,
    input  wire [16*ROWS-1:0] INB,
    input  wire [15:0]        EQ,
    input  wire [15:0]        SAE,
    input  wire [15:0]        SAEB,
    input  wire [15:0]        CSL,
    input  wire               GEQ,
    input  wire               GSAE,
    input  wire               GSAEB,
    input  wire               DSEL,
    inout  wire [575:0]       DL,
    inout  wire [575:0]       DLB
);
    logic [575:0] mem   [0:16*ROWS-1];
    real          t_rst [0:16*ROWS-1];
    logic [575:0] lat   [0:15];
    bit           sensed [0:15];
    bit           wl_on  [0:16*ROWS-1];       // the word-line was really on (not X at reset)
    bit           sae_on [0:15];
    logic [575:0] gio;
    bit           gio_ok = 0;
    int           errors = 0;
    initial begin
        for (int i = 0; i < 16 * ROWS; i++) begin mem[i] = '0; t_rst[i] = 0.0; end
        for (int b = 0; b < 16; b++) begin sensed[b] = 0; sae_on[b] = 0; end
        for (int i = 0; i < 16 * ROWS; i++) wl_on[i] = 0;
    end

    task automatic err(input string s);
        errors++;
        $display("[MACRO] ERROR t=%0t: %s", $time, s);
    endtask

    function automatic int open_count(input int b);
        int n = 0;
        for (int r = 0; r < ROWS; r++) if (IN[b*ROWS + r] === 1'b1) n++;
        return n;
    endfunction
    function automatic int open_row(input int b);
        int row = -1;
        for (int r = 0; r < ROWS; r++) if (IN[b*ROWS + r] === 1'b1) row = r;
        return row;
    endfunction

`ifdef MACRO_TRACE
    // pin trace in two windows (ns, +mtr_a0= +mtr_a1= +mtr_b0= +mtr_b1=): every edge of the row and
    // column controls, the word written at a falling CSL and the word latched at a rising GSAE
    real mtr_a0 = 0, mtr_a1 = 0, mtr_b0 = 0, mtr_b1 = 0;
    initial begin
        void'($value$plusargs("mtr_a0=%f", mtr_a0)); void'($value$plusargs("mtr_a1=%f", mtr_a1));
        void'($value$plusargs("mtr_b0=%f", mtr_b0)); void'($value$plusargs("mtr_b1=%f", mtr_b1));
    end
    function automatic bit mtr_on();
        return ($realtime >= mtr_a0 && $realtime < mtr_a1) || ($realtime >= mtr_b0 && $realtime < mtr_b1);
    endfunction
    always @(EQ)   if (mtr_on()) $display("[MTR] %0.3f EQ %h", $realtime, EQ);
    always @(SAE)  if (mtr_on()) $display("[MTR] %0.3f SAE %h", $realtime, SAE);
    always @(SAEB) if (mtr_on()) $display("[MTR] %0.3f SAEB %h", $realtime, SAEB);
    always @(CSL)  if (mtr_on()) $display("[MTR] %0.3f CSL %h", $realtime, CSL);
    always @(DSEL or GEQ or GSAE or GSAEB) if (mtr_on())
        $display("[MTR] %0.3f DSEL %b GEQ %b GSAE %b GSAEB %b", $realtime, DSEL, GEQ, GSAE, GSAEB);
    for (genvar i = 0; i < 16 * ROWS; i++) begin : g_trin
        always @(IN[i]) if (mtr_on()) $display("[MTR] %0.3f IN bank %0d row %0d %b INB %b", $realtime, i / ROWS, i % ROWS, IN[i], INB[i]);
    end
    for (genvar b = 0; b < 16; b++) begin : g_trw
        always @(negedge CSL[b]) if (mtr_on())
            $display("[MTR] %0.3f CSLfall bank %0d DSEL %b GSAE %b sensed %0d DL %h DLB^DL %h", $realtime, b, DSEL, GSAE, sensed[b], DL, DL ^ DLB);
    end
    always @(posedge GSAE) if (mtr_on()) #0 $display("[MTR] %0.3f GSAErise CSL %h gio_ok %0d gio %h", $realtime, CSL, gio_ok, gio);
`endif
    for (genvar b = 0; b < 16; b++) begin : g_bank
        always @(posedge SAE[b]) if (SAE[b] === 1'b1) begin
            int r, n;
            sae_on[b] = 1;
            n = open_count(b); r = open_row(b);
            if (EQ[b] !== 1'b0) err($sformatf("bank %0d: SAE with the equaliser on", b));
            if (n != 1) err($sformatf("bank %0d: SAE with %0d rows open", b, n));
            else begin
                if ($realtime - t_rst[b*ROWS + r] > T_RET) begin
                    err($sformatf("bank %0d row %0d: not refreshed for %0.0f ns", b, r, $realtime - t_rst[b*ROWS + r]));
                    mem[b*ROWS + r] = 'x;
                end
                lat[b] = mem[b*ROWS + r];
                sensed[b] = 1;
            end
        end
        always @(negedge SAE[b]) if (sae_on[b] && SAE[b] === 1'b0) begin
            sae_on[b] = 0;
            if (open_count(b) != 0) err($sformatf("bank %0d: SAE off with a row open (row lost)", b));
            sensed[b] = 0;
        end
        always @(negedge CSL[b]) begin
            if (DSEL === 1'b1 && GSAE === 1'b0) begin
                if (!sensed[b]) err($sformatf("bank %0d: write without a sensed row", b));
                if ((^DL) === 1'bx || DL !== ~DLB) err($sformatf("bank %0d: write with undriven data lines", b));
                lat[b] = DL;
            end
        end
    end
    for (genvar i = 0; i < 16 * ROWS; i++) begin : g_row
        always @(posedge IN[i]) if (IN[i] === 1'b1) begin
            wl_on[i] = 1;
            if (INB[i] !== 1'b1 && INB[i] !== 1'b0) err($sformatf("row %0d: INB undefined", i));
            if (EQ[i / ROWS] !== 1'b0) err($sformatf("bank %0d row %0d: word-line on with the equaliser on", i / ROWS, i % ROWS));
        end
        always @(negedge IN[i]) if (wl_on[i] && IN[i] === 1'b0) begin
            wl_on[i] = 0;
            if (SAE[i / ROWS] === 1'b1 && sensed[i / ROWS]) begin
                mem[i] = lat[i / ROWS];
                t_rst[i] = $realtime;
            end else begin
                err($sformatf("bank %0d row %0d: word-line off without the amplifier (row lost)", i / ROWS, i % ROWS));
                mem[i] = 'x;
            end
        end
    end
    always @(posedge GSAE) begin
        int n, b0;
        n = 0; b0 = -1;
        for (int b = 0; b < 16; b++) if (CSL[b] === 1'b1) begin n++; b0 = b; end
        if (n != 1) begin err($sformatf("data-line amplifier latched with %0d column gates open", n)); gio_ok = 0; end
        else begin gio = lat[b0]; gio_ok = sensed[b0]; if (!sensed[b0]) err("read of a bank without a sensed row"); end
    end
    always @(*) if ((^CSL) !== 1'bx && $countones(CSL) > 1) err("more than one column gate open");
    wire drive = (DSEL === 1'b1) && (GSAE === 1'b1);
    assign DL  = drive ? (gio_ok ? gio : 'x) : {576{1'bz}};
    assign DLB = drive ? (gio_ok ? ~gio : 'x) : {576{1'bz}};

    // test hooks (key = {bank, row, col} as in hbm3_dram_array)
    task automatic inject_flip(input logic [23:0] key, input int bitno);
        int i;
        i = key[23:20] * ROWS + (key[19:6] % ROWS);
        mem[i][bitno] = ~mem[i][bitno];
    endtask
endmodule

`default_nettype wire
`endif
