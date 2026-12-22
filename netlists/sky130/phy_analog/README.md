# SKY130 analog PHY blocks (full-custom layout)

| Block | Layout | DRC | LVS | SPICE |
|---|---|---|---|---|
| VREF DAC: 128-segment poly ladder (res_high_po_0p69) + 16 per-slicer 6-bit selectors (nfet pass-gate trees, 1 pF MiM decoupling each: the kickback of the slicer, V3), 217 x 785 um | `vref_dac.gds.gz`, generator `scripts/phy_analog/vref_layout.py` (`WHAT=dac NSEL=16`) | KLayout `sky130A_mr.drc` (FEOL, BEOL, grid) 0, Magic `drc(full)` 0 | KLayout (`scripts/phy_analog/analog.lvs`) against `vref_dac_lvs.spice`: match | `spice/sky130/run_vref.py` (schematic `spice/sky130/vref_dac.sp`) |

The ladder is one per 16 slicers (8 lanes x R / F); a 160-slicer channel needs 10.
| DCC adjuster (WCK path): two slow inverter stages with 4-bit binary NMOS / PMOS legs (L 0.5, 9.7 fF MiM on the slow node), two buffers; 24.5 x 32 um | `dcc_adj.gds.gz`, generator `scripts/phy_analog/dcc_layout.py` | KLayout 0, Magic 0 | match against `dcc_adj_lvs.spice` | `spice/sky130/run_dcc.py` (schematic `spice/sky130/dcc.sp`) |

| DCC duty detector: StrongARM slicer sampling the clock against VDD / 2 (poly divider 2 x 28.5 kohm, 98 fF MiM), chopper transmission gates, SR latch; ring oscillator (NAND + 4 inverters L 1, 20 fF per node, switchable 25 / 50 / 100 fF on two nodes, DT0..DT2 from the LFSR), 49 MOS, 82 x 35 um | `dcc_det.gds.gz`, generator `scripts/phy_analog/dcc_det_layout.py` on `scripts/phy_analog/mosgen.py` | KLayout 0, Magic 0 | match against `dcc_det_lvs.spice` | `spice/sky130/run_dcc.py` C2 (schematic `DCC_SMP`, `DCC_RING` in `spice/sky130/dcc.sp`) |
| DQ receiver: p-input StrongARM latch (input pair W 8 / L 0.3, 4 fingers) + SR latch of two NOR2, 19 MOS, 24 x 13 um | `dq_rx.gds.gz`, generator `scripts/phy_analog/dq_rx_layout.py` | KLayout 0, Magic 0 | match against `dq_rx_lvs.spice` | `spice/sky130/run_phy.py` P2 (schematic), P5 (extracted layout) |
| LVSTL DQ driver output stage: 8 slices x (up half VDDQ -> PAD and down half PAD -> VSS: main leg + 5 binary trim legs, nfet_01v8 in series with res_high_po segments of 0.69 .. 5.73 um width), 73.1 x 310 um (fits the 75 um pad pitch); pre-driver and trim gating in standard cells | `sst_out.gds.gz`, generator `scripts/phy_analog/sst_layout.py` | KLayout 0, Magic 0 | match against `sst_out_lvs.spice` (8 x 12 MOS, 8 x 40 resistor segments) | `spice/sky130/run_phy.py` P1, P4 |
| Continuous-time LVSTL input receiver of the DRAM die (CK, WCK, R, C, DQ): p-input pair W 16 / L 0.3 with diode NMOS loads, both halves mirrored to one output (equal rise / fall currents, duty kept), two inverters; bias by a diode PMOS into a long NMOS; 15 MOS, 25.9 x 14.1 um plus metal-4 VDD / VSS straps for the die grid (cell 32 um tall); 115 / 250 / 420 uA (SS / TT / FF) | `ct_rx.gds.gz`, generator `scripts/phy_analog/ct_rx_layout.py` | KLayout 0, Magic 0 | match against `ct_rx_lvs.spice` | `spice/sky130/run_ctrx.py` R1-R3 (schematic `CT_RX` in `spice/sky130/phy_io.sp`), `PEX=1` on the extracted layout: TT / SS / FF PASS |

`scripts/phy_analog/mosgen.py`: netlist-driven layout of small custom blocks (one PMOS row, one
NMOS row with the poly resistors, MiM capacitors over the PMOS row, two metal-2 routing channels
joined by metal-3 jumpers, so that no vertical-constraint cycles arise). `scripts/phy_analog/check.sh
<gds> <top>`: KLayout DRC, Magic DRC and LVS in one go.

## Pad ring (SkyWater I/O library with its ESD)

`scripts/padring/merge_io.py` merges `sky130_fd_io` (google/skywater-pdk-libs-sky130_fd_io)
and `sky130_ef_io` (open_pdks `sky130/custom/sky130_fd_io`) into one library;
`scripts/padring/padring.py` builds the ring of a die (`die=dram`: 4400 x 3400 um, 125 pads:
101 signals on `sky130_ef_io__analog_esd_pad` (bond pad + primary ESD diodes, direct core
connection for the LVSTL front end), VDDQ x 8 (analog ESD pads), VCCD / VSSD x 4 and VDDIO /
VSSIO x 2 and VDDA (VPP, 3.3 V) / VSSA x 2 (clamped power pads with their rail clamps), corner
cells, com_bus_slice fillers). Pin positions: `padring_dram_pins.txt`.
`scripts/padring/ring_check.py`: the 17 metal-4 / metal-5 ring buses are each one net on all
four edges: PASS. KLayout `sky130A_mr.drc` (FEOL, BEOL, grid) of the whole ring: 0. The
corner cells are mirrored copies of the drawn one; every cell is aligned on its second
metal-5 bus track. SkyWater 130 has no microbumps: wire-bond pads.
