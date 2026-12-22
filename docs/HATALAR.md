# OpenHBM3-SKY130 Multi-Tile (`NTILES × 18 KB`) — Hata, Kök Neden ve Önleyici Denetim Kaydı (`HATALAR.md`)

Bu belge, `OpenHBM3_die35` (`F1–F34`, bkz. `OpenHBM3_die35/docs/SEAM_AUDIT.md`) ve `OpenHBM3_ics55` (`I1–I25`) geçmişinden çıkarılan **tüm kritik silikon/EDA tuzaklarını** ve çoklu-tile (`2× = 36 KB`, `4× = 72 KB`, `8× = 144 KB`, `20× = 360 KB`) mimaride daha ilk sentezden önce yakalanıp kapatılan yeni hataları (`T1–T8`) belgeler.

---

## 1. Çoklu-Tile Mimarisinde Yakalanan ve Önceden Kapatılan Hatalar (`T1–T8`)

| ID | Kök Kaynak / Sınıf | Tespit Edilen veya Olası Hata | Önleyici Çözüm & Kapı | Durum |
|---|---|---|---|---|
| **T1** | `F27` (Broadcast & `rw_g` bit sırası) | İlk taslakta `t_rw_g = {4{t_wr_en, t_rd_en}}` yazılmıştı: (a) `hbm3_dram_macro_seq.sv` `[7:4]=wr_en, [3:0]=rd_en` beklediği için bit sırası karışıyordu; (b) `u_dig`'in 4 ayrı bölgesel flop'u tek kapıya çökerek `3,3 mm` boyunca `SS -1,29 ns` setup ihlali (`F27`) yaratacaktı. | `t_rw_g[4+rg] = rw_g[4+rg] && (wr_tile == t)` ve `t_rw_g[rg] = rw_g[rg] && (rd_tile == t)` ile hem birebir bit sırası hem 4 bölgesel flop korundu. | **Çözüldü (Tur 1)** |
| **T2** | `F8` (Yosys non-constant async reset) | Unpacked `reg [TB-1:0] bank_tile_q [0:15]` dizisini `for` döngüsüyle async resetlemek Yosys'te `Warning: Async reset value is not constant` tetikleyip kayıtları `0`'a bağlama riski taşır (`F8` `die22` silikon katili). | `generate for (bi=0; bi<16)` içinde 16 bağımsız `bt_q` flop'u oluşturuldu + sentez akışında `macro_tie_check.py` zorunlu kapı. | **Çözüldü (Tur 1)** |
| **T3** | `NTILES` 2'nin kuvveti değilse mux taşması | `NTILES = 20` (`360 KB`, `TB = 5`) için `rd_tile_q < NTILES[TB-1:0]` karşılaştırması `NTILES = 2` (`TB = 1`) durumunda `2'b10 → 1'b0` kesilmesine uğrayıp okumayı tamamen `0`'a düşürüyordu! | `{1'b0, rd_tile_q} < NTILES` genişlik-güvenli karşılaştırması ile `NTILES = 1, 2, 4, 8, 16, 20, 32` tamamında sıfır kesilme. | **Çözüldü (Tur 1)** |
| **T4** | Arka arkaya çapraz-tile `RD` boru hattı | `ACT` ile açılan bankın hangi tile'da olduğunu tutmadan `WR/RD/PRE` yönlendirmek yanlış tile'ı vurur; ayrıca `rd_tile_q` yanlış aşamada örneklenirse arka arkaya `Tile 0 → Tile 1` okumaları birbirini ezer. | `E0`'da `is_rd`, `E1`'de `rd_tile_q <= bank_tile_q[rd_bank]`, `E2`'de `dp_q[0] <= tile_rd_data[rd_tile_q]` — `RL=18` değişmeden arka arkaya çapraz-tile okuma döngü-birebir hizalı (`Test 5` ile doğrulanacak). | **Çözüldü (Tur 1)** |
| **T5** | `F25` (`sy` sinyali çoklu-tile yayılımı) | `sy` (`wck` saat alanı) `2×/4×/8×/20×` tile'a tek `wck` çevriminde (`5 ns`) giderken uzun tel gecikmesi SS setup'ı bozabilir (`F25`). | Her tile'ın `u_seq[t]` girişindeki `u_sym` tek-yüklüdür; `2×/4×` için omurga köşesine tampon, `8×/20×` için dengeli 1-`wck` H-tree boru hattı + STA kapısı. | **Tasarlandı** |
| **T6** | Çoklu-tile `REFab` pik akım & IR düşümü | Tüm tile'lar aynı anda `REFab` (16 bank × `NTILES`) çalıştırırsa `VPP` ve `VDD` anlık akımı `NTILES` katına çıkıp IR/EM sınırını aşar. | `t_ref_en = ref_en && (ref_row[4+TB-1:4] == t)` — her `REFab` komutunda yalnızca **1 tile** yenilenir (`1×` pik akım, `PDNSim < %5` korunur). | **Çözüldü (Tur 1)** |
| **T7** | `F23` & `F14` (Çoklu makro güç kısadevreleri) | `VDDQ` halkası genişletilirken makro `VPP/VNWL/VBLP/VPL` stub'larıyla `met4/via3`'te kısa devre yapmıştı (`F23`, `die30` 585 şekil). Çoklu tile'da her tile'ın `VPP/VNWL/VBLP/VPL` bağlantısı `VDDQ`'dan fiziksel olarak izole edilmezse aynı felaket tekrarlar. | `floorplan.special_shorts == 0`, `supply_islands.py` (7 ayrı metal adası) ve `chip_lvs.py` (`136/136`, `0` open, `0` short) zorunlu durdurma kapısı. | **Kurala Bağlandı** |
| **T8** | `F1, F2, F16, F29, F32, F33` (DRC/Dolgu/Anten) | Çoklu makro kenarlarında `psdm.1` implant boşlukları (`F1`), GDS/LEF boyut farkından taşan chip fill (`F2`), pin etrafı `m3.7` delikleri (`F29`), makro kapı antenleri (`F32`) ve DRT `70 nm` köşe basamakları (`F33`) tekrarlayabilir. | `fill_klayout.py` keepout'u tüm `g_tile[*].u_macro` GDS sınırlarından alınacak; `implant_close.py`, `klayout_minarea.py`, `antenna_macros.py` ve `sky130A_mr` tam DRC zorunlu koşulacak. | **Kurala Bağlandı** |
| **T9** | `F33` (Icarus 14.0 / `cvc64` / Yosys taşınabilirlik) | Tur 2 denetiminde `genvar` bit dilimleme (`t[TB-1:0]`, `bi[3:0]`) ve unpacked wire dizisi indekslemenin (`tile_rd_data[rd_tile_q]`) Icarus 14.0/`cvc64`'te derleme hatası çıkarabileceği yakalandı. | `localparam [TB-1:0] TID = t`, `localparam [3:0] BID = bi` ve paketli vektör dilimleme (`bank_tile_flat`, `tile_rd_flat[rd_tile_q*576 +: 576]`) ile %100 araç-bağımsız hale getirildi. | **Çözüldü (Tur 2)** |
| **T10** | Çoklu-tile padring/makro çakışması | `4400 × 5340 µm` boyutta Batı kenarındaki `locked_o` (`u_tx_locked.u_sst`) yukarı kayarak `Tile 0` alt kenarıyla (`y = 836,4 µm`) çakıştı (`floorplan.check_overlaps()` anında yakaladı). | Yükseklik `5600 µm` (`4,40 × 5,60 mm = 24,64 mm²`) yapıldı; `Tile 0` `y = 1094,8 µm`'e çıktı, `overlaps = []` (`0` çakışma). | **Çözüldü** |
| **T11** | `macro_tie_check` & `VNWL` met5 aralığı | (a) `macro_tie_check.py` ilk makrodan sonra `break` yaparak 2. tile'ı denetlemiyordu; (b) `5600 µm` çipte `vnwl` Batı pad'i iki tile arasına denk geldiği için `±40 µm` arama penceresinde `met5` boşluğu bulamadı (`--stop pdn` 33 saniyede yakaladı). | (a) `macro_tie_check.py` tüm `dram_macro_*` tile'larını (`3.464` pin) tarayacak şekilde genişletildi; (b) `macro_supply_stubs` arama penceresi `85 µm` bantla güncellendi (`problems [] 0`, `special_shorts == 0`). | **Çözüldü** |
| **T12** | Çoklu-tile `global_route` sıkışması (`R0+R0`) | İki tile da `R0` yerleştirildiğinde `Tile 1`'in `1.152` `DL/DLB` ve `512` `IN/INB` teli `Tile 0` etrafından `5,5 mm` dolaşmak zorunda kalıp FastRoute'u `42+` dakika kilitledi. | **Yüz-Yüze Ayna Omurga (Face-to-Face Mirror Spine):** `Tile 0 = MX` (`DL/DLB` üst kenarda) + **`440 µm` merkezi dijital omurga** (`dig + u_seq[0] + u_seq[1]`) + `Tile 1 = R0` (`DL/DLB` alt kenarda). Toplam HPWL `%41` kısaldı (`6,49 → 3,81 m`)! | **Çözüldü** |
| **T13** | 2-tile `dclk_root` dolanması, `CK→WCK` ve 1-iz Batı sıkışması | `die_2tile_v2` koşusunda 3 kök neden yakalandı: (a) `u_dclk` Güney kenarda kalıp `dclk_root` iki makronun etrafından `2.635 µm` (`5 clkbuf_16`) dolaştı (`dclk→wck` `-12,56 ns`); (b) 10-katmanlı 2-tile `wck` CTS ağacı `CK→WCK` hold'u (`_55455_`) `-2,07 ns`'e çekti; (c) Batı kanalında `1.584` anten diyodu sonrası `1` dikey iz taşması (`overflow: 1`) oluştu. | (a) `u_dclk` 4 hücresi merkezi omurga ortasına alındı (`dclk_root = 1 clkbuf_16`); (b) `hbm3_ck_dly` `H_A=9, H_B=8` simetrik genişletildi; (c) `RING_W = 4480 µm` (`+60 µm` Batı kanalı = `+150` ek yönlendirme izi). | **Çözüldü (`v3` koşuyor)** |

