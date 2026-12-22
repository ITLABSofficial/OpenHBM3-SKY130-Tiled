// Black boxes of the full-custom LVSTL I/O blocks of the SKY130 DRAM die for synthesis and place &
// route (layouts: netlists/sky130/phy_analog/{ct_rx,sst_out}.gds.gz, abstracts *.lef, timing
// *_<corner>.lib from scripts/phy_analog/liberty.py; supplies through the power grid).
// Simulation models: rtl/phy/hbm3_io_models.sv.
(* blackbox *)
module ct_rx (
    input  wire INP,      // pad
    input  wire INN,      // VREF
    output wire Q
);
endmodule

(* blackbox *)
module sst_out (
    input  wire UP, DN,
    input  wire GU0, GU1, GU2, GU3, GU4,
    input  wire GD0, GD1, GD2, GD3, GD4,
    output wire PAD
);
endmodule
