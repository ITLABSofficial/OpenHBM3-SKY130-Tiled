# OpenHBM3-Tiled: A Modular Multi-Tile HBM3-Protocol 1T1C DRAM Architecture in SkyWater 130 nm CMOS

**İlker Taş** — ORCID [0009-0008-5265-3720](https://orcid.org/0009-0008-5265-3720) · ITLabsAI Open Source Hardware Initiative

*Revision `v8b-tapeout` (SkyWater SKY130, Apache-2.0) · December 23, 2026 · DOI: [10.5281/zenodo.25557778](https://doi.org/10.5281/zenodo.25557778) · All-Versions DOI: [10.5281/zenodo.25557777](https://doi.org/10.5281/zenodo.25557777) · Repository: [github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled](https://github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled) · Every reported metric is tied directly to tracked CSV datasets (`docs/paper/data/`) and open-source EDA flows (`Yosys`, `OpenROAD`, `KLayout`, `OSS CVC`, `Icarus Verilog`).*

> **Abstract** — Open-source embedded DRAM demonstrations in the SkyWater 130 nm CMOS (SKY130) process have thus far been restricted to fixed single-macro test chips, leaving multi-macro capacity scaling, inter-tile clock distribution, high-voltage supply routing, and multi-tile physical sign-off largely unexplored in open EDA toolchains. This paper introduces **OpenHBM3-Tiled**, a parameterizable multi-tile HBM3-protocol 1T1C embedded DRAM architecture (`NTILES × 16 KB net / 18 KB raw`) that scales cleanly across `2×` (`32 KB` net), `4×` (`64 KB`), `8×` (`128 KB`), and `20×` (`320 KB`) capacities—and geometrically up to `96×` (`1.50 MB` net) inside a full `32 × 26 mm` SKY130 stepper reticle—while preserving an identical **136-pad ESD ring** (zero additional external pads) and fixed `RL = 18 / WL = 6` protocol latency. Three hardware co-design mechanisms resolve the physical bottlenecks of multi-macro tiling: (1) a **Face-to-Face Mirror-Spine** floorplan (`Tile 0 = MX`, `440 µm` central digital spine, `Tile 1 = R0`) that cuts total placement wirelength (HPWL) by **41.3%** (`6.49 m → 3.81 m`); (2) a **Self-Phase-Locking Parallel-Root Clock Architecture (`T18`)** that eliminates `19.79 ns` serial clock-tree stacking (`−57.4%` `dclk` delay) and guarantees PVT-invariant `CK → WCK` alignment across `2×..20×` using only two symmetric `clkinv_4` inverters; and (3) **Single-Tile `REFab` Refresh Serialization (`T6`)** that bounds peak refresh current to `1×` regardless of tile count. All four verified capacities (`2×, 4×, 8×, 20×`) pass a 5-suite RTL regression (`0` errors, `0` floorplan overlaps). A complete `2× Tile (32 KB net / 36 KB raw)` chip (`4.48 × 5.76 mm = 25.80 mm²`, `752,723` instances including fillers, `400 Mb/s/pin` DDR over 80 data/DBI/ECC lanes) completes full RTL-to-GDSII sign-off: **Transistor-Level Block LVS `MATCH`** (`752,723` cells, `60,424` nets, `0` shorts/opens), **Top-Level 136/136-Pad Chip LVS `MATCH`**, **`0` detailed-route DRC**, **`0` antenna nets**, **`0` 5 nm off-grid shapes**, **`0` zero-area shapes**, **`12/12` positive `CK → WCK` edges** (`+0.361..+3.275 ns`), **`32/32` dual-tile bank timing and `1,160/1,160` macro control-pin slew PASS**, **`0` wire electromigration violations** across `1,214,371` segments, and **3-corner (`SS/TT/FF`) post-route SDF `cvc64` gate-level simulation** (`3,200/3,200` pin bits exact match, `0/0/0` real internal `$setuphold` violations). Finally, an empirical taxonomy of **28 multi-tile integration defects (`T1–T26`)** documents critical open-EDA blind spots caught only by independent cross-tool verification, while all remaining OCV residuals and foundry MPW precheck gates are itemized transparently.

**Index Terms** — HBM3 protocol, multi-tile 1T1C eDRAM, SkyWater SKY130, Mirror-Spine floorplan, parallel-root clocking, open-source EDA, OpenROAD, KLayout LVS/DRC, OSS CVC SDF verification, physical sign-off taxonomy.

> **Key Results at a Glance (`2× Tile` Assembled GDSII + `2×..96×` Scaling)**  
> - **Capacity & Area Efficiency:** `16 KB` net (`18 KB` raw w/ SECDED ECC) per tile; `1×` (`36.1%` array) → `2×` (`41.9%`, signed-off GDSII) → `20×` (`62.7%`, RTL/FP PASS) → `96×` (`1.50 MB` net, `70.0%` fill in full `32 × 26 mm` SKY130 reticle).  
> - **Co-Design Gains (`2×`):** Mirror-Spine cuts wirelength by **41.3%** (`6.49 → 3.81 m`); Parallel-Root Clocking cuts `dclk` delay by **57.4%** (`19.79 → 8.43 ns`) with `12/12` positive `CK → WCK` edges.  
> - **Physical & Dynamic Proof (`v8b_tapeout`):** Transistor-level Block LVS **`MATCH`**, `136/136` Chip LVS **`MATCH`**, `0` DRT-DRC, `0` antenna, `0` wire EM, `32/32` banks PASS, `3/3`-corner SDF `cvc64` GLS (`3,200/3,200` bits, `0/0/0` real `$setuphold`).

---

## I. Introduction

### A. Why Single-Macro Open-Source DRAM Is Not Enough

Open-source silicon design on the SkyWater 130 nm CMOS process (SKY130) [4]—powered by open compilers such as OpenRAM [1], digital RTL-to-GDSII flows such as OpenROAD [2], [7] and OpenLane [3], [6], and open verification suites [16]–[18]—has lowered the barrier to real academic tape-outs. Recently, `OpenHBM3-SKY130` (`die35-final`) [5] demonstrated that a full-custom 1T1C embedded DRAM test chip (`16 KB` net / `18 KB` raw, `14.96 mm²`, 136 pads) implementing the JEDEC HBM3 protocol [12] can be closed end-to-end with open-source tools.

However, a single `16 KB` net macro occupies only **`36.1%`** (`5.41 mm²`) of the `14.96 mm²` die—the remaining **`63.9%`** is fixed pad-ring, PHY, and controller overhead. Scaling beyond one macro to multi-tile capacities (`32 KB → 320 KB` verified, up to `1.50 MB` net at reticle scale) exposes three physical failure modes that never appear in single-macro designs:

1. **Macro-Obstacle Congestion:** Stacking identical `R0`-oriented macros forces `1,152` differential data lines (`DL/DLB`) and `580` control signals per extra tile to detour `> 5 mm` around neighboring macro blockages, stalling global routing and causing severe slew failures.
2. **Serial Clock-Tree Stacking & PVT Phase Slip:** Driving the divided core clock (`dclk = WCK/4`) from a leaf of the `WCK` clock tree stacks two 9-level H-trees in series (`19.79 ns` insertion delay at SS), collapsing cross-domain timing and inducing PVT-dependent `90°` divider phase slips on reset release.
3. **Inter-Tile High-Voltage Supply Seams:** Full-custom 1T1C DRAM bit cells [8], [11] built in a standard logic CMOS process rely on BEOL MiM capacitors [9] and negative wordline bias (`VNWL = −0.5 V`) [10], requiring four dedicated analog rails (`VPP, VNWL, VBLP, VPL`) routed across multiple macros without colliding with internal macro metal or standard-cell routing.

### B. Contributions and Comparison with Prior Work

**OpenHBM3-Tiled** solves these three multi-tile bottlenecks while keeping the external interface completely unchanged:
1. **Zero-Extra-Pad Modular RTL (`2× / 4× / 8× / 20×`):** One parameterized SystemVerilog design sharing the exact 136-pad ESD ring, 80-lane `400 Mb/s/pin` LVSTL/SST DDR PHY [14], [15], 8-byte DBI-DC, SECDED `(72,64)` ECC, and `RL = 18 / WL = 6` latency (`4/4` capacities pass 5-suite RTL with `0` errors and `0` floorplan overlaps).
2. **Mirror-Spine Floorplan (`T12`) & Parallel-Root Clocking (`T18`):** Cuts placement HPWL by **41.3%** (`6.49 → 3.81 m`) and `dclk` delay by **57.4%** (`19.79 → 8.43 ns`), achieving `12/12` positive `CK → WCK` edges (`+0.361..+3.275 ns`) using only two symmetric `clkinv_4` inverters.
3. **Full `2× Tile` Physical Sign-Off (`v8b_tapeout`):** Complete `25.80 mm²` GDSII verified through transistor-level Block LVS (`MATCH`), 136-pad Chip LVS (`MATCH`), dual-tile 32-bank macro timing (`PASS`), `0`-violation wire EM, and 3-corner SDF `cvc64` GLS (`3,200/3,200` bits, `0/0/0` real `$setuphold`).
4. **28-Defect Empirical Multi-Tile Taxonomy (`T1–T26`):** Documents hidden cross-tool blind spots alongside an automated OpenDB/GDS red-team auditor (`scripts/die/silicon_redteam_audit.py`).

| Feature | OpenRAM [1] | Morishita [9] (JSSC '05) | Park [13] (JSSC '23) | OpenHBM3 `die35` [5] | **OpenHBM3-Tiled (This Work)** |
|---|---|---|---|---|---|
| **Memory Type & Node** | 6T SRAM (Open PDKs) | 1T1C eDRAM (130 nm) | Commercial HBM3 (1α DRAM) | 1T1C eDRAM (SKY130) | **Modular Multi-Tile 1T1C (SKY130)** |
| **Net / Raw Capacity** | Macro compiler | `16 Mb` (proprietary) | `192 Gb` 12-Hi TSV stack | Fixed `16 / 18 KB` (`1×`) | **`32 / 36 KB` (`2×` GDS) · `320 KB` (`20×` RTL) · `1.50 MB` (`96×` Reticle)** |
| **Interface & Signaling** | Parallel SRAM | On-chip macro bus | 1024-b HBM3 (`6.4 Gb/s`) | 80-lane LVSTL/SST (`400 Mb/s`) | **Unchanged 136-Pad / 80-Lane LVSTL/SST (`400 Mb/s`, `0` extra pads)** |
| **Array Area Share** | Macro only | `~65%` macro | Proprietary DRAM process | `36.1%` (`14.96 mm²`) | **`41.9%` (`2×`) → `62.7%` (`20×`) → `70.0%` (`96×` Reticle)** |
| **Toolchain & License** | Open-source | Proprietary | Proprietary | Open-source (Apache-2.0) | **100% Open-Source EDA (`Yosys/OpenROAD/KLayout/CVC`, Apache-2.0)** |

*Table I. Positioning of OpenHBM3-Tiled relative to open-source memory compilers, proprietary 130 nm eDRAM, commercial HBM3, and the single-tile `die35` baseline.*

### C. Explicit Scope and Scientific Honesty

- **Not yet fabricated in silicon:** All data originate from post-route extracted parasitics (`SPEF`/`SDF`), foundry SKY130 Liberty/BSIM4 models, KLayout polygon DRC/LVS decks, and IEEE-1364 timing simulation (`cvc64`).
- **Logic-process 1T1C test macro:** SKY130 is a standard 130 nm logic CMOS process without deep-trench DRAM cells; each `16 KB` net (`18 KB` raw) macro uses a full-custom BEOL MiM capacitor (`28.51 fF`) + 5 V thick-oxide nFET (`nfet_g5v0d10v5`) with negative wordline bias (`VNWL = −0.5 V`) [10].
- **Transparent residuals:** Remaining `v8b_tapeout` ±10% OCV STA residuals, 6 legacy `VPL` `m3.3ab` markers, and foundry MPW precheck gates (Magic DRC [18], CMP density, seal ring) are itemized explicitly in Section VI.

---

## II. Modular Multi-Tile Architecture & Clocking Co-Design

Fig. 1 shows the complete system hierarchy of `OpenHBM3-Tiled`, and Table II summarizes the core clocks, voltage rails, and architectural terms used throughout this paper.

![Figure 1](paper/figures/fig1_tiled_arch.png)

*Fig. 1. Modular multi-tile OpenHBM3-Tiled architecture: fixed 136-pad LVSTL/SST PHY, `T18` self-phase-locking parallel-root clocking, shared central-spine digital core, and modular `16 KB net / 18 KB raw` 1T1C tile array (`2×..20×` verified, `96×` reticle ceiling).*

| Term / Rail | Value / Meaning | Architectural Role in `OpenHBM3-Tiled` |
|---|---|---|
| **Tile Capacity** | `16 KB` net / `18 KB` raw | `16 banks × 16 rows × 576b` (`512b` user payload + `64b` SECDED ECC per row) |
| **`WCK` / `CK` / `dclk`** | `200 MHz` / `50 MHz` / `50 MHz` | `WCK` clocks 80-lane `400 Mb/s` DDR I/O; `CK` clocks CA; `dclk = WCK/4` clocks core FSM |
| **`MX` vs. `R0` Tiles** | Mirrored vs. upright macro | Flipping `Tile 0` vertically (`MX`) places `Tile 0` & `Tile 1` pins face-to-face on the `440 µm` spine |
| **Digital / I/O Rails** | `VDD = 1.8 V`, `VDDQ = 0.40 V`, `VSS = 0 V` | Core standard cells (`VDD`) and low-swing `40 Ω` LVSTL/SST transceivers (`VDDQ`) [14], [15] |
| **1T1C Array Rails** | `VPP = 3.3 V`, `VNWL = −0.5 V`, `VBLP/VPL = 0.9 V` | Boosted wordline (`VPP`), subthreshold-leakage suppression (`VNWL` [10]), bitline/plate precharge |

*Table II. Quick-reference glossary of capacity units, clock domains, tile orientations, and supply rails.*

### A. Zero-Extra-Pad Address & Bank-to-Tile Mapping (`T1–T6`, `T9`)

To scale capacity without adding a single external pad, the tile selector (`TB = clog2(NTILES)` bits) is folded into the unused upper row-address bits (`act_row[13:4]`) decoded during HBM3 `ACT` commands [12]:

- **Per-Bank Tile Tracking (`T2`, `T4`):** During `ACT`, the target tile index is stored in 16 independent bank-tile registers (`bank_tile_q[0..15]`, generated per bank to avoid a Yosys unpacked-array async-reset tie-off bug, `T2`). Subsequent `WR`, `RD`, and `PRE` commands automatically route to whichever tile holds that bank's open row.
- **Exact-Pipeline Cross-Tile Reads (`T3`, `T4`):** Cycle `E0` decodes a read command; `E1` latches the owning tile (`rd_tile_q <= bank_tile_q[rd_bank]`); `E2` selects the 576-bit read word from the packed tile bus (`tile_rd_flat`) with width-safe bounds checking (`{1'b0, rd_tile_q} < NTILES`, fixing non-power-of-two truncation at `NTILES = 20`, `T3`). Back-to-back cross-tile reads keep exact `RL = 18` latency with zero bubbles.
- **Regional Enable Preservation (`T1`) & Refresh Serialization (`T6`):** Each tile's four regional read/write enables are gated individually (`T1`) to avoid high-fanout collapse, while `REFab` activates **only one tile per command** (`ref_row[4+TB-1:4] == t`, `T6`), keeping peak `VPP/VDD` refresh current invariant at `1×` across all capacities.

### B. Self-Phase-Locking Parallel-Root Clocking (`T17`, `T18`)

In early `2×` physical builds (`v4`), driving the `÷4` divider (`u_dclk`) from a leaf of the `WCK` clock tree stacked two 9-level H-trees in series (`19.79 ns` `dclk` delay at SS, `-5.83 ns` setup failure, `T17`). Moving the divider to an early pre-CTS root eliminated serial stacking, but releasing its async reset from a `WCK` CTS leaf (`7.23 ns` delay) created a `-3.09 ns` removal violation and risked a **`90°` PVT-dependent phase slip** between SS and FF silicon (`T18`).

Our `T18` parallel-root architecture resolves both hazards permanently by splitting clocking into two decoupled domains:
1. **Co-Located Pre-CTS Root (`u_wctl_pre` + `u_dclk`):** Both the `CK → WCK` edge sampler and the `÷4` divider sit within `40 µm` of the `WCK` receiver on a tiny `0.15 ns` pre-CTS net (`0.00 ns` skew, `+9.5 ns` reset-release margin). Because the sampler sees `CK` and `WCK` before any CTS insertion delay, the `CK` delay element (`hbm3_ck_dly`) shrinks to just **two symmetric `clkinv_4` inverters**, yielding PVT-invariant `CK → WCK` centering independent of `NTILES`.
2. **Toggle-Locked CTS Phase Generator (`u_wph`):** Inside the `WCK` CTS domain, a local synchronizer tracks a single toggle flop driven by the post-CTS `dclk` leaf (`t_dclk_q → t_w1 → t_w2`), locking all DDR framing/serialization strobes (`ph_q`, `capd_q`, `loadd_q`, `sy_q`) cycle-accurately to the local `dclk` edge with zero timing paths crossing from pre-CTS into CTS.

---

## III. Face-to-Face Mirror-Spine Floorplan & Maximum Silicon Packing

Fig. 2 displays the real KLayout GDSII layout of the assembled `2× Tile (32 KB net / 36 KB raw)` chip (`4.48 × 5.76 mm = 25.80 mm²`), with every callout aligned to exact DEF micrometer coordinates.

![Figure 2](paper/figures/fig2_die_2tile_gds.png)

*Fig. 2. Assembled `2× Tile (32 KB net / 36 KB raw)` SkyWater SKY130 GDSII layout (`v8b_tapeout`, `4.48 × 5.76 mm = 25.80 mm²`, `752,723` instances, CMP fill hidden for clarity). Flipping `Tile 0 (MX)` places both macros' data/control pins directly across the `440 µm` central digital mirror spine.*

When two `3.31 × 1.63 mm` macros share the same `R0` orientation, `Tile 1`'s `1,732` pins must wrap around `Tile 0`, inflating placement HPWL to `6.49 m` and stalling global routing (`T12`). Mirroring `Tile 0` vertically (`MX`) across a **`440 µm` Central Mirror Spine** places all `2,304` differential data lines and both tile sequencers directly face-to-face, cutting HPWL by **41.3%** (`6.49 → 3.81 m`) while `T18` cuts `dclk` delay by **57.4%** (`19.79 → 8.43 ns`) [Fig. 3(b)].

![Figure 3](paper/figures/fig3_mirror_spine_scaling.png)

*Fig. 3. (a) Verified area efficiency and capacity density scaling (`1× → 20×`) under a constant 136-pad ring, plus the full SKY130 reticle ceiling (`96× = 1.50 MB` net); (b) measured `2×` co-design gains from Mirror-Spine (`T12`, `−41.3%` HPWL) and Parallel-Root Clocking (`T18`, `−57.4%` `dclk` delay).*

### Silicon Area Fill & Maximum Reticle Packing Capacity (`16 KB → 1.50 MB Net`)

In the single-tile `die35` baseline (`4.40 × 3.40 mm = 14.96 mm²` [5]), one `5.41 mm²` macro stores **`16 KB` net** (`18 KB` raw) and fills only **`36.1%`** of the silicon—the remaining **`63.9%`** is fixed perimeter overhead. Because `open_hbm3_dram_core_tiled.sv` reads tile addresses from the 10 unused upper row bits (`act_row[13:4]`, supporting up to `2¹⁰ = 1,024` tiles = `16 MB` net with zero extra pads), the true capacity limit on SKY130 is purely the lithography reticle area (Table III):

- **Verified Multi-Tile Range (`2× → 20×`):** Array fill rises monotonically from `36.1%` (`1×`) to **`41.9%`** (`2×`, `32 KB` net; `46.2%` at `23.41 mm²` when tightening the conservative south routing channel from `650 µm` to `428 µm`), **`57.6%`** (`8×`, `128 KB` net, fits cleanly in a standard `10 × 10 mm` MPW die), and **`62.7%`** (`20×`, `320 KB` net, `2.09 KB/mm²` raw).
- **Large-Die & Full SKY130 Reticle Ceiling (`45× → 96×`):** Using the exact `floorplan_tiled.py` tile pitch (`3.6725 × 1.9204 mm` including `360 µm` X- and `288 µm` Y-spines), a `20 × 20 mm` die fits `5 × 9 = 45` tiles (**`720 KB` net / `810 KB` raw**, `67.5%` array fill), and a full SkyWater 130 nm stepper reticle (`32 × 26 mm = 832 mm²`) fits **`8 × 12 = 96` tiles = `1,536 KB` (`1.50 MB` net / `1.69 MB` raw)** in `30.21 × 24.53 mm` (`741.0 mm²`, **`70.0%` array fill**, `2.33 KB/mm²` raw), approaching the `76.7%` asymptotic pitch ceiling. Physically closing `>20×` reticle-scale builds will require pipelined hierarchical read-mux trees every 4–8 tiles and additional perimeter or area-array `VDD/VSS` power bumps (since 4 perimeter `VDD` pads already reach `6.12%` static IR drop at `2×`).

| Configuration | Tile Grid | Raw / Net Capacity | External Pads | Die Dimensions (`mm`) | Die Area (`mm²`) | 1T1C Array Area (`mm²`) | Raw Density (`KB/mm²`) | Verification Status |
|---|---|---:|---:|---|---:|---:|---:|---|
| `1×` (`die35` ref [5]) | `1 × 1` | `18 / 16 KB` | `136` | `4.40 × 3.40` | `14.96` | `5.41` (`36.1%`) | `1.20` | Full GDSII Sign-Off (Ref) |
| **`2×` (`v8b_tapeout`)** | **`1 × 2`** | **`36 / 32 KB`** | **`136`** | **`4.48 × 5.76`** | **`25.80`** | **`10.81` (`41.9%`)** | **`1.40`** | **RTL + Full GDSII + Block/Chip LVS + 3-Corner SDF GLS** |
| `4×` (`NTILES=4`) | `2 × 2` | `72 / 64 KB` | `136` | `8.18 × 5.34` | `43.68` | `21.63` (`49.5%`) | `1.65` | 5-Suite RTL PASS (`18/18`, `0` err) + `0`-Overlap FP |
| `8×` (`10×10` MPW fit) | `2 × 4` | `144 / 128 KB` | `136` | `8.18 × 9.18` | `75.09` | `43.26` (`57.6%`) | `1.92` | 5-Suite RTL PASS (`30/30`, `0` err) + `0`-Overlap FP |
| `20×` (`NTILES=20`) | `4 × 5` | `360 / 320 KB` | `136` | `15.54 × 11.10` | `172.49` | `108.14` (`62.7%`) | `2.09` | 5-Suite RTL PASS (`66/66`, `0` err) + `0`-Overlap FP |
| `45×` (`20×20` die fit) | `5 × 9` | `810 / 720 KB` | `136*` | `19.19 × 18.77` | `360.20` | `243.32` (`67.5%`) | `2.25` | Geometric Packing Projection (`floorplan_tiled.py`) |
| `96×` (SKY130 Reticle) | `8 × 12` | `1728 / 1536 KB` | `136*` | `30.21 × 24.53` | `741.05` | `519.08` (`70.0%`) | `2.33` | Max `32×26 mm` Litho Reticle Projection (`1.50 MB` net) |

*Table III. Modular scaling and maximum silicon-packing capacity of OpenHBM3-Tiled in SkyWater 130 nm CMOS (`docs/paper/data/tiled_scaling.csv`). `*`At `45×–96×` reticle scale, protocol signal pads stay fixed (`136`) while extra power bumps/pads and pipelined read muxing are needed for IR/timing closure.*

---

## IV. Multi-Corner Timing, Dual-Tile Macro Pins, 80-Lane Eyes & SDF GLS

### A. `12/12 CK → WCK` Margins & Post-Route SPEF ECO Closure

All post-route STA runs use real extracted RC parasitics (`dram_die_2tile.spef`, `60,419` nets, `602,175` coupling capacitors) at `200 MHz` (`WCK = 5.0 ns`, `400 Mb/s/pin` DDR) with conservative **`±10%` on-chip variation (OCV) derating** (`-late 1.1 / -early 0.9`) plus `0.10 ns` setup / `0.05 ns` hold uncertainty.

Fig. 4(a) confirms all **12/12 `CK → WCK` edges** remain positive across SS/TT/FF (`+0.361 ns` to `+3.275 ns`), validating PVT tracking of the `T18` 2-inverter delay. Fig. 4(b) tracks post-route SPEF ECO convergence (`v7 → v8 → v8b`): FF OCV hold endpoints drop from `142` (`v7`) to `25` (`v8b`), SS max-slew pins drop to `2` (`1.70 ns` vs. `1.50 ns`) after `v8b` driver upsizing resolves the transient `v8` hold-buffer load (`42`), and antenna violations drop to **`0`**.

![Figure 4](paper/figures/fig4_timing_ckwck_sta.png)

*Fig. 4. (a) All 12/12 `CK → WCK` phase-sampler slacks across SS/TT/FF on `v8b_tapeout` (`+0.361..+3.275 ns`); (b) post-route SPEF ECO progression (`v7 → v8 → v8b`) closing FF OCV hold (`142 → 25`), antenna (`1 → 0`), Block LVS `MATCH`, and `0/0/0` real internal `cvc64` `$setuphold`.*

### B. Dual-Tile (`Tile 0` & `Tile 1`) 32-Bank Macro Sequence & Slew Verification

Because both `Tile 0 (MX)` and `Tile 1 (R0)` face the central spine, internal 1T1C ordering (`EQ → WL → SAE → CSL → GSAE`) must hold across **all 32 banks** (`16 × 2 tiles`) under worst-case SS SPEF parasitics. Fig. 5 verifies wide, uniform margins on both macros:
- **Tile 0 (`MX`):** `open ≥ 4.199 ns`, `sense ≥ 4.827 ns`, `latch ≥ 9.515 ns`, `close ≥ 20.021 ns`; worst slew **`0.817 ns`** (`0/580` pins `> 1.50 ns`).
- **Tile 1 (`R0`):** `open ≥ 4.696 ns`, `sense ≥ 5.104 ns`, `latch ≥ 9.752 ns`, `close ≥ 20.300 ns`; worst slew **`0.550 ns`** (`0/580` pins `> 1.50 ns`).

![Figure 5](paper/figures/fig5_dual_tile_macro_pins.png)

*Fig. 5. Dual-tile (`Tile 0` & `Tile 1`, 32 banks) post-route SS SPEF macro verification on `v8b_tapeout`: (a) row open, sense, and latch margins across all 16 banks per tile (`ORDER_CHECK PASS`); (b) worst transition slew across all `1,160` macro control pins (`SLEW_CHECK PASS`, well below `1.50 ns`).*

### C. 80-Lane Per-Bit DDR Windows & 3-Corner SDF `cvc64` GLS

Fig. 6 plots per-bit DDR write and read timing windows across all 80 lanes (`DQ[63:0]`, `DBI[7:0]`, `ECC[7:0]`) against the `2.50 ns` UI (`400 Mb/s/pin`). Every lane stays **`≥ 1.54 ns`** on write (`SS: 1.96–2.19`, `TT: 1.84–2.04`, `FF: 1.54–1.80 ns`) and **`≥ 1.70 ns`** on read into a `2 pF` load (`SS: 1.84–2.22`, `TT: 1.82–2.05`, `FF: 1.70–1.85 ns`).

![Figure 6](paper/figures/fig6_io_80lane_eyes.png)

*Fig. 6. Per-bit DDR write (a) and read (b) timing windows across all 80 I/O lanes (`DQ[63:0]`, `DBI[7:0]`, `ECC[7:0]`) from post-route `v8b_tapeout` SPEF extraction across SS/TT/FF (`docs/paper/data/io_80lane_v8b.csv`).*

Independent full-protocol gate-level verification (`cvc64_protocol_2tile.py`) runs `ACT / WR / RD / PRE / cross-tile aliasing / interleaved dual-tile open banks / REFab retention` on the routed `61,902`-cell post-route netlist with `30.8 MB` cell + `INTERCONNECT` SDF per corner. Across **SS, TT, and FF**:
- `locked_o = 1`, `dclk_x = 0`, `dq_x = 0`, `macro_err = 0`, and **`rd_matched = 40/40 UIs` (`3,200/3,200` pin bits exact match)**.
- Exact netlist-graph traversal from `g_dq[0..79].u_rx/Q` through buffers to the `160` DDR capture flops confirms **`0 / 0 / 0` real internal `$setuphold` violations** post-reset (`389/389`, `86/86`, and `62/62` logged events are strictly benign `DQ` receiver self-loopback during `READ` bursts).

---

## V. Power Integrity (IR/EM), Sign-Off Scorecard & Defect Taxonomy (`T1–T26`)

### A. Pad-Sourced Power Integrity & Full Physical Verification

Table IV consolidates the complete `v8b_tapeout` sign-off scorecard, and Fig. 7(a) details pad-sourced PDNSim IR drop and wire electromigration (`std_cell_power = 163 mW`, `82 × 5 mA` worst-case SST drive, real pad sources, `bump_fallback = false`). Across **`1,214,371` routed supply wire segments**, wire EM achieves **`0` violations** (`VDD 0.873×`, `VSS 0.481×`, `VDDQ 0.400×` of SKY130 90 °C DC limits). Static IR drop stays below `5%` on `VSS` (`3.64%`, `65.4 mV`) and `VDDQ` (`4.89%`, `19.5 mV`); on `VDD`, keeping the unchanged 136-pad ring limits core supply to `4` pads (`2.12%` die-average, `6.12%` / `110 mV` worst peak—still well above the `1.60 V` SS sign-off rail).

| Verification Gate | Result (`v8b_tapeout`) | Verified Evidence & Transparent Notes |
|---|---|---|
| **Assembled Chip GDSII** | **READY** | `4480 × 5760 µm` (`25.80 mm²`), `752,723` cells, `190.6 MB`, `0` DRT-DRC, `0` antenna nets |
| **Transistor-Level Block LVS (`sky130_lvs.sh`)** | **MATCH** | **`INFO : Congratulations! Netlists match.`** (`752,723` cells, `60,424` nets, `2×` DRAM + `102` PHY) |
| **Top-Level 136-Pad Chip LVS (`chip_lvs.py`)** | **MATCH** | **`136/136` pads `OK`, `0 opens`, `0 shorts`**, 7 isolated supply groups |
| **Red-Team Audit (`silicon_redteam_audit.py`)** | **PASS** | `0` floating inputs, **`0` unconnected macro pins**, `0` multi-driven/undriven/unrouted, **`0` 5 nm off-grid** |
| **Implant / Pad-Fill / MinArea / Zero-Area** | **PASS** | `IMPLANT_CLOSE: PASS`, `PAD_CHECK: PASS` (`136/136` openings, `0` macro fill), `2,006/2,006` minarea, `0` zero-area |
| **Macro Pin Tie-Off (`macro_tie_check.py`)** | **PASS** | `2` tiles, `3,464` signal pins, `0` tied to constants |
| **`12/12 CK → WCK` Edges (SS/TT/FF)** | **12/12 PASS** | `SS: +0.361..+3.275 ns`, `TT: +1.092..+2.680 ns`, `FF: +1.375..+2.465 ns` |
| **Dual-Tile `macro_pins` (32 Banks, SS SPEF)** | **2/2 PASS** | Tile 0: `ORDER PASS`, slew `≤ 0.817 ns`; Tile 1: `ORDER PASS`, slew `≤ 0.550 ns` (`1,160/1,160` pins `< 1.50 ns`) |
| **3-Corner Post-Route SDF `cvc64` GLS** | **3/3 PASS** | `SS/TT/FF`: `locked_o=1`, `dclk_x=0`, `dq_x=0`, `macro_err=0`, **`3,200/3,200` bits**, **`0/0/0` real `$setuphold`** |
| **PDNSim Static IR & Wire EM (TT)** | **0 WIRE EM** | `VSS 3.64%`, `VDDQ 4.89%`, `VDD 6.12%` peak (`2.12%` avg); `0/1,214,371` wire EM; `5` localized `via4` array EM residuals (`1.41–1.69×`) |
| **Full-Chip KLayout Block DRC (`v8` ref)** | **74 → 7** | `m3.1=0`, `via3.1a=0`, `via3.2=0`, `m1/m2/m4/m5/poly/diff/li/implant/ongrid=0`; `6` legacy `VPL` `m3.3ab` + `1` `m3.6` (fixed in `v8b`) |
| **Post-Route ±10% OCV STA (`200 MHz`)** | **RESIDUALS** | `SS`: `hold=0`, `2` slew (`1.70 ns`), `1` `max_cap`, `wck -0.616 ns` (`178 MHz` OCV / `200 MHz` nominal SDF clean); `TT`: `setup=0`, `11` hold (`-0.160 ns`); `FF`: `setup=0`, `25` hold (`-0.191 ns`) |

*Table IV. Comprehensive physical, electrical, timing, and simulation sign-off scorecard of `OpenHBM3-Tiled 2× (32 KB net / 36 KB raw)` (`v8b_tapeout`).*

### B. Empirical Multi-Tile Defect Taxonomy (`T1–T26`) and Cross-Tool Blind Spots

Across nine physical iterations (`v1–v9`), we cataloged **28 distinct multi-tile defects (`T1–T13, T13b, T14–T20, T20b, T21–T26`)** in `docs/HATALAR.md` [Fig. 7(b)]. Three headline escapes illustrate why single-tool open-source sign-off is never sufficient for multi-macro mixed-signal chips:

1. **Inter-Tile `met3` Short Inside Macro (`T21` — Caught by KLayout Chip LVS [17]):** OpenDB `special_shorts` inspected only `SWire ↔ SWire` overlaps and reported `0` shorts, missing `VNWL ↔ VPP` and `VBLP ↔ VDD` shorts inside the macro outline. True polygon extraction caught both immediately, motivating our permanent `met5` + West-channel `met4` PDN (`0/0/0/0/0/0` DRC).
2. **Escaped-Bracket Macro Power ITerm Disconnect (`T22` — Caught by Red-Team Audit):** Verilog `generate` instances carry escaped brackets (`u_core.g_tile\[0\].u_macro`), causing Tcl `add_global_connection -inst_pattern` to silently skip all `8` custom macro power ITerms (`VPP, VNWL, VBLP, VPL`) in OpenDB/CDL even though physical GDS wiring existed. Direct OpenDB `it.connect(net)` attachment permanently closed this escape.
3. **`0.50 µm` Macro East-Edge LEF `OBS` Overhang (`T26` — Caught ONLY by Transistor-Level Block LVS):** `dram_macro_16x16x576.gds.gz` extends `68` `met1` shapes (including `DSEL`) to `x = 3229.800 µm`, while the macro LEF `OBS` ended at `3229.300 µm`. On `v8_tapeout`, one top-level signal wire grazed this `0.50 µm` strip—passing OpenROAD DRC (`0`), Chip LVS (`136/136`), and 3-corner SDF GLS (`3/3`)—and was caught **exclusively by transistor-level Block LVS** (`v8b_tapeout` cleared the strip and passed `MATCH`). Expanding LEF `OBS` to `3229.800 µm` eliminates the hazard permanently.

![Figure 7](paper/figures/fig7_ir_em_taxonomy.png)

*Fig. 7. (a) Pad-sourced PDNSim static IR drop (`VDD`, `VSS`, `VDDQ`) and `0`-violation wire EM across `1.21M` metal segments; (b) empirical distribution of 28 multi-tile integration defects (`T1–T26`) grouped by root cause and catching gate.*

---

## VI. Limitations, Tape-Out Readiness, and Reproducibility

**What is proven today:** `OpenHBM3-Tiled` is 100% synthesizable into standard SkyWater SKY130 HD cells using Yosys [16], verified across `2× / 4× / 8× / 20×` RTL and zero-overlap floorplans, and physically closed on `2× Tile (32 KB net / 36 KB raw)` through transistor-level Block LVS (`MATCH`), `136/136` Chip LVS (`MATCH`), `0` antenna, `0` DRT-DRC, `0` off-grid, `0` zero-area, and 3-corner post-route SDF `cvc64` GLS (`3,200/3,200` bits).

**Two final gates before foundry MPW submission:**
1. **Clean Rebuild with All Permanent Fixes (`T20b + T21 + T22 + T23 + T26`):** All five permanent fixes are committed in the repository scripts. One clean rebuild simultaneously eliminates the legacy `6` `m3.3ab` `VPL` markers and closes the remaining `25` FF / `11` TT ±10% OCV hold endpoints (`-0.191 / -0.160 ns`) to zero.
2. **Official Foundry MPW Precheck:** SkyWater/Efabless official Magic DRC [18], full-chip sliding-window CMP density, seal-ring integration, and Calibre sign-off checks.

**Archival & Indexing:** Archived on Zenodo (indexed in OpenAIRE) under Version DOI [`10.5281/zenodo.25557778`](https://doi.org/10.5281/zenodo.25557778) (`v1.0.0`) and Concept DOI [`10.5281/zenodo.25557777`](https://doi.org/10.5281/zenodo.25557777) (always resolves to the latest version). Source code and CSVs: [`github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled`](https://github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled).

**Quick-Start Reproducibility (`Apache-2.0`):**
```bash
bash scripts/run_tiled_verify.sh                   # 4-capacity (2x/4x/8x/20x) RTL suite
python3 scripts/die/floorplan_tiled.py --ntiles 20 # Zero-overlap floorplan planner
python3 scripts/paper/figures_tiled.py plot        # Rebuild all 7 figures from CSVs
python3 scripts/die/silicon_redteam_audit.py       # Independent OpenDB/GDS red-team audit
```

---

## References

1. M. R. Guthaus, J. E. Stine, S. Ataei, B. Chen, B. Wu, and M. Sarwar, "OpenRAM: An open-source memory compiler," in *Proc. IEEE/ACM Int. Conf. Computer-Aided Design (ICCAD)*, Nov. 2016, pp. 1–6. DOI: [10.1145/2966986.2980098](https://doi.org/10.1145/2966986.2980098).
2. T. Ajayi et al., "Toward an open-source digital flow: First learnings from the OpenROAD project," in *Proc. 56th ACM/IEEE Design Automation Conf. (DAC)*, Jun. 2019, pp. 1–4. DOI: [10.1145/3316781.3326334](https://doi.org/10.1145/3316781.3326334).
3. M. Shalan and T. Edwards, "Building OpenLANE: A 130nm OpenROAD-based tapeout-proven flow," in *Proc. IEEE/ACM Int. Conf. Computer-Aided Design (ICCAD)*, Nov. 2020, pp. 1–6. DOI: [10.1145/3400302.3415735](https://doi.org/10.1145/3400302.3415735).
4. T. Ansell and M. Saligane, "The missing pieces of open design enablement: A recent history of Google efforts," in *Proc. IEEE/ACM Int. Conf. Computer-Aided Design (ICCAD)*, Nov. 2020, pp. 1–8. DOI: [10.1145/3400302.3415736](https://doi.org/10.1145/3400302.3415736).
5. İ. Taş, "OpenHBM3-SKY130 (`die35-final`): An Open-Source HBM3-Protocol 1T1C DRAM Test Chip in 130 nm CMOS," ITLabsAI Open Source Hardware Initiative, 2026 (predecessor private archive; reused SKY130 macro/PHY views are released publicly in [OpenHBM3-SKY130-Tiled](https://github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled)).
6. M. Gaber, M. Shalan, and T. Edwards, "OpenLane 2: Making the most popular open source ASIC flow modular," *IEEE Solid-State Circuits Mag.*, vol. 16, no. 2, pp. 20–29, Spring 2024. DOI: [10.1109/MSSC.2024.3381097](https://doi.org/10.1109/MSSC.2024.3381097).
7. A. B. Kahng, "Open-source EDA: If we build it, who will come?" *IEEE Design & Test*, vol. 38, no. 2, pp. 91–94, Apr. 2021. DOI: [10.1109/MDAT.2020.3046738](https://doi.org/10.1109/MDAT.2020.3046738).
8. R. H. Dennard, "Field-effect transistor memory," U.S. Patent 3,387,286, Jun. 4, 1968.
9. F. Morishita et al., "A 312-MHz 16-Mb random-cycle embedded DRAM macro with a power-down data retention mode for mobile applications," *IEEE J. Solid-State Circuits*, vol. 40, no. 1, pp. 204–212, Jan. 2005. DOI: [10.1109/JSSC.2004.837986](https://doi.org/10.1109/JSSC.2004.837986).
10. H. Tanaka et al., "A precise on-chip voltage generator for a gigascale DRAM with a negative word-line scheme," *IEEE J. Solid-State Circuits*, vol. 34, no. 8, pp. 1084–1090, Aug. 1999. DOI: [10.1109/4.777106](https://doi.org/10.1109/4.777106).
11. B. Keeth, R. J. Baker, B. Johnson, and F. Lin, *DRAM Circuit Design: Fundamental and High-Speed Topics*, 2nd ed. Piscataway, NJ, USA: IEEE Press / Wiley-Interscience, 2008, ISBN 978-0-470-18475-2.
12. JEDEC Solid State Technology Association, *High Bandwidth Memory DRAM (HBM3)*, JEDEC Standard JESD238, Jan. 2022.
13. M.-J. Park et al., "A 192-Gb 12-high 896-GB/s HBM3 DRAM with a TSV auto-calibration scheme and machine-learning-based layout optimization," *IEEE J. Solid-State Circuits*, vol. 58, no. 1, pp. 256–269, Jan. 2023. DOI: [10.1109/JSSC.2022.3193354](https://doi.org/10.1109/JSSC.2022.3193354).
14. JEDEC Solid State Technology Association, *Low Power Double Data Rate 4 (LPDDR4)*, JEDEC Standard JESD209-4, Aug. 2014.
15. M. A. Kossel et al., "A T-coil-enhanced 8.5 Gb/s high-swing SST transmitter in 65 nm bulk CMOS with <−16 dB return loss over 10 GHz bandwidth," *IEEE J. Solid-State Circuits*, vol. 43, no. 12, pp. 2905–2920, Dec. 2008. DOI: [10.1109/JSSC.2008.2006230](https://doi.org/10.1109/JSSC.2008.2006230).
16. C. Wolf, "Yosys Open SYnthesis Suite," 2013–2026. [Online]. Available: [https://yosyshq.net/yosys/](https://yosyshq.net/yosys/).
17. M. Köfferlein, "KLayout: High-performance layout viewer, editor, and DRC/LVS engine," 2006–2026. [Online]. Available: [https://www.klayout.de/](https://www.klayout.de/).
18. J. K. Ousterhout, G. T. Hamachi, R. N. Mayo, W. S. Scott, and G. S. Taylor, "Magic: A VLSI layout system," in *Proc. 21st ACM/IEEE Design Automation Conf. (DAC)*, Jun. 1984, pp. 152–159. DOI: [10.1109/DAC.1984.1585789](https://doi.org/10.1109/DAC.1984.1585789).
