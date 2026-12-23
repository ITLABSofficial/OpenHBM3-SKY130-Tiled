# OpenHBM3-Tiled: SkyWater 130 nm CMOS Sürecinde Modüler Çoklu-Tile HBM3-Protokollü 1T1C DRAM Mimarisi

**İlker Taş** — ORCID [0009-0008-5265-3720](https://orcid.org/0009-0008-5265-3720) · ITLabsAI Açık Kaynak Donanım Girişimi

*Sürüm `v8b-tapeout` (SkyWater SKY130, Apache-2.0) · 23 Aralık 2026 · DOI: [10.5281/zenodo.25557778](https://doi.org/10.5281/zenodo.25557778) · Tüm Sürümler DOI: [10.5281/zenodo.25557777](https://doi.org/10.5281/zenodo.25557777) · Depo: [github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled](https://github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled) · Raporlanan her metrik takip edilen CSV veri setlerine (`docs/paper/data/`) ve tamamen açık kaynak EDA araç zincirine (`Yosys`, `OpenROAD`, `KLayout`, `OSS CVC`, `Icarus Verilog`) dayanmaktadır.*

> **Özet** — SkyWater 130 nm CMOS (SKY130) sürecindeki açık kaynak gömülü DRAM gösterimleri bugüne dek sabit tek-makrolu test çipleriyle sınırlı kalmış; çoklu-makro kapasite ölçeklemesi, tile-arası saat dağıtımı, yüksek-gerilim güç yönlendirmesi ve çoklu-tile fiziksel sign-off sorunları açık EDA akışlarında sistematik olarak ele alınmamıştır. Bu makale, **sabit 136 pad'li ESD halkasını** (sıfır ek dış pad) ve sabit `RL = 18 / WL = 6` protokol gecikmesini koruyarak `2×` (`32 KB` net), `4×` (`64 KB`), `8×` (`128 KB`) ve `20×` (`320 KB`) kapasitelerine—ve tam bir `32 × 26 mm` SKY130 stepper retikülü içinde geometrik olarak `96×` (`1,50 MB` net) düzeyine—ölçeklenebilen parametrik HBM3-protokollü 1T1C gömülü DRAM mimarisi **OpenHBM3-Tiled (`NTILES × 16 KB net / 18 KB ham`)** tasarımını sunmaktadır. Çoklu-makro döşemenin doğurduğu fiziksel darboğazlar üç ortak-tasarım mekanizmasıyla çözülmüştür: (1) yerleştirme yarı-çevre tel uzunluğunu (HPWL) **%41,3** (`6,49 m → 3,81 m`) azaltan **Yüz-Yüze Aynalı-Omurga (Face-to-Face Mirror-Spine)** kat planı (`Tile 0 = MX`, `440 µm` merkez dijital omurga, `Tile 1 = R0`); (2) `19,79 ns`'lik seri saat-ağacı istiflenmesini ortadan kaldıran (`dclk` gecikmesi `−%57,4`) ve yalnızca iki simetrik `clkinv_4` tersleyicisiyle `2×..20×` boyunca PVT-bağımsız `CK → WCK` faz hizalaması sağlayan **Kendi-Fazını-Kilitleyen Paralel-Kök Saat Mimarisi (`T18`)**; ve (3) tile sayısından bağımsız olarak tepe tazeleme akımını `1×` düzeyinde tutan **Tek-Tile `REFab` Tazeleme Serileştirmesi (`T6`)**. Doğrulanan dört kapasitenin tamamı (`2×, 4×, 8×, 20×`) 5-paketlenmiş RTL regresyonundan (`0` hata, `0` kat planı çakışması) geçmiştir. Tam bir `2× Tile (32 KB net / 36 KB ham)` çipi (`4,48 × 5,76 mm = 25,80 mm²`, filler dâhil `752.723` hücre, 80 veri/DBI/ECC hattında `400 Mb/s/pin` DDR) uçtan uca RTL-to-GDSII sign-off sürecinden geçirilmiştir: **Transistör-Seviyesi Blok LVS `MATCH`** (`752.723` hücre, `60.424` ağ, `0` kısa/açık devre), **Üst-Seviye 136/136-Pad Çip LVS `MATCH`**, **`0` detailed-route DRC**, **`0` anten ağı**, **`0` 5 nm off-grid şekil**, **`0` sıfır-alan geometrisi**, **`12/12` pozitif `CK → WCK` kenarı** (`+0,361..+3,275 ns`), **32/32 çift-tile banka zamanlama ve `1.160/1.160` makro kontrol pini slew PASS**, `1.214.371` segmentte **`0` elektromigrasyon tel ihlali** ve **3-köşeli (`SS/TT/FF`) yönlendirme sonrası SDF `cvc64` kapı-seviyesi simülasyonu** (`3.200/3.200` pin biti birebir eşleşme, `0/0/0` gerçek dahili `$setuphold` ihlali). Son olarak, **28 çoklu-tile entegrasyon hatasının (`T1–T26`)** ampirik taksonomisi yalnızca bağımsız çapraz denetimle yakalanabilen açık-EDA kör noktalarını belgelemekte; kalan OCV artıkları ve dökümhane MPW precheck kapıları şeffaf biçimde sunulmaktadır.

**Anahtar Kelimeler** — HBM3 protokolü, çoklu-tile 1T1C eDRAM, SkyWater SKY130, Aynalı-Omurga kat planı, paralel-kök saatleme, açık kaynak EDA, OpenROAD, KLayout LVS/DRC, OSS CVC SDF doğrulaması, fiziksel sign-off taksonomisi.

> **Tek Bakışta Temel Sonuçlar (`2× Tile` Birleştirilmiş GDSII + `2×..96×` Ölçeklenme)**  
> - **Kapasite ve Alan Verimliliği:** Tile başına `16 KB` net (`18 KB` ham, SECDED ECC dâhil); `1×` (`%36,1` dizi) → `2×` (`%41,9`, sign-off GDSII) → `20×` (`%62,7`, RTL/FP PASS) → `96×` (`1,50 MB` net, tam `32 × 26 mm` SKY130 retikülünde `%70,0` doluluk).  
> - **Ortak-Tasarım Kazançları (`2×`):** Aynalı-Omurga tel uzunluğunu **%41,3** (`6,49 → 3,81 m`), Paralel-Kök Saatleme `dclk` gecikmesini **%57,4** (`19,79 → 8,43 ns`) düşürür; `12/12` `CK → WCK` kenarı pozitiftir.  
> - **Fiziksel ve Dinamik Kanıt (`v8b_tapeout`):** Transistör-seviyesi Blok LVS **`MATCH`**, `136/136` Çip LVS **`MATCH`**, `0` DRT-DRC, `0` anten, `0` tel EM, `32/32` banka PASS, 3-köşe SDF `cvc64` GLS (`3.200/3.200` bit, `0/0/0` gerçek `$setuphold`).

---

## I. GİRİŞ

### A. Tek-Makrolu Açık Kaynak DRAM Neden Yeterli Değildir?

SkyWater 130 nm CMOS (SKY130) açık PDK'sı [4], OpenRAM bellek derleyicisi [1], OpenROAD [2], [7] ve OpenLane [3], [6] gibi otomatik RTL-to-GDSII akışları ile açık doğrulama araçları [16]–[18], akademik ve bağımsız silikon tasarımlarının önünü açmıştır. Yakın tarihli `OpenHBM3-SKY130` (`die35-final`) [5] çalışması, JEDEC HBM3 protokolünü [12] uygulayan tam özel bir 1T1C gömülü DRAM test çipinin (`16 KB` net / `18 KB` ham, `14,96 mm²`, 136 pad) tamamen açık kaynak araçlarla kapatılabileceğini göstermiştir.

Ancak tek bir `16 KB` net makro, `14,96 mm²`'lik zarın yalnızca **`%36,1`'ini** (`5,41 mm²`) kaplamakta; kalan **`%63,9`** sabit pad halkası, PHY ve denetleyici yüküne gitmektedir. Tek makronun ötesine geçip çoklu-tile kapasitelere (`32 KB → 320 KB` doğrulanmış, retikül ölçeğinde `1,50 MB` net) çıkmak, tek-makrolu tasarımda hiç görülmeyen üç fiziksel problem sınıfını tetikler:

1. **Makro-Engel Sıkışması:** Özdeş `R0` yönelimli makroları üst üste dizmek, her ek tile'ın `1.152` diferansiyel veri hattının (`DL/DLB`) ve `580` kontrol sinyalinin komşu makro çevresinden `> 5 mm` dolaşmasına yol açarak küresel yönlendiriciyi kilitler ve ağır slew ihlalleri üretir.
2. **Seri Saat-Ağacı İstiflenmesi ve PVT Faz Kayması:** Bölünmüş çekirdek saatini (`dclk = WCK/4`) `WCK` saat ağacının bir yaprağından beslemek iki 9-seviyeli H-ağacını seri bağlar (`SS`'te `19,79 ns` gecikme), saatler-arası zamanlamayı çökertir ve bölücü reset bırakımında PVT-bağımlı `90°` faz kayması doğurur.
3. **Tile-Arası Yüksek-Gerilim Besleme Dikişleri:** Standart mantık CMOS sürecinde kurulan tam özel 1T1C DRAM hücreleri [8], [11], BEOL MiM kapasitörlere [9] ve negatif kelime hattı öngerilimine (`VNWL = −0,5 V`) [10] dayanır; `VPP, VNWL, VBLP, VPL` hatlarının birden fazla makro arasında kısa devre olmadan taşınması gerekir.

### B. Katkılar ve Önceki Çalışmalarla Karşılaştırma

**OpenHBM3-Tiled**, dış arayüzü hiç değiştirmeden bu üç darboğazı çözer:
1. **Sıfır Ek Padli Modüler RTL (`2× / 4× / 8× / 20×`):** Aynı 136 pad'li ESD halkasını, 80 hatlı `400 Mb/s/pin` LVSTL/SST DDR PHY'yi [14], [15], 8 bayt DBI-DC'yi, SECDED `(72,64)` ECC'yi ve sabit `RL = 18 / WL = 6` gecikmesini paylaşan tek parametrik SystemVerilog çekirdeği (`4/4` kapasitede `0` RTL hatası, `0` kat planı çakışması).
2. **Aynalı-Omurga (`T12`) ve Paralel-Kök Saatleme (`T18`):** Yerleştirme HPWL'sini **%41,3** (`6,49 → 3,81 m`), `dclk` gecikmesini **%57,4** (`19,79 → 8,43 ns`) indirir; yalnızca iki simetrik `clkinv_4` tersleyicisiyle `12/12` pozitif `CK → WCK` kenarı (`+0,361..+3,275 ns`) sağlar.
3. **Tam `2× Tile` Fiziksel Sign-Off (`v8b_tapeout`):** `25,80 mm²` birleştirilmiş GDSII üzerinde Transistör-Seviyesi Blok LVS (`MATCH`), 136-pad Çip LVS (`MATCH`), çift-tile 32-banka makro zamanlaması (`PASS`), `0` tel EM ihlali ve 3-köşe SDF `cvc64` GLS (`3.200/3.200` bit, `0/0/0` gerçek `$setuphold`).
4. **28 Hatalı Ampirik Çoklu-Tile Taksonomisi (`T1–T26`):** Çapraz araç kör noktalarını ve bağımsız OpenDB/GDS denetçisini (`scripts/die/silicon_redteam_audit.py`) belgeler.

| Özellik | OpenRAM [1] | Morishita [9] (JSSC '05) | Park [13] (JSSC '23) | OpenHBM3 `die35` [5] | **OpenHBM3-Tiled (Bu Çalışma)** |
|---|---|---|---|---|---|
| **Bellek Türü / Süreç** | 6T SRAM (Açık PDK) | 1T1C eDRAM (130 nm) | Ticari HBM3 (1α DRAM) | 1T1C eDRAM (SKY130) | **Modüler Çoklu-Tile 1T1C (SKY130)** |
| **Net / Ham Kapasite** | Makro derleyici | `16 Mb` (kapalı) | `192 Gb` 12-kat TSV | Sabit `16 / 18 KB` (`1×`) | **`32 / 36 KB` (`2×` GDS) · `320 KB` (`20×` RTL) · `1,50 MB` (`96×` Retikül)** |
| **Arayüz / Sinyalizasyon** | Paralel SRAM | Çip-içi makro yolu | 1024-b HBM3 (`6,4 Gb/s`) | 80-hat LVSTL/SST (`400 Mb/s`) | **Aynı 136-Pad / 80-Hat LVSTL/SST (`400 Mb/s`, `0` ek pad)** |
| **Dizi Alan Payı** | Yalnızca makro | `~%65` makro | Özel DRAM süreci | `%36,1` (`14,96 mm²`) | **`%41,9` (`2×`) → `%62,7` (`20×`) → `%70,0` (`96×` Retikül)** |
| **Araç Zinciri / Lisans** | Açık kaynak | Kapalı ticari | Kapalı ticari | Açık kaynak (Apache-2.0) | **%100 Açık Kaynak EDA (`Yosys/OpenROAD/KLayout/CVC`, Apache-2.0)** |

*Tablo I. OpenHBM3-Tiled'ın açık kaynak bellek derleyicileri, ticari 130 nm eDRAM/HBM3 ve tek-tile `die35` referansıyla karşılaştırılması.*

### C. Açık Kapsam ve Bilimsel Dürüstlük Sınırları

- **Henüz fabrikada üretilmemiştir:** Tüm bulgular yönlendirme sonrası çıkarılmış parazitiklerden (`SPEF`/`SDF`), SKY130 dökümhane Liberty/BSIM4 modellerinden, KLayout poligon DRC/LVS destelerinden ve IEEE-1364 zamanlamalı `cvc64` simülasyonundan elde edilmiştir.
- **Mantık-süreci 1T1C test makrosu:** SKY130 özel hendek kapasitörü olmayan standart bir 130 nm mantık CMOS sürecidir; her `16 KB` net (`18 KB` ham) makro BEOL MiM kapasitör (`28,51 fF`) + 5 V kalın-oksit nFET (`nfet_g5v0d10v5`) ve negatif kelime hattı (`VNWL = −0,5 V`) [10] kullanır.
- **Şeffaf artıklar:** `v8b_tapeout` üzerindeki kalan ±%10 OCV STA artıkları, eski `VPL` köprüsündeki `6` `m3.3ab` işareti ve resmi dökümhane MPW precheck kapıları (Magic DRC [18], CMP yoğunluğu, seal-ring) Bölüm VI'da eksiksiz ayrıştırılmıştır.

---

## II. MODÜLER ÇOKLU-TİLE MİMARİSİ VE SAATLEME ORTAK-TASARIMI

Şekil 1, `OpenHBM3-Tiled` sistem hiyerarşisini; Tablo II ise makale boyunca kullanılan kapasite, saat, yönelim ve besleme kavramlarını özetlemektedir.

![Şekil 1](paper/figures/fig1_tiled_arch.png)

*Şekil 1. Modüler çoklu-tile OpenHBM3-Tiled mimarisi: sabit 136 pad'li LVSTL/SST PHY, `T18` kendi-fazını-kilitleyen paralel-kök saatleme, ortak merkez-omurga sayısal çekirdeği ve modüler `16 KB net / 18 KB ham` 1T1C tile dizisi (`2×..20×` doğrulanmış, `96×` retikül tavanı).*

| Kavram / Ray | Değer / Anlam | `OpenHBM3-Tiled` İçindeki Rolü |
|---|---|---|
| **Tile Kapasitesi** | `16 KB` net / `18 KB` ham | `16 banka × 16 satır × 576b` (satır başına `512b` kullanıcı verisi + `64b` SECDED ECC) |
| **`WCK` / `CK` / `dclk`** | `200 MHz` / `50 MHz` / `50 MHz` | `WCK`: 80-hat `400 Mb/s` DDR G/Ç; `CK`: CA komut yolu; `dclk = WCK/4`: çekirdek FSM |
| **`MX` vs. `R0` Tile** | Aynalanmış vs. düz makro | `Tile 0`'ı dikey aynalamak (`MX`) iki makronun pinlerini `440 µm` omurgada yüz-yüze getirir |
| **Sayısal / G/Ç Rayları** | `VDD = 1,8 V`, `VDDQ = 0,40 V`, `VSS = 0 V` | Standart mantık (`VDD`) ve düşük salınımlı `40 Ω` LVSTL/SST sürücü/alıcılar (`VDDQ`) [14], [15] |
| **1T1C Dizi Rayları** | `VPP = 3,3 V`, `VNWL = −0,5 V`, `VBLP/VPL = 0,9 V` | Yükseltilmiş kelime hattı (`VPP`), kaçak bastırma (`VNWL` [10]), bit hattı/plaka ön-şarjı |

*Tablo II. Kapasite birimleri, saat alanları, makro yönelimleri ve besleme rayları için hızlı başvuru sözlüğü.*

### A. Sıfır Ek Padli Adres ve Banka-Tile Eşlemesi (`T1–T6`, `T9`)

Dış pad halkasını hiç büyütmeden kapasiteyi ölçeklemek için tile seçici (`TB = clog2(NTILES)` bit), HBM3 `ACT` komutlarındaki boşta kalan üst satır adres bitlerine (`act_row[13:4]`) katlanır [12]:

- **Banka-Bazlı Tile Takibi (`T2`, `T4`):** `ACT` sırasında hedef tile indeksi 16 bağımsız banka-tile yazmacına (`bank_tile_q[0..15]`, Yosys sabit-bağlama hatasını önlemek için banka başına ayrı `generate` flop'larıyla, `T2`) mandallanır. Ardışık `WR`, `RD` ve `PRE` komutları o bankanın açık satırını tutan tile'a otomatik yönlenir.
- **Çevrim-Kesin Çapraz-Tile Okuma Boru Hattı (`T3`, `T4`):** `E0` evresinde okuma çözülür; `E1`'de ilgili tile yakalanır (`rd_tile_q <= bank_tile_q[rd_bank]`); `E2`'de 576 bitlik okuma sözcüğü paketli veri yolundan (`tile_rd_flat`) genişlik-güvenli sınır denetimiyle (`{1'b0, rd_tile_q} < NTILES`, `NTILES = 20` kesilmesini önler, `T3`) seçilir. Arka arkaya çapraz-tile okumalar sıfır kabarcıkla tam `RL = 18` gecikmesini korur.
- **Bölgesel Etkinleştirme (`T1`) ve Tazeleme Serileştirmesi (`T6`):** Her tile'ın dört bölgesel okuma/yazma etkinleştirmesi ayrı kapılanır (`T1`); `REFab` komutu ise her seferinde **yalnızca bir tile** tazeler (`ref_row[4+TB-1:4] == t`, `T6`), böylece tepe `VPP/VDD` tazeleme akımı tile sayısından bağımsız olarak `1×` kalır.

### B. Kendi-Fazını-Kilitleyen Paralel-Kök Saatleme (`T17`, `T18`)

İlk `2×` fiziksel denemelerde (`v4`), `÷4` bölücüyü (`u_dclk`) `WCK` saat ağacının yaprağından beslemek iki 9-seviyeli H-ağacını seri bağlayarak `SS`'te `19,79 ns` `dclk` gecikmesine ve `-5,83 ns` setup hatasına yol açtı (`T17`). Bölücüyü erken ön-CTS köküne almak seri istiflenmeyi çözdü, ancak asenkron resetin `WCK` CTS yaprağından (`7,23 ns`) bırakılması `-3,09 ns` removal ihlali ve SS–FF arasında **`90°` PVT-bağımlı faz kayması** riski yarattı (`T18`).

`T18` paralel-kök mimarisi iki alanı kökünden ayırarak her iki riski kalıcı olarak kapatır:
1. **Yan Yana Ön-CTS Kökü (`u_wctl_pre` + `u_dclk`):** Hem `CK → WCK` kenar örnekleyici hem `÷4` bölücü, `WCK` alıcısının `40 µm` yanında aynı `0,15 ns` ön-CTS ağı üzerinde çalışır (`0,00 ns` skew, `+9,5 ns` reset bırakım marjı). Örnekleyici hiçbir CTS gecikmesi görmediğinden `hbm3_ck_dly` yalnızca **iki simetrik `clkinv_4` tersleyicisine** iner ve `NTILES`'tan bağımsız PVT-dengeli hizalama verir.
2. **Toggle-Kilitli CTS Faz Üreticisi (`u_wph`):** `WCK` CTS alanı içindeki yerel senkronizatör, post-CTS `dclk` yaprağının sürdüğü tek bir toggle flop'u (`t_dclk_q → t_w1 → t_w2`) izleyerek tüm DDR çerçeveleme/serileştirme sinyallerini (`ph_q`, `capd_q`, `loadd_q`, `sy_q`) yerel `dclk` kenarına çevrim-kesin kilitler (ön-CTS → CTS arasında sıfır zamanlama yolu).

---

## III. YÜZ-YÜZE AYNALI-OMURGA KAT PLANI VE AZAMİ SİLİSYUM PAKETLEME

Şekil 2, birleştirilmiş `2× Tile (32 KB net / 36 KB ham)` çipinin (`4,48 × 5,76 mm = 25,80 mm²`) gerçek KLayout GDSII serim görüntüsünü, tüm okları gerçek DEF mikrometre merkezlerine hizalı biçimde göstermektedir.

![Şekil 2](paper/figures/fig2_die_2tile_gds.png)

*Şekil 2. Birleştirilmiş `2× Tile (32 KB net / 36 KB ham)` SkyWater SKY130 GDSII serim görüntüsü (`v8b_tapeout`, `4,48 × 5,76 mm = 25,80 mm²`, `752.723` hücre, netlik için CMP metal dolgusu gizlenmiştir). `Tile 0`'ın dikey aynalanması (`MX`), her iki makronun veri/kontrol pinlerini `440 µm` merkez dijital omurgada yüz-yüze getirir.*

İki `3,31 × 1,63 mm` makro aynı `R0` yönünde dizildiğinde `Tile 1`'in `1.732` pini `Tile 0` etrafından dolaşarak HPWL'yi `6,49 m`'ye şişirmiş ve küresel yönlendiriciyi kilitlemiştir (`T12`). `Tile 0`'ı **`440 µm` Merkez Aynalı Omurga** boyunca dikey aynalamak (`MX`) tüm `2.304` diferansiyel veri hattını ve her iki tile sıralayıcısını yüz-yüze hizalayarak HPWL'yi **%41,3** (`6,49 → 3,81 m`), `T18` saatleme ise `dclk` gecikmesini **%57,4** (`19,79 → 8,43 ns`) azaltmıştır [Şekil 3(b)].

![Şekil 3](paper/figures/fig3_mirror_spine_scaling.png)

*Şekil 3. (a) Sabit 136 pad'li halka altında doğrulanmış alan verimliliği ve kapasite yoğunluğu ölçeklenmesi (`1× → 20×`) ile tam SKY130 retikül tavanı (`96× = 1,50 MB` net); (b) `2×` çipte Aynalı-Omurga (`T12`, `−%41,3` HPWL) ve Paralel-Kök Saatleme (`T18`, `−%57,4` `dclk` gecikmesi) kazançları.*

### Silisyum Alan Doluluğu ve Azami Retikül Kapasite Tavanı (`16 KB → 1,50 MB Net`)

Tek-tile `die35` referansında (`4,40 × 3,40 mm = 14,96 mm²` [5]), `5,41 mm²`'lik tek makro **`16 KB` net** (`18 KB` ham) taşır ve zarın yalnızca **`%36,1`'ini** doldurur; kalan **`%63,9`** sabit çevre yüküdür. `open_hbm3_dram_core_tiled.sv` tile seçimini boşta kalan 10 üst satır bitinden (`act_row[13:4]`, sıfır ek pad ile `2¹⁰ = 1.024` tile = `16 MB` net adresleme tavanı) çözdüğünden, SKY130'daki gerçek kapasite sınırı yalnızca litografi retikül alanıdır (Tablo III):

- **Doğrulanmış Çoklu-Tile Aralığı (`2× → 20×`):** Dizi alan payı `%36,1`'den (`1×`) **`%41,9`**'a (`2×`, `32 KB` net; tutucu `650 µm` güney kanalı `428 µm`'ye daraltıldığında `23,41 mm²` / `%46,2`), **`%57,6`**'ya (`8×`, `128 KB` net, standart `10 × 10 mm` MPW çerçevesine sığar) ve **`%62,7`**'ye (`20×`, `320 KB` net, `2,09 KB/mm²` ham) çıkar.
- **Büyük Zar ve Tam SKY130 Retikül Tavanı (`45× → 96×`):** `floorplan_tiled.py` makro adımı (`360 µm` X ve `288 µm` Y omurgalarıyla tile başına `3,6725 × 1,9204 mm`) korunduğunda, `20 × 20 mm` bir zara `5 × 9 = 45` tile (**`720 KB` net / `810 KB` ham**, `%67,5` dizi doluluğu), tam bir SkyWater 130 nm stepper retikülüne (`32 × 26 mm = 832 mm²`) ise **`8 × 12 = 96` tile = `1.536 KB` (`1,50 MB` net / `1,69 MB` ham)** (`30,21 × 24,53 mm = 741,0 mm²`, **`%70,0` dizi doluluğu**, `2,33 KB/mm²` ham) sığarak `%76,7` asimptotik adım tavanına yaklaşır. `20×` üzerindeki retikül ölçeğinde fiziksel kapama için her 4–8 tile'da bir boru-hatlı hiyerarşik okuma çoğullayıcısı ve ek çevre/alan-dizisi `VDD/VSS` güç bump'ları gerekir (4 pad'li sabit `VDD` halkası `2×` çipte `%6,12` statik IR düşümüne ulaşmaktadır).

| Yapılandırma | Tile Izgarası | Ham / Net Kapasite | Dış Pad | Zar Boyutu (`mm`) | Zar Alanı (`mm²`) | 1T1C Dizi Alanı (`mm²`) | Ham Yoğunluk (`KB/mm²`) | Doğrulama Durumu |
|---|---|---:|---:|---|---:|---:|---:|---|
| `1×` (`die35` ref [5]) | `1 × 1` | `18 / 16 KB` | `136` | `4,40 × 3,40` | `14,96` | `5,41` (`%36,1`) | `1,20` | Tam GDSII Sign-Off (Ref) |
| **`2×` (`v8b_tapeout`)** | **`1 × 2`** | **`36 / 32 KB`** | **`136`** | **`4,48 × 5,76`** | **`25,80`** | **`10,81` (`%41,9`)** | **`1,40`** | **RTL + Tam GDSII + Blok/Çip LVS + 3-Köşe SDF GLS** |
| `4×` (`NTILES=4`) | `2 × 2` | `72 / 64 KB` | `136` | `8,18 × 5,34` | `43,68` | `21,63` (`%49,5`) | `1,65` | 5-Suite RTL PASS (`18/18`, `0` hata) + `0`-Çakışma FP |
| `8×` (`10×10` MPW uyumlu) | `2 × 4` | `144 / 128 KB` | `136` | `8,18 × 9,18` | `75,09` | `43,26` (`%57,6`) | `1,92` | 5-Suite RTL PASS (`30/30`, `0` hata) + `0`-Çakışma FP |
| `20×` (`NTILES=20`) | `4 × 5` | `360 / 320 KB` | `136` | `15,54 × 11,10` | `172,49` | `108,14` (`%62,7`) | `2,09` | 5-Suite RTL PASS (`66/66`, `0` hata) + `0`-Çakışma FP |
| `45×` (`20×20` büyük zar) | `5 × 9` | `810 / 720 KB` | `136*` | `19,19 × 18,77` | `360,20` | `243,32` (`%67,5`) | `2,25` | Geometrik Paketleme Projeksiyonu (`floorplan_tiled.py`) |
| `96×` (SKY130 Retikül) | `8 × 12` | `1728 / 1536 KB` | `136*` | `30,21 × 24,53` | `741,05` | `519,08` (`%70,0`) | `2,33` | Azami `32×26 mm` Litografi Retikül Tavanı (`1,50 MB` net) |

*Tablo III. SkyWater 130 nm CMOS OpenHBM3-Tiled modüler ölçekleme ve azami silisyum paketleme tablosu (`docs/paper/data/tiled_scaling.csv`). `*`45×–96× retikül ölçeğinde protokol/sinyal pad sayısı sabit (`136`) kalır; IR/zamanlama kapaması için ek güç bump/pad'leri ve boru-hatlı okuma çoğullama gerekir.*

---

## IV. ÇOK KÖŞELİ ZAMANLAMA, ÇİFT-TİLE MAKRO PİNLERİ, 80-HAT GÖZLERİ VE SDF GLS

### A. `12/12 CK → WCK` Marjları ve Yönlendirme Sonrası SPEF ECO Kapanışı

Tüm yönlendirme sonrası STA analizleri gerçek çıkarılmış RC parazitikleriyle (`dram_die_2tile.spef`, `60.419` ağ, `602.175` kuplaj kapasitörü) `200 MHz` (`WCK = 5,0 ns`, `400 Mb/s/pin` DDR) hızında, tutucu **`±%10` OCV** (`-late 1.1 / -early 0.9`) ve `0,10 ns` setup / `0,05 ns` hold saat belirsizliğiyle yürütülmüştür.

Şekil 4(a), **12/12 `CK → WCK` kenarının tamamının** SS/TT/FF boyunca pozitif kaldığını (`+0,361 ns` ile `+3,275 ns`) kanıtlar. Şekil 4(b), post-route SPEF ECO kapanışını (`v7 → v8 → v8b`) gösterir: FF OCV hold uçları `142`'den (`v7`) `25`'e (`v8b`) iner; `v8`'de hold tampon yükünden geçici olarak `42`'ye çıkan SS max-slew pinleri `v8b` sürücü büyütmesiyle `2`'ye (`1,70 ns` vs. `1,50 ns`) düşürülür ve anten ihlalleri **`0`** olur.

![Şekil 4](paper/figures/fig4_timing_ckwck_sta.png)

*Şekil 4. (a) `v8b_tapeout` üzerinde SS/TT/FF boyunca 12/12 `CK → WCK` faz örnekleyici marjları (`+0,361..+3,275 ns`); (b) post-route SPEF ECO kapanışı (`v7 → v8 → v8b`): FF OCV hold (`142 → 25`), anten (`1 → 0`), Blok LVS `MATCH` ve `0/0/0` gerçek iç `cvc64` `$setuphold`.*

### B. Çift-Tile (`Tile 0` & `Tile 1`) 32-Banka Makro Sıralama ve Slew Doğrulaması

Hem `Tile 0 (MX)` hem `Tile 1 (R0)` merkez omurgaya baktığından, dahili 1T1C sıralaması (`EQ → WL → SAE → CSL → GSAE`) en kötü SS SPEF parazitikleri altında **32 bankanın tamamında** (`16 × 2 tile`) sağlanmalıdır. Şekil 5 her iki makroda geniş ve dengeli marjları doğrular:
- **Tile 0 (`MX`):** `open ≥ 4,199 ns`, `sense ≥ 4,827 ns`, `latch ≥ 9,515 ns`, `close ≥ 20,021 ns`; en kötü slew **`0,817 ns`** (`0/580` pin `> 1,50 ns`).
- **Tile 1 (`R0`):** `open ≥ 4,696 ns`, `sense ≥ 5,104 ns`, `latch ≥ 9,752 ns`, `close ≥ 20,300 ns`; en kötü slew **`0,550 ns`** (`0/580` pin `> 1,50 ns`).

![Şekil 5](paper/figures/fig5_dual_tile_macro_pins.png)

*Şekil 5. `v8b_tapeout` üzerinde çift-tile (`Tile 0` ve `Tile 1`, 32 banka) post-route SS SPEF makro doğrulaması: (a) tile başına 16 bankada satır açma, algılama ve mandallama marjları (`ORDER_CHECK PASS`); (b) `1.160` makro kontrol pininde en kötü geçiş slew değerleri (`SLEW_CHECK PASS`, `1,50 ns` sınırının oldukça altında).*

### C. 80-Hat Bit-Bazlı DDR Pencereleri ve 3-Köşeli SDF `cvc64` GLS

Şekil 6, tüm 80 hattın (`DQ[63:0]`, `DBI[7:0]`, `ECC[7:0]`) bit-bazlı DDR yazma ve okuma pencerelerini `2,50 ns` UI (`400 Mb/s/pin`) ölçütüne karşı çizmektedir. Her hat ve köşede yazma penceresi **`≥ 1,54 ns`** (`SS: 1,96–2,19`, `TT: 1,84–2,04`, `FF: 1,54–1,80 ns`) ve `2 pF` yük altında okuma penceresi **`≥ 1,70 ns`** (`SS: 1,84–2,22`, `TT: 1,82–2,05`, `FF: 1,70–1,85 ns`) kalmaktadır.

![Şekil 6](paper/figures/fig6_io_80lane_eyes.png)

*Şekil 6. `v8b_tapeout` yönlendirme sonrası SPEF çıkarımından SS/TT/FF boyunca tüm 80 G/Ç hattı (`DQ[63:0]`, `DBI[7:0]`, `ECC[7:0]`) için bit-bazlı DDR yazma (a) ve okuma (b) zamanlama pencereleri (`docs/paper/data/io_80lane_v8b.csv`).*

Bağımsız tam-protokol kapı-seviyesi simülasyon (`cvc64_protocol_2tile.py`), köşe başına `30,8 MB` tam hücre + `INTERCONNECT` SDF yüklenmiş `61.902` mantık hücreli yönlendirilmiş netlist üzerinde `ACT / WR / RD / PRE / çapraz-tile adresleme / iç içe çift-tile açık banka / REFab tutma` senaryolarını yürütür. **SS, TT ve FF'nin tamamında:**
- `locked_o = 1`, `dclk_x = 0`, `dq_x = 0`, `macro_err = 0` ve **`rd_matched = 40/40 UI` (`3.200/3.200` pin biti birebir eşleşme)**.
- `g_dq[0..79].u_rx/Q`'dan tamponlar üzerinden `160` DDR yakalama flop'una yapılan kesin netlist-graf taraması, reset sonrasında **`0 / 0 / 0` gerçek dahili `$setuphold` ihlali** olduğunu kanıtlar (`389/389`, `86/86` ve `62/62` kayıtlı uyarının tamamı `READ` sırasındaki zararsız `DQ` alıcı geri-dönüşüdür).

---

## V. GÜÇ BÜTÜNLÜĞÜ (IR/EM), SİGN-OFF KARNESİ VE HATA TAKSONOMİSİ (`T1–T26`)

### A. Pad-Kaynaklı Güç Bütünlüğü ve Tam Fiziksel Doğrulama Karnesi

Tablo IV, `v8b_tapeout` tam sign-off karnesini; Şekil 7(a) ise gerçek pad kaynaklarıyla (`bump_fallback = false`, `std_cell_power = 163 mW`, `82 × 5 mA` en kötü durum SST sürüşü) yürütülen PDNSim IR/EM analizini özetler. **`1.214.371` yönlendirilmiş güç tel segmentinde `0` tel EM ihlali** (`VDD 0,873×`, `VSS 0,481×`, `VDDQ 0,400×`, SKY130 90 °C DC sınırı) elde edilmiştir. Statik IR düşümü `VSS` (`%3,64`, `65,4 mV`) ve `VDDQ` (`%4,89`, `19,5 mV`) üzerinde `%5` hedefinin altındadır; sabit 136 pad'li halkada `4` pad ile beslenen `VDD`'de zar-ortalaması `%2,12`, en kötü nokta zirvesi ise `%6,12` (`110 mV`, `1,60 V` SS çalışma sınırının üzerinde) düzeyindedir.

| Doğrulama Kapısı | Sonuç (`v8b_tapeout`) | Doğrulanmış Kanıt ve Şeffaf Notlar |
|---|---|---|
| **Birleştirilmiş Çip GDSII** | **HAZIR** | `4480 × 5760 µm` (`25,80 mm²`), `752.723` hücre, `190,6 MB`, `0` DRT-DRC, `0` anten ağı |
| **Transistör-Seviyesi Blok LVS (`sky130_lvs.sh`)** | **MATCH** | **`INFO : Congratulations! Netlists match.`** (`752.723` hücre, `60.424` ağ, `2×` DRAM + `102` PHY) |
| **Üst-Seviye 136-Pad Çip LVS (`chip_lvs.py`)** | **MATCH** | **`136/136` pad `OK`, `0 opens`, `0 shorts`**, 7 izole besleme grubu |
| **Bağımsız Red-Team Denetimi (`silicon_redteam_audit.py`)** | **PASS** | `0` yüzen giriş, **`0` bağsız makro pini**, `0` çok-sürücülü/sürücüsüz/rotasız, **`0` 5 nm off-grid** |
| **Implant / Pad-Fill / MinArea / Zero-Area** | **PASS** | `IMPLANT_CLOSE: PASS`, `PAD_CHECK: PASS` (`136/136` açıklık, `0` makro fill), `2.006/2.006` minarea, `0` zero-area |
| **Makro Pin Sabit-Bağlama (`macro_tie_check.py`)** | **PASS** | `2` tile, `3.464` sinyal pini, `0` sabite bağlı |
| **`12/12 CK → WCK` Kenarları (SS/TT/FF)** | **12/12 PASS** | `SS: +0,361..+3,275 ns`, `TT: +1,092..+2,680 ns`, `FF: +1,375..+2,465 ns` |
| **Çift-Tile `macro_pins` (32 Banka, SS SPEF)** | **2/2 PASS** | Tile 0: `ORDER PASS`, slew `≤ 0,817 ns`; Tile 1: `ORDER PASS`, slew `≤ 0,550 ns` (`1.160/1.160` pin `< 1,50 ns`) |
| **3-Köşe Post-Route SDF `cvc64` GLS** | **3/3 PASS** | `SS/TT/FF`: `locked_o=1`, `dclk_x=0`, `dq_x=0`, `macro_err=0`, **`3.200/3.200` bit**, **`0/0/0` gerçek `$setuphold`** |
| **PDNSim Statik IR ve Tel EM (TT)** | **0 TEL EM** | `VSS %3,64`, `VDDQ %4,89`, `VDD %6,12` zirve (`%2,12` ort.); `0/1.214.371` tel EM; `5` yerel `via4` dizisi EM artığı (`1,41–1,69×`) |
| **Tam-Çip KLayout Blok DRC (`v8` ref)** | **74 → 7** | `m3.1=0`, `via3.1a=0`, `via3.2=0`, `m1/m2/m4/m5/poly/diff/li/implant/ongrid=0`; `6` eski `VPL` `m3.3ab` + `1` `m3.6` (`v8b`'de kapandı) |
| **Post-Route ±%10 OCV STA (`200 MHz`)** | **ŞEFFAF ARTIK** | `SS`: `hold=0`, `2` slew (`1,70 ns`), `1` `max_cap`, `wck −0,616 ns` (`178 MHz` OCV / `200 MHz` nominal SDF temiz); `TT`: `setup=0`, `11` hold (`−0,160 ns`); `FF`: `setup=0`, `25` hold (`−0,191 ns`) |

*Tablo IV. `OpenHBM3-Tiled 2× (32 KB net / 36 KB ham)` (`v8b_tapeout`) kapsamlı fiziksel, elektriksel, zamanlama ve simülasyon sign-off karnesi.*

### B. 28 Çoklu-Tile Entegrasyon Hatasının Ampirik Taksonomisi (`T1–T26`)

Dokuz fiziksel yineleme (`v1–v9`) boyunca `docs/HATALAR.md` içinde **28 benzersiz çoklu-tile entegrasyon hatası (`T1–T13, T13b, T14–T20, T20b, T21–T26`)** belgelenmiştir [Şekil 7(b)]. Üç kritik kaçış, çoklu-makrolu karma-sinyalli çiplerde tek-araçlı sign-off'un neden yetersiz kaldığını gösterir:

1. **Makro İçi `met3` Kısa Devresi (`T21` — KLayout Çip LVS Yakaladı [17]):** OpenDB `special_shorts` yalnızca `SWire ↔ SWire` çakışmalarına bakıp `0` kısa devre raporlarken gerçek poligon çıkarımı `VNWL ↔ VPP` ve `VBLP ↔ VDD` kısa devrelerini anında yakalamış ve kalıcı `met5` + Batı kanalı `met4` PDN mimarisine (`0/0/0/0/0/0` DRC) geçilmesini sağlamıştır.
2. **Kaçışlı Makro Adı Güç ITerm Kopukluğu (`T22` — Bağımsız Red-Team Denetçisi Yakaladı):** Verilog `generate` makro adlarındaki ters eğik çizgiler (`u_core.g_tile\[0\].u_macro`) nedeniyle Tcl `add_global_connection -inst_pattern` `8` makro güç ITerm'ini (`VPP, VNWL, VBLP, VPL`) OpenDB/CDL'de sessizce `None` bırakmıştır. Doğrudan OpenDB `it.connect(net)` bağlantısı bu tuzağı kalıcı olarak kapatmıştır.
3. **`0,50 µm` Makro Doğu Kenarı LEF `OBS` Taşması (`T26` — YALNIZCA Transistör-Seviyesi Blok LVS Yakaladı):** `dram_macro_16x16x576.gds.gz` içinde `68` adet `met1` şekli (`DSEL` dâhil) `x = 3229,800 µm`'e uzanırken makro LEF `OBS`'u `3229,300 µm`'de bitiyordu. `v8_tapeout`'ta bu şeride sürtünen bir sinyal teli OpenROAD DRC (`0`), Çip LVS (`136/136`) ve 3-köşe SDF GLS (`3/3`) testlerini geçmiş ve **yalnızca transistör-seviyesi Blok LVS** ile yakalanmıştır (`v8b_tapeout` şeride değmeden `MATCH` geçmiştir). LEF `OBS`'unun `3229,800 µm`'e genişletilmesi riski kalıcı olarak kapatmıştır.

![Şekil 7](paper/figures/fig7_ir_em_taxonomy.png)

*Şekil 7. (a) `VDD`, `VSS`, `VDDQ` üzerinde pad-kaynaklı PDNSim statik IR düşümü ve `1,21M` metal segmentte `0` ihlalli tel EM özeti; (b) `T1–T26` (28 kayıt) çoklu-tile entegrasyon hatasının kök-neden ve yakalayan doğrulama kapısına göre dağılımı.*

---

## VI. SINIRLAR, ÜRETİM HAZIRLIĞI VE YENİDEN ÜRETİLEBİLİRLİK

**Bugün kanıtlananlar:** `OpenHBM3-Tiled`, Yosys [16] ile standart SkyWater SKY130 HD hücrelerine %100 sentezlenebilir; `2× / 4× / 8× / 20×` RTL ve sıfır-çakışmalı kat planı doğrulamalarından geçmiş ve `2× Tile (32 KB net / 36 KB ham)` üzerinde Transistör-Seviyesi Blok LVS (`MATCH`), `136/136` Çip LVS (`MATCH`), `0` anten, `0` DRT-DRC, `0` off-grid, `0` zero-area ve 3-köşeli post-route SDF `cvc64` GLS (`3.200/3.200` bit) ile fiziksel olarak kapatılmıştır.

**Dökümhane MPW gönderimi öncesi son iki kapı:**
1. **Kalıcı Düzeltmelerle (`T20b + T21 + T22 + T23 + T26`) Temiz Final Derlemesi:** Beş kalıcı düzeltmenin tamamı repo betiklerine işlenmiştir. Tek bir temiz derleme hem eski `VPL` köprüsündeki `6` `m3.3ab` DRC işaretini hem de kalan `25` FF / `11` TT ±%10 OCV hold uçlarını (`−0,191 / −0,160 ns`) sıfıra çekecektir.
2. **Resmi Dökümhane MPW Precheck'i:** SkyWater/Efabless resmi Magic DRC [18], tam-çip kayan-pencere CMP yoğunluk, seal-ring ve Calibre kabul kontrollerinden geçilmesi.

**Arşiv ve İndeksleme:** Zenodo'da (OpenAIRE indeksli) Sürüm DOI [`10.5281/zenodo.25557778`](https://doi.org/10.5281/zenodo.25557778) (`v1.0.0`) ve Konsept DOI [`10.5281/zenodo.25557777`](https://doi.org/10.5281/zenodo.25557777) (her zaman en güncel sürümü gösterir) altında arşivlenmiştir. Kaynak kod ve CSV verileri: [`github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled`](https://github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled).

**Hızlı Başlangıç ve Yeniden Üretilebilirlik (`Apache-2.0`):**
```bash
bash scripts/run_tiled_verify.sh                   # 4-kapasiteli (2x/4x/8x/20x) RTL testi
python3 scripts/die/floorplan_tiled.py --ntiles 20 # Sıfır-çakışmalı kat planı hesaplayıcı
python3 scripts/paper/figures_tiled.py plot        # İzlenen CSV'lerden 7 grafiği üret
python3 scripts/die/silicon_redteam_audit.py       # Bağımsız OpenDB/GDS red-team denetimi
```

---

## KAYNAKÇA

1. M. R. Guthaus, J. E. Stine, S. Ataei, B. Chen, B. Wu ve M. Sarwar, "OpenRAM: An open-source memory compiler," *Proc. IEEE/ACM Int. Conf. Computer-Aided Design (ICCAD)*, Kas. 2016, s. 1–6. DOI: [10.1145/2966986.2980098](https://doi.org/10.1145/2966986.2980098).
2. T. Ajayi ve ark., "Toward an open-source digital flow: First learnings from the OpenROAD project," *Proc. 56th ACM/IEEE Design Automation Conf. (DAC)*, Haz. 2019, s. 1–4. DOI: [10.1145/3316781.3326334](https://doi.org/10.1145/3316781.3326334).
3. M. Shalan ve T. Edwards, "Building OpenLANE: A 130nm OpenROAD-based tapeout-proven flow," *Proc. IEEE/ACM Int. Conf. Computer-Aided Design (ICCAD)*, Kas. 2020, s. 1–6. DOI: [10.1145/3400302.3415735](https://doi.org/10.1145/3400302.3415735).
4. T. Ansell ve M. Saligane, "The missing pieces of open design enablement: A recent history of Google efforts," *Proc. IEEE/ACM Int. Conf. Computer-Aided Design (ICCAD)*, Kas. 2020, s. 1–8. DOI: [10.1145/3400302.3415736](https://doi.org/10.1145/3400302.3415736).
5. İ. Taş, "OpenHBM3-SKY130 (`die35-final`): 130 nm CMOS Sürecinde Açık Kaynak HBM3-Protokollü 1T1C DRAM Test Çipi," ITLabsAI Açık Kaynak Donanım Girişimi, 2026 (önceki özel arşiv; yeniden kullanılan SKY130 makro/PHY görünümleri açık olarak [OpenHBM3-SKY130-Tiled](https://github.com/ITLABSofficial/OpenHBM3-SKY130-Tiled) deposundadır).
6. M. Gaber, M. Shalan ve T. Edwards, "OpenLane 2: Making the most popular open source ASIC flow modular," *IEEE Solid-State Circuits Mag.*, cilt 16, sayı 2, s. 20–29, İlkbahar 2024. DOI: [10.1109/MSSC.2024.3381097](https://doi.org/10.1109/MSSC.2024.3381097).
7. A. B. Kahng, "Open-source EDA: If we build it, who will come?" *IEEE Design & Test*, cilt 38, sayı 2, s. 91–94, Nis. 2021. DOI: [10.1109/MDAT.2020.3046738](https://doi.org/10.1109/MDAT.2020.3046738).
8. R. H. Dennard, "Field-effect transistor memory," ABD Patenti 3,387,286, 4 Haz. 1968.
9. F. Morishita ve ark., "A 312-MHz 16-Mb random-cycle embedded DRAM macro with a power-down data retention mode for mobile applications," *IEEE J. Solid-State Circuits*, cilt 40, sayı 1, s. 204–212, Oca. 2005. DOI: [10.1109/JSSC.2004.837986](https://doi.org/10.1109/JSSC.2004.837986).
10. H. Tanaka ve ark., "A precise on-chip voltage generator for a gigascale DRAM with a negative word-line scheme," *IEEE J. Solid-State Circuits*, cilt 34, sayı 8, s. 1084–1090, Ağu. 1999. DOI: [10.1109/4.777106](https://doi.org/10.1109/4.777106).
11. B. Keeth, R. J. Baker, B. Johnson ve F. Lin, *DRAM Circuit Design: Fundamental and High-Speed Topics*, 2. basım. Piscataway, NJ, ABD: IEEE Press / Wiley-Interscience, 2008, ISBN 978-0-470-18475-2.
12. JEDEC Solid State Technology Association, *High Bandwidth Memory DRAM (HBM3)*, JEDEC Standardı JESD238, Oca. 2022.
13. M.-J. Park ve ark., "A 192-Gb 12-high 896-GB/s HBM3 DRAM with a TSV auto-calibration scheme and machine-learning-based layout optimization," *IEEE J. Solid-State Circuits*, cilt 58, sayı 1, s. 256–269, Oca. 2023. DOI: [10.1109/JSSC.2022.3193354](https://doi.org/10.1109/JSSC.2022.3193354).
14. JEDEC Solid State Technology Association, *Low Power Double Data Rate 4 (LPDDR4)*, JEDEC Standardı JESD209-4, Ağu. 2014.
15. M. A. Kossel ve ark., "A T-coil-enhanced 8.5 Gb/s high-swing SST transmitter in 65 nm bulk CMOS with <−16 dB return loss over 10 GHz bandwidth," *IEEE J. Solid-State Circuits*, cilt 43, sayı 12, s. 2905–2920, Ara. 2008. DOI: [10.1109/JSSC.2008.2006230](https://doi.org/10.1109/JSSC.2008.2006230).
16. C. Wolf, "Yosys Open SYnthesis Suite," 2013–2026. [Çevrimiçi]. Erişim: [https://yosyshq.net/yosys/](https://yosyshq.net/yosys/).
17. M. Köfferlein, "KLayout: High-performance layout viewer, editor, and DRC/LVS engine," 2006–2026. [Çevrimiçi]. Erişim: [https://www.klayout.de/](https://www.klayout.de/).
18. J. K. Ousterhout, G. T. Hamachi, R. N. Mayo, W. S. Scott ve G. S. Taylor, "Magic: A VLSI layout system," *Proc. 21st ACM/IEEE Design Automation Conf. (DAC)*, Haz. 1984, s. 152–159. DOI: [10.1109/DAC.1984.1585789](https://doi.org/10.1109/DAC.1984.1585789).
