// GERCEK DDR PIN KATLARI -- standart hucrelerle, saatin IKI kenarinda.
//
// NEDEN BU DOSYA VAR
//   Onceki surumde serilestirici her WCK cevriminde iki biti (dq_rise,
//   dq_fall) IKI AYRI TELDE, ikisini de YUKSELEN kenarda veriyordu; ikisini
//   tek pine birlestiren sey analog modeldeki `wck ? rise : fall` ifadesiydi.
//   Yani dijital tarafta cift-kenar transferi YOKTU: "bir saatte iki veri"
//   iki paralel telle taklit ediliyordu.
//
//   Burada DQ pini TEK teldir ve dijital mantik onu saatin HEM yukselen HEM
//   dusen kenarinda degistirir (verici); alici da onu HEM yukselen HEM dusen
//   kenarda orneklenir. Kullanilan hucreler ASAP7 kutuphanesinde vardir:
//   DFFASRHQNx1 (yukselen kenar), DFFLQNx1 (dusen kenar), AO222x2, INVx1.
//
// hbm3_phy_oddr -- cikis DDR katı (Xilinx ODDR "SAME_EDGE" esdegeri)
//   d_rise ve d_fall ayni (yukselen) kenardan sonra birlikte gelir. d_rise
//   WCK'nin bir sonraki YUKSEK yarisinda, d_fall onu izleyen DUSUK yarisinda
//   pine cikar:
//
//       negedge:  r <= d_rise      (r, clk YUKSEK iken sabit)
//       posedge:  f <= d_fall      (f, clk DUSUK  iken sabit)
//       q = clk ? r : f
//
//   Son kat saat-secimli 2:1 mux'tir (gercek DDR PHY'lerindeki "DDR mux" /
//   "clock-to-out" yapisi). Her veri flop'u, mux onu SECMEDIGI yarim
//   periyotta degisir; bu yuzden pin her kenarda en fazla bir kez degisir.
//   r = f iken secici donerken olusabilecek statik hazard, uc terimli
//   AO222 ile (clk&r | ~clk&f | r&f -- uzlasma terimi) kapatilir.
//   Sentezde AO222 elle yerlestirilir; aksi halde ABC gereksiz gordugu
//   uzlasma terimini siler.
//
//   Zamanlama: d_rise -> r (yukselen -> dusen) YARIM PERIYOT yoludur
//   (217.391 ps / 2 = 108.7 ps) ve arada lojik yoktur (flop -> flop).
//   d_fall -> f tam periyottur. clk -> q yolu bir cikis yoludur (pad'e).
//   Bunlar scripts/run_timing.sh ve scripts/run_phy_netlist.sh ile olculur
//   (minista dusen kenari ayri izler).
//
// hbm3_phy_iddr -- giris DDR katı (ODDR'nin tersi, "SAME_EDGE_PIPELINED")
//   d, saatin yukselen kenarinda R ornekleyicisine, dusen kenarinda F
//   ornekleyicisine alinir. Gercek pad hucresinde bu iki ornekleyici iki
//   StrongARM karsilastiricidir (spice/phy/hbm3_phy_io.sp: RX_DDR, XR / XF);
//   standart hucre netlistinde yerlerini u_sr / u_sf flop'lari tutar.
//
//   Karsilastiricinin saat -> cikis gecikmesi bir flop'unkinden cok uzundur
//   (spice/phy T2: 50 mV giris farkinda 70 / 81 / 92 ps, FF / TT / SS; flop
//   ~25 ps). Onceki surumde F ornekleyicisinin cikisi YARIM periyot sonra
//   (108.7 ps) yukselen kenarda yakalaniyordu; flop ile kapanan bu yol
//   gercek karsilastirici ile SS'de kapanmaz (108.7 - 92 - kurulum < 0).
//   Bu yuzden her ornekleyiciye TAM periyot verilir:
//
//       posedge:  sr <= d                    (R karsilastiricisi)
//       negedge:  sf <= d                    (F karsilastiricisi)
//       posedge:  r1 <= sr                   (tam periyot, 217.4 ps)
//       negedge:  f1 <= sf                   (tam periyot, 217.4 ps)
//       posedge:  q_rise <= r1, q_fall <= f1 (f1 -> q_fall yarim periyot,
//                                             iki standart flop arasi, lojiksiz)
//
//   Arkadaki deserilestirici yalnizca yukselen kenarla calisir. STA'da
//   u_sr / u_sf icin karsilastiricinin SPICE'tan olculen saat -> cikis
//   gecikmesi kullanilir (scripts/minista.py --cq-override).
//
// BURADA OLMAYAN (ANALOG) KISIMLAR -- bkz. hbm3_phy_analog_model.sv
//   * 4.6 GHz WCK'yi ureten PLL ve %50 gorev oranini tutan DCC: pindeki bit
//     genisligi dogrudan WCK gorev oranina (ve saat evirici gecikmesine)
//     baglidir; burada ideal %50 varsayilir.
//   * Okuma veri strobu (RDQS) ile verinin ortasina hizalanmis ornekleme
//     saati (`rck`): gercek PHY'de bunu DLL / faz interpolatoru uretir.
//     Testlerde rck = WCK'nin 90 derece gecikmis kopyasidir.
//   * Pad surucusu, ODT/sonlandirma, ZQ empedans kalibrasyonu, esitleme,
//     alicinin analog karsilastiricisi, ESD.
`timescale 1ps/1ps
`include "hbm3_800g_defs.svh"