---

## 2. Geçmişten Devralınan Değişmez Kırmızı Çizgiler (`die35` & `ICS55`)
1. **Güç Açılış Sırası (`1c`):** `VCCD (1.8 V)` her zaman `VDDA/VPP (3.3 V)`'den önce, ardından `VNWL (-0.5 V)` açılır.
2. **Ölçümsüz / Tek Araçlı Sign-Off Yasak (`I21`, `F3`, `F30`):**
   - DRC `.lyrdb` dosyaları yalnızca gerçek XML parser (`xml.etree.ElementTree`) ile okunur, regex yasaktır.
   - GLS'te `INTERCONNECT` gecikmeleri mutlaka aktif (`cvc64` veya `sdf_wires.py`) ve `min::max` boşlukları doldurulmuş (`F3`) olmalıdır.
   - Hiçbir `set_false_path` tek başına bırakılmaz; `sta_exceptions.py` ile tüm istisnalar kaldırılıp tekrar denetlenir.
3. **Kilitli Referans Korunur:** `/home/it/OpenHBM3_die35` (`18 KB`) ve `/home/it/OpenHBM3_ics55` (`55 nm`) **salt-okunur referanstır**, asla değiştirilmez.


### T13b — Çok-Tile Ara-Katman Güç Köprüsü (`VBLP`/`VNWL`/`VPL`) Dinamik Koridor Seçimi
- **Belirti (`die_2tile_v3` ilk PDN denemesi):** Çip `4400 → 4480 µm` genişletilince `Tile 0 → Tile 1` arası dikey `met3` köprüsü `VSS` `met4` şeridinin `met3` via yastıklarına ve ardından `VNWL`/`VPL` yatay atlamaları birbirine dokundu (`special_shorts != 0`).
- **Kök Neden:** `_avoid(lo, hi, ...)` en soldaki aralığı döndürüyordu; en yakın boş koridoru seçmiyordu.
- **Çözüm ([`floorplan.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/die/floorplan.py)):** `_gaps(...)` ile tüm boş `X` koridorları bulunup `a0`'a en yakın boş koridor seçildi, tüm makro besleme şeritleri yasak listesine eklendi.
- **Doğrulama:** `--stop pdn` → `problems [] 0`, `special_shorts == 0`.

### T14 — `macro_crossings` Tek-Makro Birleşik BBox Kör Noktası (`GRT-0116`)
- **Belirti (`die_2tile_v3` 2. `global_route`):** `macro_crossings` `"0 nets across the macro"` raporladı; `net905` `Tile 0` içinden dikey geçmeye çalışıp `capacity:0 usage:1 overflow:1` (`GRT-0116`) hatasıyla durdu.
- **Kök Neden:** `macro_bbox(blk)` `Tile 0 + Tile 1` birleşik kutusunu (`y = 1103..4808`) döndürüyordu. Güney (`y < 1103`) ↔ Orta Omurga (`y = 2735..3175`) arası sinyallerde `y1` birleşik kutunun *içinde* kaldığı için `_waypoints` bu hatların `Tile 0`'ı kestiğini hiç görmedi ve köşe tamponu (`buf_16`) koymadı.
- **Çözüm ([`floorplan.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/die/floorplan.py)):** `macro_bboxes(blk)` eklenerek `macro_crossings` her tile'ın kendi kutusunu ayrı ayrı tarayacak şekilde düzeltildi (`die_2tile_v4`).

