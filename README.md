# OpenHBM3-SKY130-Tiled

**A Modular Multi-Tile HBM3-Protocol 1T1C Embedded DRAM Architecture in SkyWater 130 nm CMOS**

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25557778.svg)](https://doi.org/10.5281/zenodo.25557778)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![PDK: SkyWater SKY130](https://img.shields.io/badge/PDK-SkyWater_SKY130_130nm-008c6e.svg)](https://github.com/google/skywater-pdk)
[![RTL Regression: 4/4 PASS](https://img.shields.io/badge/Multi--Tile_RTL-2x%20%7C%204x%20%7C%208x%20%7C%2020x%20PASS-brightgreen.svg)](#2-multi-tile-rtl--floorplan-verification-2--4--8--20)
[![2x Physical Sign-Off: Block & Chip LVS MATCH](https://img.shields.io/badge/2x_GDSII_v8b-Block%20%26%20Chip%20LVS%20MATCH-1b5fa7.svg)](#key-verified-results-2-tile-v8b_tapeout)

**Author:** İlker Taş — ORCID [0009-0008-5265-3720](https://orcid.org/0009-0008-5265-3720) · ITLabsAI Open Source Hardware Initiative  
**Citation DOIs:** Version `v1.0.0`: [10.5281/zenodo.25557778](https://doi.org/10.5281/zenodo.25557778) · All versions (concept DOI): [10.5281/zenodo.25557777](https://doi.org/10.5281/zenodo.25557777)  
**Papers:** [English PDF (`PAPER_SKY130_TILED.pdf`)](docs/paper/PAPER_SKY130_TILED.pdf) · [Markdown (EN)](docs/PAPER_SKY130_TILED.md) · [Türkçe PDF (`PAPER_SKY130_TILED_TR.pdf`)](docs/paper/PAPER_SKY130_TILED_TR.pdf) · [Markdown (TR)](docs/PAPER_SKY130_TILED_TR.md) · [28-Defect Empirical Log (`HATALAR.md`)](docs/HATALAR.md)

---

## Overview

**OpenHBM3-SKY130-Tiled** scales open-source 1T1C embedded DRAM in the manufacturable **SkyWater 130 nm CMOS (SKY130)** process beyond fixed single-macro test chips (`16 KB` net / `18 KB` raw) into a **modular multi-tile HBM3-protocol memory architecture** (`NTILES × 16 KB net / 18 KB raw`) using **100% open-source EDA tools** (`Yosys`, `OpenROAD`, `OpenSTA`, `KLayout`, `OSS CVC`, `Icarus Verilog`).

Every capacity (`2×, 4×, 8×, 20×` verified; up to `96× = 1.50 MB` net at full `32 × 26 mm` SKY130 reticle scale) shares the **exact same 136-pad ESD ring** (`0` extra external pads), 80-lane `400 Mb/s/pin` LVSTL/SST DDR PHY (`32 Gb/s` raw), 8-byte DBI-DC, SECDED `(72,64)` ECC, and fixed `RL = 18 / WL = 6` protocol latency.

| Assembled `2× Tile (32 KB Net / 36 KB Raw)` SKY130 GDSII (`25.80 mm²`) | Modular Multi-Tile & `T18` Parallel-Root Clocking Architecture |
| :---: | :---: |
| ![2-Tile GDSII](docs/paper/figures/fig2_die_2tile_gds.png) | ![Tiled Architecture](docs/paper/figures/fig1_tiled_arch.png) |

### Three Core Hardware Innovations
1. **Face-to-Face Mirror-Spine Floorplan (`T12`):** Flipping `Tile 0` vertically (`MX`) across a `440 µm` shared central digital spine places all `2,304` differential data lines (`DL/DLB`) and both tile sequencers face-to-face, cutting post-placement wirelength (HPWL) by **41.3%** (`6.49 m → 3.81 m`).
2. **Self-Phase-Locking Parallel-Root Clocking (`T18`):** Splits a co-located `0.15 ns` pre-CTS root (`u_wctl_pre + u_dclk`) from a toggle-locked CTS phase generator (`u_wph`), cutting `dclk` insertion delay by **57.4%** (`19.79 ns → 8.43 ns`) and closing `12/12` `CK → WCK` edges (`+0.361..+3.275 ns`) across SS/TT/FF with only two symmetric `clkinv_4` inverters.
3. **Single-Tile `REFab` Serialization (`T6`) & Zero-Extra-Pad Addressing:** Upper row-address bits `act_row[13:4]` address up to `1,024` tiles (`16 MB` net) without adding pads, while `REFab` refreshes one tile per command to keep peak `VPP/VDD` refresh current constant at `1×`.

---

## Key Verified Results (`2× Tile` `v8b_tapeout`)

| Verification Gate | Verified Result | Notes / Evidence |
|---|---|---|
| **Synthesizability & Cell Library** | **100% SKY130 HD** | `Yosys` → `sky130_fd_sc_hd`, `752,723` cells (incl. fillers), `25.80 mm²` (`4.48 × 5.76 mm`) |
| **Transistor-Level Block LVS (`sky130_lvs.sh`)** | **`MATCH`** | `INFO : Congratulations! Netlists match.` (`752,723` cells, `60,424` nets, `0` shorts/opens) |
| **Top-Level 136-Pad Chip LVS (`chip_lvs.py`)** | **`MATCH`** | `136/136` pads `OK`, `0` opens, `0` shorts, `7` isolated supply domains |
| **Independent Red-Team Audit** | **`PASS`** | `0` floating inputs, `0` unconnected macro pins, `0` 5 nm off-grid shapes, `0` zero-area |
| **Detailed-Route DRC & Antenna** | **`0` / `0`** | `0` OpenROAD DRT-DRC, `0` antenna nets, `2,006/2,006` KLayout min-area fixed |
| **`12/12 CK → WCK` Edges (SS/TT/FF)** | **`12/12 PASS`** | `SS: +0.361..+3.275 ns`, `TT: +1.092..+2.680 ns`, `FF: +1.375..+2.465 ns` |
| **Dual-Tile `macro_pins` (32 Banks, SS SPEF)** | **`2/2 PASS`** | Tile 0: `open ≥ 4.20 ns`, slew `≤ 0.817 ns`; Tile 1: `open ≥ 4.70 ns`, slew `≤ 0.550 ns` |
| **80-Lane Per-Bit DDR Windows (SPEF)** | **`≥ 1.54 / 1.70 ns`** | Write `≥ 1.54 ns`, Read (`2 pF`) `≥ 1.70 ns` vs. `2.50 ns` UI (`400 Mb/s/pin`) |
| **3-Corner Post-Route SDF `cvc64` GLS** | **`3/3 PASS`** | SS/TT/FF: `locked_o=1`, `3,200/3,200` pin bits exact match, **`0/0/0` real `$setuphold`** |
| **PDNSim Static IR & Wire EM (TT)** | **`0` Wire EM** | `0 / 1,214,371` wire EM; `VSS 3.64%`, `VDDQ 4.89%`, `VDD 6.12%` peak (`2.12%` avg on 4 pads) |

### Modular Capacity & Silicon-Packing Trajectory (`docs/paper/data/tiled_scaling.csv`)

| Config | Grid | Raw / Net Capacity | External Pads | Die Size (`mm`) | Die Area (`mm²`) | 1T1C Array Fill | Verification Status |
|---|---|---:|---:|---|---:|---:|---|
| `1×` (`die35` ref) | `1 × 1` | `18 / 16 KB` | `136` | `4.40 × 3.40` | `14.96` | `36.1%` | Reference GDSII Sign-Off |
| **`2×` (`v8b_tapeout`)** | **`1 × 2`** | **`36 / 32 KB`** | **`136`** | **`4.48 × 5.76`** | **`25.80`** | **`41.9%`** | **Full GDSII + Block/Chip LVS + 3-Corner SDF GLS** |
| `4×` (`NTILES=4`) | `2 × 2` | `72 / 64 KB` | `136` | `8.18 × 5.34` | `43.68` | `49.5%` | 5-Suite RTL PASS (`0` err) + `0`-Overlap FP |
| `8×` (`10×10` MPW fit) | `2 × 4` | `144 / 128 KB` | `136` | `8.18 × 9.18` | `75.09` | `57.6%` | 5-Suite RTL PASS (`0` err) + `0`-Overlap FP |
| `20×` (`NTILES=20`) | `4 × 5` | `360 / 320 KB` | `136` | `15.54 × 11.10` | `172.49` | `62.7%` | 5-Suite RTL PASS (`0` err) + `0`-Overlap FP |
| `45×` (`20×20` die) | `5 × 9` | `810 / 720 KB` | `136*` | `19.19 × 18.77` | `360.20` | `67.5%` | Geometric Packing Projection |
| `96×` (SKY130 Reticle) | `8 × 12` | `1728 / 1536 KB` | `136*` | `30.21 × 24.53` | `741.05` | `70.0%` | Max `32 × 26 mm` Litho Reticle (`1.50 MB` net) |

> **Transparent Claim Boundaries:** Not yet fabricated in silicon. Remaining `v8b_tapeout` ±10% OCV STA residuals (`25` FF / `11` TT hold endpoints at `-0.191 / -0.160 ns`, `2` SS slew pins at `1.70 ns`), `6` legacy `VPL` `m3.3ab` DRC markers (permanently fixed in `floorplan.py` for the next clean rebuild), `5` localized `via4` array EM residuals, and official foundry MPW precheck steps (Magic DRC, sliding-window CMP density, seal ring) are fully documented in Section VI of the paper and `docs/HATALAR.md`.

---

## Installation & Prerequisites

Tested on Linux (x86_64) using **100% open-source EDA tools**:

| Tool | Purpose | Tested Version |
|---|---|---|
| **Icarus Verilog** (`iverilog`, `vvp`) | Multi-tile RTL verification (`2×/4×/8×/20×`) | `14.0` (or `12+`) |
| **Yosys** | RTL synthesis to `sky130_fd_sc_hd` | `0.66+` |
| **OpenROAD** (`pip install openroad` or native) | Floorplan, PDN, Placement, CTS, Routing, OpenRCX, OpenSTA | `v2.0+` |
| **KLayout** (`klayout`) | GDSII assembly, DRC, Transistor-Level Block LVS, Chip LVS, die rendering | `0.30+` |
| **OSS CVC** (`cvc64`) | 3-corner post-route SDF gate-level simulation (`$setuphold`) | `7.00b` |
| **Python 3** (`matplotlib`, `numpy`, `Pillow`) | Floorplan planner, sign-off audits, figure regeneration | `3.10+` |
| **Pandoc + Chromium** *(optional)* | Recompile English & Turkish PDFs from Markdown | `pandoc 3+` |

### 1. Clone & Fetch SkyWater SKY130 Standard-Cell PDK
```bash
git clone https://github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled.git
cd OpenHBM3-SKY130-Tiled

# Fetch SkyWater SKY130 standard-cell libraries, LEF, and platform files into synth/sky130/
bash scripts/fetch_sky130.sh

# Optional: Python venv with OpenROAD & plotting dependencies
python3 -m venv .venv && source .venv/bin/activate
pip install openroad matplotlib numpy pillow
```

---

## Quick-Start Workflows

### 2. Multi-Tile RTL & Floorplan Verification (`2× / 4× / 8× / 20×`)
Runs the 5-suite protocol regression (`ACT/WR/RD/PRE`, cross-tile isolation, interleaved multi-tile open banks, single-tile `REFab` retention, and `ECC/DBI`) + zero-overlap floorplan verification across all four capacities:
```bash
bash scripts/run_tiled_verify.sh
```
Generate a standalone floorplan plan for any `NTILES`:
```bash
python3 scripts/die/floorplan_tiled.py --ntiles 20 --out build/plan_20tile.json
```

### 3. SKY130 Synthesis, Place-and-Route & Multi-Corner STA (`2× Tile`)
```bash
# 1) RTL Synthesis (Yosys -> SKY130 HD netlist)
python3 scripts/sky130_flow.py synth dram_die_2tile build/die_2tile

# 2) Full Physical Implementation (Mirror-Spine Floorplan, PDN, Placement, T18 CTS, Routing, OpenRCX SPEF)
python3 scripts/sky130_flow.py pnr dram_die_2tile build/die_2tile

# 3) Post-Route Multi-Corner STA (SS / TT / FF with real SPEF + ±10% OCV)
for C in ss tt ff; do
  python3 scripts/sky130_flow.py sta dram_die_2tile build/die_2tile --corner "$C" --post
done
```

### 4. Physical Sign-Off, LVS, Red-Team Audit & 3-Corner SDF GLS
```bash
# Assemble 136-pad chip GDSII + Implant closure + KLayout MinArea + Pad/Chip LVS
python3 scripts/die/assemble.py build/die_2tile build/chip_2tile
python3 scripts/die/chip_lvs.py build/chip_2tile/open_hbm3_dram_chip_2tile.gds

# Independent OpenDB/GDS red-team audit (floating pins, macro power ITerms, 5 nm grid, jumpers)
python3 scripts/die/silicon_redteam_audit.py --dir build/die_2tile --gds build/chip_2tile/open_hbm3_dram_chip_2tile.gds

# Transistor-level Block LVS (KLayout)
bash scripts/sky130_lvs.sh build/die_2tile/dram_die_2tile.gds build/die_2tile/dram_die_2tile_lvs.cdl

# 3-corner post-route SDF gate-level simulation (OSS CVC cvc64)
python3 scripts/die/cvc64_protocol_2tile.py --dir build/die_2tile
```

### 5. Regenerate All 7 Publication Figures & Both PDFs
All 8 publication CSV datasets are tracked in `docs/paper/data/`, so every figure and both PDFs rebuild standalone without running PnR:
```bash
python3 scripts/paper/figures_tiled.py plot    # Rebuilds docs/paper/figures/fig1..fig7.png (300 DPI)
bash scripts/paper/build_pdf.sh both           # Rebuilds English & Turkish PDFs
```

---

## Repository Structure

```text
OpenHBM3-SKY130-Tiled/
├── rtl/
│   ├── dram/                   # Modular core (open_hbm3_dram_core_tiled.sv), die top, macro seq & model
│   ├── phy/                    # 80-lane LVSTL/SST DDR PHY front-end & blackboxes
│   ├── hbm3_800g/              # Shared HBM3 protocol definitions & headers
│   └── tech/                   # SKY130 hand-placed clock/delay shims (T18 2x clkinv_4)
├── tb/
│   └── tb_tiled_dram.sv        # Parameterized 5-suite multi-tile protocol testbench
├── netlists/sky130/
│   ├── dram_macro/             # Custom 16 KB net (18 KB raw) 1T1C macro (GDS, T26-fixed LEF, LIB, SPICE)
│   └── phy_analog/             # Custom LVSTL CT_RX, 40-Ohm SST TX, VREF DAC (GDS, LEF, LIB, SPICE)
├── scripts/
│   ├── fetch_sky130.sh         # One-command SkyWater SKY130 PDK downloader
│   ├── run_tiled_verify.sh     # Standalone 4-capacity (2x/4x/8x/20x) RTL + floorplan regression
│   ├── sky130_flow.py          # Yosys + OpenROAD + OpenSTA synthesis/PnR/STA driver
│   ├── sky130_lvs.sh           # KLayout transistor-level Block LVS flow
│   ├── die/                    # Mirror-Spine floorplan, T18 CTS, PDN, SPEF ECO, Chip LVS, Red-Team audit, cvc64 GLS
│   ├── padring/                # Fixed 136-pad ESD ring generator & checker
│   └── paper/                  # Standalone CSV collector, 300-DPI figure plotter, KLayout die renderer, PDF builder
└── docs/
    ├── PAPER_SKY130_TILED.md   # English publication manuscript (18 verified IEEE references)
    ├── PAPER_SKY130_TILED_TR.md# Turkish publication manuscript
    ├── HATALAR.md              # Empirical catalog of 28 multi-tile integration defects (T1–T26)
    └── paper/
        ├── PAPER_SKY130_TILED.pdf
        ├── PAPER_SKY130_TILED_TR.pdf
        ├── data/*.csv          # 8 tracked publication CSV datasets
        └── figures/*.png       # 7 publication-grade 300-DPI figures + raw KLayout GDS render
```

---

## Citation & License

Licensed under the **Apache License 2.0** ([LICENSE](LICENSE)).  
Machine-readable citation metadata is provided in [`CITATION.cff`](CITATION.cff).

```bibtex
@misc{tas2026openhbm3tiled,
  author       = {Taş, İlker},
  title        = {{OpenHBM3-Tiled: A Modular Multi-Tile HBM3-Protocol 1T1C DRAM Architecture in SkyWater 130 nm CMOS}},
  year         = {2026},
  month        = dec,
  publisher    = {Zenodo},
  version      = {1.0.0},
  doi          = {10.5281/zenodo.25557778},
  url          = {https://doi.org/10.5281/zenodo.25557778},
  note         = {Concept DOI (all versions): 10.5281/zenodo.25557777 · GitHub: https://github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled · ORCID: 0009-0008-5265-3720}
}
```
