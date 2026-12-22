// The LVSTL receiver and the SST output stage for the gate-level simulation with SDF: the same
// behaviour as rtl/phy/hbm3_io_models.sv plus specify paths, so that the routed SDF's delays of
// these macros (their Liberty arcs: receiver 0.5 .. 1.7 ns) are applied
`timescale 1ns/1ps
module ct_rx (input wire INP, input wire INN, output wire Q);
    assign Q = (INP === 1'b1);
    specify
        (INP => Q) = (0, 0);
        (INN => Q) = (0, 0);
    endspecify
endmodule

module sst_out (input wire UP, DN, input wire GU0, GU1, GU2, GU3, GU4,
                input wire GD0, GD1, GD2, GD3, GD4, output wire PAD);
    wire up_d, dn_d;
    buf (up_d, UP);
    buf (dn_d, DN);
    assign (strong0, strong1) PAD = up_d ? 1'b1 : 1'bz;
    assign (weak0, weak1) PAD = dn_d ? 1'b0 : 1'bz;
endmodule