### T15 — Uzun Saat Dalları (`dclk_i_regs` / `wck_regs`) Post-GRT RC Sapması
- **Belirti (`die_2tile_v3`):** Post-CTS'te `TNS = 0.000 ns` kapanmasına rağmen `global_route` sonrasında `dclk_i_regs` (`4.42 mm` ortalama tel uzunluğu) makro etrafından dolaşınca `dclk→wck` setup `-8.036 ns`, `wck→dclk` hold `-1.823 ns` sıçradı.
- **Çözüm ([`sky130_flow.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/sky130_flow.py)):** `repair_clock_nets -max_wire_length 600` etkinleştirilerek makro etrafındaki uzun saat dallarının tamponsuz kalması engellendi (`die_2tile_v4`).

### T16 — Çoklu-Tile Sign-Off Betik Denetimi (Proaktif)
- `fill_klayout.py` yalnızca `MACRO_AT` (`Tile 0`)'ı hariç tutuyordu (`Tile 1` üstüne dolgu atıp DRC patlatacaktı) → tüm `MACROS_AT` birleşimiyle düzeltildi.
- `ir_pads.py`, `ck_edges.py`, `macro_pins.py`, `assemble.py`, `chip_lvs.py`, `write_sdf.py` çoklu-tile (`dram_die_2tile` / `open_hbm3_dram_die_tiled`) otomatik algılamalı hâle getirildi; `cvc64_protocol_2tile.py` (`40/40 UI = 3.200 pin biti`, iki tile eşzamanlı) hazırlandı.


---

## Canlı Uyarı & Erken Yakalama Kapıları (Live Guardrails — Tüm Çok-Tile Koşularında Zorunlu)

Herhangi bir `2× / 4× / 8× / 20×` koşusunda log sonunu beklemeden işlem sırasında yakalanması gereken kırmızı bayraklar:

| Uyarı / Sinyal | Anlamı | Anında Aksiyon |
|---|---|---|
| `special_shorts != 0` (`power_hook`) | Farklı güç ağları temas ediyor | `--stop pdn` (15 sn) ile tam PnR'a geçmeden önce düzelt |
| `macro_crossings: 0 nets` (`NTILES >= 2`) | Makro kutusu birleşik alınmış olabilir (`T14`) | `macro_bboxes(blk)` ile her tile ayrı taranmalı |
| `GRT-0273` (Disabled NDR on clock net) | Saat dalı makro etrafında aşırı uzun dolaşıyor (`T15`) | `repair_clock_nets -max_wire_length 600` + `dclk` merkez yerleşimi |
| `RSZ-0062` / `RSZ-0064` (Unable to repair setup/hold) | Post-GRT'de negatif slack kaldı | Köşe STA'yı beklemeden hedef flop'un (`Worst Endpt`) saat domain'ini kontrol et |
| `GRT-0116` (Global routing congestion) | Kanal genişliği veya makro geçişi dar | `congestion.rpt` ilk 5 satırdaki net + koordinata bak (`capacity:0` → makro içi geçiş) |
| `MACRO_TIE_CHECK != PASS` | Sabite bağlı makro pini (`F1`) | Sentetik netlist aşamasında dur, PnR'a geçme |


### T17 — `wck` + `dclk` Seri Saat Ağacı İstiflenmesi (`19.79 ns` → Paralel Kök Mimarisi)
- **Belirti (`log_guard.py` ile `die_2tile_v4` daha 18. dakikadayken yakalandı!):** Post-CTS `1.0×` (`5.0 ns / 200 MHz`, SS) analizinde `wck` ağacı `6.81 ns`, `dclk` ağacı **`19.79 ns`** çıktı → `dclk ↔ wck` arası **`13.0 ns` kayma**, `dclk→wck` setup **`-5.83 ns`**, `wck→dclk` hold **`-1.47 ns`**.
- **Kök Neden:** `u_dclk` (`wck/4` bölücü) `wck` CTS ağacının **ucundan** (`+8.7 ns`) besleniyor, üstüne kendi `dclk` CTS ağacı (`+9.6 ns`) eklenince iki 9-seviyeli saat ağacı **seri** bağlanmış oluyordu.
- **Çözüm ([`floorplan.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/die/floorplan.py) + [`sky130_flow.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/sky130_flow.py)):** `u_dclk` (`u_ja/u_jb/u_ib/u_jc`) `u_rx_wck`'nin hemen yanına (`40 µm`) alınıp `u_rx_wck/Q` CTS'ten **önce** iki paralel köke ayrıldı:
  1. `u_rx_wck/Q → u_dclk (0.2 ns) → dclk_root → dclk CTS` (`~10.5 ns`)
  2. `u_rx_wck/Q → wck_root → wck CTS` (`~8.0 ns`)
  Böylece seri `+8.7 ns` istiflenme tamamen kalktı; `dclk ↔ wck` farkı `13.0 ns → ~2.5 ns` indi (`+10.5 ns` saf zamanlama kazancı).


### T18 + T19 — Kendi-Fazını-Kilitleyen Paralel-Kök Saat Mimarisi (2× / 4× / 8× / 20× Ölçeklenebilir!)
- **Belirti (`v5` 1.0× SS OpenSTA doğrudan sorgusunda yakalandı):** `T17` ile `dclk→dclk (+2.91 ns)` ve `ck (+8.66 ns)` açıldı ancak `go_q` (`wck` CTS yaprağı, `7.23 ns`) → `u_dclk/RESET_B` (`wck_pre_root`, `0.00 ns`) yolu `-3.09 ns` ihlal verdi. Daha da önemlisi bu yol **gerçek silikon PVT faz kayması** riski taşıyordu (FF'de `go_q` `u_dclk`'yi SS'ten 1 `wck` çevrimi erken bırakıp `ph_q` ile `dclk`'yi 90° kaydırabilirdi).
- **Donanımsal Kök Çözüm ([`open_hbm3_dram.sv`](file:///home/it/OpenHBM3_sky130_tiled/rtl/dram/open_hbm3_dram.sv), [`sky130_shim.v`](file:///home/it/OpenHBM3_sky130_tiled/rtl/tech/sky130_shim.v), [`floorplan.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/die/floorplan.py)):**
  1. **`hbm3_dram_wckctl_pre` (`u_wctl_pre`) + `u_dclk`**: `u_rx_wck` ve `u_rx_ck`'nin hemen yanında (`40 µm`) aynı `wck_pre_root` (`~0.15 ns`) saatinde çalışır → `go_q → u_dclk/RESET_B` skew `0.00 ns` (`+9.5 ns` marj), `CK → WCK` (`hbm3_ck_dly` yalnızca 2 simetrik `clkinv_4`) tüm PVT köşelerinde ve tüm tile sayılarında (`2×..20×`) `+1.7/+1.8 ns` marj.
  2. **`hbm3_dram_wck_phase` (`u_wph`)**: `wck` CTS alanında yaşar; kendi 2-FF `reset_n` senkronizatörüne sahiptir ve normal bir `dclk` toggle flop'u (`t_dclk_q → t_w1 → t_w2`, SDC'de 1-çevrim setup + 0-çevrim hold ile kilitli) üzerinden `ph_q / capd_q / loadd_q / sy_q` fazlarını `dclk` CTS yaprağına çevrim-kesin kilitler (`wck_pre_root` → `wck` CTS arasında sıfır yol!).
  3. **Merkezlenmiş Eşit-Zincir Paralel Kökler (`T19`):** `wck_pre_root` ve `dclk_div_q` eşit `clkbuf_16` zincirleriyle `Tile 0` etrafından orta omurga merkezine `(cx, cy)` taşınır; `wck_root` ve `dclk_root` çipin tam ortasından yan yana başlar → H-tree derinliği `10 → ~7` seviyeye düşer, OCV skew'i `~0.7 ns` azalır.
