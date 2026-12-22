#!/usr/bin/env bash
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$REPO/build/sim" "$REPO/build/floorplan"

echo "=== [1/2] Modular Floorplan Geometry & Overlap Verification (NTILES = 2, 4, 8, 20) ==="
for N in 2 4 8 20; do
    python3 "$REPO/scripts/die/floorplan_tiled.py" --ntiles "$N" \
        --out "$REPO/build/floorplan/plan_${N}tile.json"
done

echo ""
echo "=== [2/2] Multi-Tile RTL 5-Suite Simulation (Icarus Verilog, NTILES = 2, 4, 8, 20) ==="
for N in 2 4 8 20; do
    echo "--- Running NTILES=$N ($((N * 18)) KB raw / $((N * 16)) KB net) ---"
    iverilog -g2012 -Ptb_tiled_dram.NTILES="$N" \
        -I"$REPO/rtl/hbm3_800g" -I"$REPO/rtl/phy" -I"$REPO/rtl/dram" \
        -o "$REPO/build/sim/sim_${N}tile.vvp" \
        "$REPO/rtl/phy/hbm3_phy_ddr_io.sv" \
        "$REPO/rtl/dram/hbm3_dram_macro_model.sv" \
        "$REPO/rtl/dram/hbm3_dram_macro_seq.sv" \
        "$REPO/rtl/dram/open_hbm3_dram.sv" \
        "$REPO/rtl/dram/open_hbm3_dram_core_tiled.sv" \
        "$REPO/tb/tb_tiled_dram.sv"
    vvp "$REPO/build/sim/sim_${N}tile.vvp" | tee "$REPO/build/sim/sim_${N}tile.log"
    grep -q "^PASS$" "$REPO/build/sim/sim_${N}tile.log"
done

echo ""
echo "ALL_TILED_VERIFICATION_PASS (NTILES = 2, 4, 8, 20)"
