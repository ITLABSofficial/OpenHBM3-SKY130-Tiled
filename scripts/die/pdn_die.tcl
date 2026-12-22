####################################
# power grid of the SKY130 DRAM die block (scripts/sky130_flow.py BLOCKS["dram_die"], from scripts/die/):
# the standard-cell grid of pdn.tcl plus a ring of VDD / VSS / VDDQ in the margin between the
# core area and the block edge (fed from the pads by the special wires of
# scripts/die/floorplan.py power_hook); VDDQ is the LVSTL output supply of the sst_out stages
####################################
set_voltage_domain -name {CORE} -power {VDD} -ground {VSS} -secondary_power {VDDQ}
define_pdn_grid -name {grid} -voltage_domains {CORE}
add_pdn_ring -grid {grid} -layers {met5 met4} -widths {6.0 6.0} -spacings {2.0 2.0} -core_offsets {3.0 3.0} \
  -nets {VSS VDD}
# VDDQ: a ring of its own outside these, 12 um wide (die18: 6 um, in this ring: 183 mV of drop at
# the far output stages, scripts/die/ir_pads.py). One add_pdn_ring per grid only (a second call made
# nothing): drawn by scripts/die/floorplan.py power_hook (vddq_ring) as special wires
add_pdn_stripe -grid {grid} -layer {met1} -width {0.48} -pitch {5.44} -offset {0} -followpins -nets {VDD VSS}
add_pdn_stripe -grid {grid} -layer {met4} -width {1.600} -pitch {27.140} -offset {13.570} -extend_to_core_ring -nets {VDD VSS}
add_pdn_stripe -grid {grid} -layer {met5} -width {1.600} -pitch {27.200} -offset {13.600} -extend_to_core_ring -nets {VDD VSS}
add_pdn_connect -grid {grid} -layers {met1 met4}
add_pdn_connect -grid {grid} -layers {met4 met5}
####################################
# macro grids
####################################
define_pdn_grid -name {CORE_macro_grid_1} -voltage_domains {CORE} -macro \
  -orient {R0 R180 MX MY} -halo {2.0 2.0 2.0 2.0} -default -grid_over_boundary
add_pdn_connect -grid {CORE_macro_grid_1} -layers {met4 met5}
define_pdn_grid -name {CORE_macro_grid_2} -voltage_domains {CORE} -macro \
  -orient {R90 R270 MXR90 MYR90} -halo {2.0 2.0 2.0 2.0} -default -grid_over_boundary
add_pdn_connect -grid {CORE_macro_grid_2} -layers {met4 met5}