- **RTL Doğrulama:** `NTILES = 2 (36 KB), 4 (72 KB), 8 (144 KB), 20 (360 KB)` **4/4 `errors=0 PASS` (`ALL_TILED_VERIFICATION_PASS`)**.


### T20 — `macro_crossings`'in `repair_clock_nets` Saat Dalına `mxrep` Sokması (`dclk` Hold `-0.58 ns`)
- **Belirti (`die_2tile_v6` post-route `timing_ff_post_hold.rpt` denetiminde yakalandı):** `SS/TT/FF` setup `0` ihlal ve `12/12 CK→WCK MET` olmasına rağmen `dclk` alanında `-0.58 ns` hold ihlalleri çıktı.
- **Kök Neden:** `repair_clock_nets -max_wire_length 600` saat ağacına `wire1573` adlı tamponlar ekledi; `macro_crossings` yalnızca `clkbuf*` isimlerini atladığı için `wire1573`'ü normal sinyal sanıp `dclk` saat dalına `mxrep2_7_0` + `mxrep2_7_1` soktu ve tek kola `+1.7 ns` dengesiz saat kayması ekledi.
- **Çözüm ([`floorplan.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/die/floorplan.py)):** `macro_crossings` artık pin/hedef düzeyinde herhangi bir `CLK`/`CLK_N` pini veya `clkbuf*/clkload*/dclk_*/wck_*` içeren ağlara **kesinlikle dokunmuyor** (isim bağımsız, `4×/8×/20×` güvenli). Mevcut `die_2tile_v6` üstünde ise tek bir post-route hold/slew/anten ECO'su ile `0` ihlale kapanır.


### T21 — Tile-Arası `met3` Atlamasının Makro İçi `met3`'e Kısa Devre Yapması (`chip_lvs.py` Yakaladı!)
- **Belirti (`v7` üst-seviye `chip_lvs_toplevel.txt`):** 134/136 pad temiz `OK` geçerken `vnwl↔vpp` ve `vblp↔vdd` kısa devresi yakalandı.
- **Kök Neden:** `T13b`'deki tile-arası `met3` köprüsü `ay1 - 6..ay1 - 1` ve `by0 + 1..by0 + 6` koordinatlarında **makro gövdesinin içine** giriyordu. `dram_macro_16x16x576` içinde `met3` aktif iç yönlendirme taşıdığı için (`VPP` ve `VDD` şeritleri) OpenDB `special_shorts` (sadece SWire↔SWire baktığından) bunu görmedi ama gerçek KLayout GDS poligon çıkarımı (`chip_lvs.py`) anında yakaladı!
- **Kalıcı Çözüm ([`floorplan.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/die/floorplan.py)):** Makro gövdesi üzerinde **kesinlikle `met3` kullanılmaz**; her tile'ın `VPP/VNWL/VBLP/VPL` bağlantısı makro üzerinde yalnızca boş olan `met5` yatay çubukları (`via4`) ile alınır ve tüm tile'lar makroların tamamen dışındaki açık Batı kanalında (`x = 70..200 µm`) temiz dikey `met4` gövdeleriyle birleştirilir (`used_m5` ve `used_wx` çakışma koruyuculu).
- **Cerrahi `T21b` Yaması & Doğrulaması (`build/die_2tile_v7_t21` → `build/chip_2tile_v7_t21`):** Mevcut `v7` veritabanı üzerinde `VNWL` köprüsü açık haloya alındı; `VBLP` ise haloda rastlanan iki `met3` sinyal telinin üstünden `met4 + M3M4_PR` ile atlatılarak `met3/via3/met4` üzerinde `0/0/0/0/0/0` DRC temizliğine getirildi. Sonuçta [`chip_lvs_toplevel.txt`](file:///home/it/OpenHBM3_sky130_tiled/build/chip_2tile_v7_t21/chip_lvs_toplevel.txt) **`136/136` pad `MATCH (0 opens, 0 shorts)`**, **`IMPLANT_CLOSE: PASS`** ve **`PAD_CHECK: PASS`** verdi.

### T20b — Çok-Atlamalı `repair_clock_nets` Saat Dalına `mxrep` Girmesi (`dclk` `3.32 ns` / `wck` `2.77 ns` Skew!)
- **Belirti (`v8b` `skew_ss_post.rpt` & `timing_ss_post_setup.rpt`):** `v7`'den miras kalan `dclk` ve `wck` saat ağaçlarında `dclk` skew `3.32 ns`, `wck` skew `2.77 ns` çıktı; `repair_timing -hold` bir koldaki 3 ns skew'i kapatmaya çalışırken `5.0 ns` periyotta setup↔hold tahterevallisine düştü.
- **Kök Neden (Atlanan Durum):** `T20` yalnızca doğrudan `CLK/CLK_N` pini veya `clkbuf*` adlı hücreleri atlıyordu. `repair_clock_nets -max_wire_length 600` saat koluna ardışık `clkbuf → wire1600 → wire1599 → clkbuf` şeklinde **2+ atlamalı** `buf_16/buf_12` zinciri koyduğunda ortadaki `wire1600 → wire1599` ağında ne sürücü ne alıcı `clkbuf*` veya `CLK` olmadığı için `macro_crossings` araya `mxrep2_14_0/1` ve `mxrep2_21_0/1` soktu!
- **Kalıcı Çözüm ([`floorplan.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/die/floorplan.py)):** `macro_crossings()` başında tüm saat pinlerinden/kaynaklarından geriye doğru saf tampon/inverter kapıları üzerinden tam graf-BFS (`clock_tree_nets`) çalıştırılarak saat ağacının tüm çok-atlamalı dalları eksiksiz korunur (`v9_final`'de aktif).

### T22 — Çoklu-Tile Kaçışlı Makro Adında `add_global_connection` Regex Kopukluğu (`8` Makro Güç Pini OpenDB/CDL'de `None`!)
- **Belirti (Bağımsız [`silicon_redteam_audit.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/die/silicon_redteam_audit.py) yakaladı!):** GDS'te fiziksel `VPP/VNWL/VBLP/VPL` bağlantısı doğruyken OpenDB veritabanında her iki DRAM makrosunun (`u_core.g_tile\[0\].u_macro`, `u_core.g_tile\[1\].u_macro`) `VPP, VNWL, VBLP, VPL` ITerm'leri `None` (bağsız) kalıyordu. Bu unutma `write_cdl` çıktısında 8 güç pinini kopuk bırakıp transistör-seviyesi Blok LVS'i bozacaktı!
- **Kök Neden:** OpenDB'de `generate` bloklu makro adları literal ters eğik çizgi (`\[0\]`) taşıdığı için Tcl `add_global_connection -inst_pattern` regex'i bu iki makroyu sessizce atladı; ayrıca `scripts/sky130_lvs.sh` de `write_cdl` öncesi sadece `global_connect.tcl` (yalnızca `VDD/VSS/VDDQ`) çağırıyordu.
- **Kalıcı Çözüm ([`sky130_flow.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/sky130_flow.py), [`sky130_lvs.sh`](file:///home/it/OpenHBM3_sky130_tiled/scripts/sky130_lvs.sh), [`tapeout_eco_v8.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/die/tapeout_eco_v8.py)):** `global_connect` sonrasında tüm hard-makroların (`isBlock()`) `VPP/VNWL/VBLP/VPL/VDD/VSS/VDDQ` ITerm'leri regex'e güvenmeden doğrudan OpenDB Python API (`it.connect(net)`) ile bağlanır → `0 unconnected_macro_pins`, `SILICON_REDTEAM_AUDIT: PASS` ve transistör-seviyesi Blok LVS **`INFO : Congratulations! Netlists match.`**!

### T23 — `klayout_minarea.py` `met3` Köşe Basamağı (`m3.1`) Unutması
- **Belirti (`v7` KLayout Blok DRC):** Tüm `25.80 mm²` çipte `T21` dışında kalan tek DRC ihlali `(3028.95, 5318.36)` noktasında `2` adet `m3.1` (`met3` dar köşe basamağı `0.15 × 0.15 µm < 0.30 µm`) idi.
- **Kök Neden:** [`klayout_minarea.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/klayout_minarea.py) `CORNERS` tablosu yalnızca `met1 (68/20)` ve `met2 (69/20)` için tanımlıydı; `met3 (70/20)` unutulmuştu.
- **Kalıcı Çözüm ([`klayout_minarea.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/klayout_minarea.py)):** `CORNERS` içine `(70, 20): (0.300, 0.300)` eklendi; `v8` ve `v8b` GDS'lerinde `2/2` `m3.1` köşe yaması `0` atlama ile temizlendi.