module hbm3_phy_oddr (
    input  logic clk,      // WCK
    input  logic rst_n,
    input  logic d_rise,   // clk'nin bir sonraki YUKSEK yarisinda surulecek bit
    input  logic d_fall,   // onu izleyen DUSUK yarida surulecek bit
    output logic q         // TEK DQ teli: her iki kenarda degisir
);
    logic r_q, f_q;

    // Yuksek-yari verisi DUSEN kenarda alinir. Reset'i yoktur (kutuphanede
    // asenkron reset'li dusen kenar flop'u yok); reset suresince d_rise = 0
    // oldugundan ilk dusen kenarda r_q = 0 olur.
    always_ff @(negedge clk)
        r_q <= d_rise;

    // Dusuk-yari verisi YUKSELEN kenarda alinir.
    always_ff @(posedge clk or negedge rst_n)
        if (!rst_n) f_q <= 1'b0;
        else        f_q <= d_fall;

`ifdef SYNTHESIS
    // Hazard'siz saat-secimli mux: Y = clk&r | ~clk&f | r&f
    logic clk_n;
    INVx1_ASAP7_75t_R   u_ckinv  (.A(clk), .Y(clk_n));
    AO222x2_ASAP7_75t_R u_ddrmux (.A1(clk), .A2(r_q), .B1(clk_n), .B2(f_q),
                                  .C1(r_q), .C2(f_q), .Y(q));
`else
    assign q = clk ? r_q : f_q;
`endif
endmodule

module hbm3_phy_iddr (
    input  logic clk,      // ornekleme saati (rck: verinin ortasina hizali)
    input  logic rst_n,
    input  logic d,        // TEK DQ teli
    output logic q_rise,   // clk yukselen kenarinda orneklenen bit
    output logic q_fall    // ayni cevrimin dusen kenarinda orneklenen bit
);
`ifdef SYNTHESIS
    // Hucre olarak yerlestirilir: ornekleyicilerin adi sabit kalir (STA'da
    // karsilastirici gecikmesi bu adlara baglanir) ve yarim periyotluk
    // f1 -> q_fall yolunda hic kapi olmaz.
    //   DFFASRHQNx1: QN <= !D (yukselen kenar); SETN dusuk -> QN = 0,
    //                RESETN dusuk -> QN = 1
    //   DFFLQNx1:    QN <= !D (dusen kenar), reset'siz
    logic r_n, r1, f_n, f1, qf_n;
    DFFASRHQNx1_ASAP7_75t_R u_sr (.CLK(clk), .D(d),   .SETN(rst_n), .RESETN(1'b1), .QN(r_n));
    DFFLQNx1_ASAP7_75t_R    u_sf (.CLK(clk), .D(d),   .QN(f_n));
    DFFASRHQNx1_ASAP7_75t_R u_r1 (.CLK(clk), .D(r_n), .SETN(rst_n), .RESETN(1'b1), .QN(r1));
    DFFLQNx1_ASAP7_75t_R    u_f1 (.CLK(clk), .D(f_n), .QN(f1));
    always_ff @(posedge clk or negedge rst_n)
        if (!rst_n) q_rise <= 1'b0;
        else        q_rise <= r1;
    DFFASRHQNx1_ASAP7_75t_R u_qf  (.CLK(clk), .D(f1), .SETN(1'b1), .RESETN(rst_n), .QN(qf_n));
    INVx1_ASAP7_75t_R       u_qfi (.A(qf_n), .Y(q_fall));
`else
    logic sr_q, sf_q, r1_q, f1_q;

    // ornekleyiciler (iki StrongARM karsilastirici)
    always_ff @(posedge clk or negedge rst_n)
        if (!rst_n) sr_q <= 1'b0;
        else        sr_q <= d;
    always_ff @(negedge clk)
        sf_q <= d;

    // her ornekleyiciden tam periyot sonra ilk dijital kat
    always_ff @(posedge clk or negedge rst_n)
        if (!rst_n) r1_q <= 1'b0;
        else        r1_q <= sr_q;
    always_ff @(negedge clk)
        f1_q <= sf_q;

    // ayni-kenar hizalama: (r, f) cifti yukselen kenarda birlikte alinir.
    // f1_q -> q_fall yarim periyot yoludur.
    always_ff @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            q_rise <= 1'b0;
            q_fall <= 1'b0;
        end else begin
            q_rise <= r1_q;
            q_fall <= f1_q;
        end
`endif
endmodule