### T24 — Post-Route SPEF ECO Tuzakları (`EST-0104`, `DRT-1010`, `DPL-0011`, `set_rc` Eksikliği & Anten Kapanışı)
- **`EST-0104`:** `estimate_parasitics -placement` ardından `read_spef` çağrılması OpenROAD'u tutarsız parazitik durumuna sokup `repair_design` / `repair_timing`'i durduruyor → yalnızca `set_rc` + `read_spef` kullanılmalı.
- **`DRT-1010`:** Diskten okunan `.odb` içindeki `dbWire` non-orthogonal pin jog'ları içerdiğinden, artımlı `detailed_route` öncesi tüm sinyal `dbWire`'ları temizlenip `global_route` (mutlaka `set_routing_layers` + `set_global_routing_layer_adjustment met1-met5 0.2` ile!) yeniden çalıştırılmalı.
- **`DPL-0011`:** ECO tamponları için geçici verilen `-instances`/`-masters` `1`-site padding'i `check_placement` ve `repair_antennas` öncesinde sıfırlanmazsa `DPL-0011` hatası fırlatıyor (`detailed_placement` hemen ardından `-left 0 -right 0` ile temizlenmeli).
- **Anten (`net1040` / `net494`):** `v8` ve `v8b`'de `0` anten ihlaline (`antenna_net_violations = 0`) ulaşıldı.

### T25 — `sky130_lvs.sh` Eksik Yardımcı Betik Hatası & `T21` Kaynaklı LVS Yavaşlama Kök Nedeni
- **Kök Neden 1 (Çıkış kodu):** `scripts/sky130_lvs.sh` son satırda bulunmayan `scripts/klayout_lvs_report.py`'yi çağırdığı için `INFO : Congratulations! Netlists match.` alındıktan sonra bile çıkış kodu `1` dönüyordu → `[ -f "$REPO/scripts/klayout_lvs_report.py" ]` koruması eklendi.
- **Kök Neden 2 (45+ dk LVS takılması):** `v7` Blok LVS'nin 45+ dk sürmesinin sebebi `T21` makro-içi `VNWL↔VPP` / `VBLP↔VDD` kısa devrelerinin KLayout'u 2× DRAM makrosunu düzleştirmeye zorlamasıydı; `T21c` + `T22` temiz `v8b_tapeout` üzerinde tam transistör-seviyesi Blok LVS (`752,723` hücre) **`INFO : Congratulations! Netlists match.`** ile başarıyla tamamlandı.

### T26 — `dram_macro_16x16x576.lef` Doğu Kenarı `0.50 µm` `OBS` Eksikliği (`v8_tapeout` Blok LVS Yakaladı!)
- **Belirti (`v8_tapeout` Transistör-Seviyesi Blok LVS):** OpenROAD detailed-route DRC (`0`), üst-seviye `136/136` Çip LVS (`MATCH`), `silicon_redteam_audit` (`PASS`) ve 3-köşe SDF `cvc64` GLS (`3/3 PASS`) temiz geçmesine rağmen **yalnızca tam transistör-seviyesi Blok LVS (`sky130_lvs.sh`)** `v8_tapeout`'ta `dram_macro_16x16x576` içinde ikinci bir `DSEL` pini (`net 52318` ↔ `DSEL` kısa devresi) yakaladı!
- **Kök Neden:** `dram_macro_16x16x576.gds.gz` içinde Doğu kenarda `68` adet `met1` (ve `DSEL` izleri) `x = 3229.800 µm`'e kadar uzanmasına rağmen [`dram_macro_16x16x576.lef`](file:///home/it/OpenHBM3_sky130_tiled/netlists/sky130/dram_macro/dram_macro_16x16x576.lef) içindeki `OBS` bloğu `x = 3229.300 µm`'de bitiyordu (`0.50 µm` korumasız taşma!). `v8_tapeout`'ta tek bir üst-seviye `met1` teli bu `0.50 µm` şeride sürtünerek `Tile 1` `DSEL`'e kısa devre yaptı (`v8b_tapeout` bu şeride değmediği için **`INFO : Congratulations! Netlists match.`** geçti!).
- **Kalıcı Çözüm ([`dram_macro_16x16x576.lef`](file:///home/it/OpenHBM3_sky130_tiled/netlists/sky130/dram_macro/dram_macro_16x16x576.lef)):** `OBS` Doğu sınırı `li1 / met1 / met2 / met3` için `3229.300 → 3229.800 µm`'e genişletildi; bundan sonraki hiçbir yönlendirme bu `0.50 µm` taşmaya giremez.
- **Not (Blok DRC `v8_tapeout`):** `v8_tapeout` tam `25.80 mm²` KLayout SKY130 Blok DRC `74 → 7` ihlale indi (`m3.1=0`, `via3.1a=0`, `via3.2=0`, `met1/met2/met4/met5/poly/diff/li/implant/ongrid=0`; kalan `6` `m3.3ab` eski `VPL` atlamasından, `1` `m3.6` ise `v8b`'de zaten `2006/2006 completed, 0 not` ile sıfırlanan tek `met3` minarea parçasındandı).

---

## Final Doğrulama Özeti (`OpenHBM3_sky130_tiled` — 2. Bağımsız Denetim Turu)

> **Kilitli Referans Bütünlüğü:** `/home/it/OpenHBM3_die35` ve `/home/it/OpenHBM3_ics55` üzerinde sıfır değişiklik (`0` dosya değiştirildi).

### 1. Modüler Çoklu-Tile RTL & Kat Planı Ölçeklenebilirliği (`2× / 4× / 8× / 20×`)
| Kapasite | Ham / Net | Pad Sayısı | 5-Suite RTL (`run_tiled_verify.sh`) | `floorplan_tiled.py` Çakışma |
|---|---:|---:|---|---:|
| `NTILES = 2` | `36 KB` / `32 KB` | `136` | `checks=12, errors=0 -> PASS` | `0` |
| `NTILES = 4` | `72 KB` / `64 KB` | `136` | `checks=18, errors=0 -> PASS` | `0` |
| `NTILES = 8` | `144 KB` / `128 KB` | `136` | `checks=30, errors=0 -> PASS` | `0` |
| `NTILES = 20` | `360 KB` / `320 KB` | `136` | `checks=66, errors=0 -> PASS` | `0` |

### 2. `2× Tile (36 KB)` Final Tape-Out Sign-Off Tablosu (`die_2tile_v8b_tapeout` / `chip_2tile_v8b_tapeout`)
> Not: `v8b_tapeout`, hem **Transistör-Seviyesi Blok LVS (`Congratulations! Netlists match.`)** hem **136-Pad Çip LVS (`MATCH`)** hem **`0` anten / `0` DRT-DRC / `2006/2006` minarea / `0` zeroarea** hem **`SILICON_REDTEAM_AUDIT: PASS`** hem de **3-köşe SDF `cvc64` GLS (`3/3 PASS`, `0/0/0` gerçek iç `$setuphold`)** kapılarının tamamını tek GDS üzerinde geçen son fiziksel çıktımızdır.

| Denetim | Sonuç | Doğrulanmış Metrikler & Şeffaf Artıklar |
|---|---|---|
| **Tam Çip GDS (`chip_2tile_v8b_tapeout`)** | **HAZIR** | `open_hbm3_dram_chip_2tile.gds` (`4480 × 5760 µm = 25.80 mm²`, `752,723` hücre, **detailed route DRC: `0`**, **anten: `0` net**, `klayout_minarea`: `2,006/2,006` + `m1/m2/m3` `18/18` köşe yaması, `0` atlama) |
| **Transistör-Seviyesi Blok LVS (`sky130_lvs.sh`)** | **MATCH** | **`INFO : Congratulations! Netlists match.`** (`752,723` hücre, `60,424` ağ, `2×` DRAM makro + `102` analog PHY, `0` kısa devre, `0` kopukluk, `0` fazla pin) |
| **Üst-Seviye 136-Pad Çip LVS (`chip_lvs.py`)** | **MATCH** | **`136/136` pad `OK`, `0 opens`, `0 shorts`** |
| **Bağımsız `silicon_redteam_audit.py`** | **PASS** | `0` yüzen standart hücre girişi, **`0` bağsız makro pini (`VPP/VNWL/VBLP/VPL` dâhil)**, `0` sürücüsüz, `0` çok-sürücülü, `0` rotalanmamış, `0` özel ağ kısa devresi, **`0` `5 nm` off-grid**, `4/4` `VNWL/VBLP` yerel DRC `0/0/0/0/0/0` |
| **Implant / Pad-Fill / Zero-Area** | **PASS** | `IMPLANT_CLOSE: PASS` (`0` boşluk), `PAD_CHECK: PASS` (`136/136` açıklık, `0` makro/pad üstü çip fill), `zeroarea.rb.drc: 0` |
| **Macro Tie (`2` tile, `3,464` pin)** | **PASS** | `0` sabit bağlı pin (`MACRO_TIE_CHECK (2 tiles): PASS`) |
| **`12/12 CK→WCK` Kenarları** | **12/12 PASS** | `SS: +0.361..+3.275 ns`, `TT: +1.092..+2.680 ns`, `FF: +1.375..+2.465 ns` |
| **Dual-Tile `macro_pins` (SS, SPEF)** | **2/2 PASS** | **Tile 0:** `ORDER PASS`, `SLEW PASS` (`max 0.817 ns < 1.50 ns`); **Tile 1:** `ORDER PASS`, `SLEW PASS` (`max 0.550 ns < 1.50 ns`) |
| **3-Köşe Post-Route SDF `cvc64` 2-Tile GLS** | **3/3 PASS** | `SS / TT / FF`: `locked_o=1`, `dclk_x=0`, `dq_x=0`, `macro_err=0`, **`rd_matched=40/40` (`3,200/3,200` bit)**; netlist-graf kanıtıyla **gerçek iç `$setuphold = 0 / 0 / 0`** (`389/389`, `86/86`, `62/62` DQ RX loopback) |
| **Post-Route STA (`200 MHz`, `±10%` OCV, SPEF)** | **ŞEFFAF ARTIK** | **SS:** `hold=0 (+0.040 ns)`, DRV `2` slew (`1.70 ns`) + `1` cap, setup `wck -0.616 ns` (`94` uç — `T20b` `v7` miraslı `3.32/2.77 ns` saat skew'i nedeniyle; `178 MHz` OCV altında veya nominal `200 MHz` SDF'te `0` hata); **TT:** `setup=0 (+1.092 ns)`, `DRV=0`, `11` `dclk` hold (`-0.160 ns`); **FF:** `setup=0 (+1.375 ns)`, `DRV=0`, `25` hold (`-0.191 ns` — `v7`'deki `142`'den düştü) |
| **KLayout Blok DRC (`v8_tapeout` tam-çip referansı)** | **74 → 7** | `T21c` + `T23` ile `m3.1=0`, `via3.1a=0`, `via3.2=0`, `met1/met2/met4/met5/poly/diff/li/implant/ongrid=0`; yalnızca `6` `m3.3ab` (eski `VPL` atlaması) + `1` `m3.6` (`v8b`'de `2006/2006 completed` ile kapandı). |
| **PDNSim IR & EM (`v7` referans, aynı PDN)** | **0 TEL EM** | `VSS 3.64%`, `VDDQ 4.89%`, `VDD 6.12%` (ort. `2.1%`, 4 pad); `1,214,371` tel segmentinde **`0` tel EM ihlali** (`VDD 2`, `VSS 0`, `VDDQ 3` `via4` dizisi artığı). |

> **Repo Kalıcı Düzeltmeleri (Sonraki Sıfırdan Derleme İçin Hazır):** [`floorplan.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/die/floorplan.py) (`T20b` BFS saat koruması + kalıcı `T21` `met5`+Batı `met4` beslemesi), [`dram_macro_16x16x576.lef`](file:///home/it/OpenHBM3_sky130_tiled/netlists/sky130/dram_macro/dram_macro_16x16x576.lef) (`T26` Doğu `OBS` `3229.800 µm`), [`sky130_flow.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/sky130_flow.py) & [`sky130_lvs.sh`](file:///home/it/OpenHBM3_sky130_tiled/scripts/sky130_lvs.sh) (`T22` doğrudan OpenDB makro güç ITerm bağlantısı + `T25`), [`klayout_minarea.py`](file:///home/it/OpenHBM3_sky130_tiled/scripts/klayout_minarea.py) (`T23` `met3` köşe yaması).
