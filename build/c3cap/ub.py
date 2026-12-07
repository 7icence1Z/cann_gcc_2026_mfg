# -*- coding: utf-8 -*-
"""Replay the UB layout of RadiusGridScan (v2443-c3ops L830-855) for c3.
c3: DD=2, FP16=true, NRC_GM_PLANE=0, QM=512, kk=64, n=17515.
Read-only model; used to price the NB 2048 -> 4096 option (bucket B).
"""


def layout(NB, DD=2, FP16=True, GMP=0, QM=512, WSLOT=4096):
    cur = 0
    LV_MK = (((NB // 8) + 32) + 31) // 32 * 32
    cur = (cur + LV_MK + 63) & ~63
    oC0 = cur
    cur = (cur + NB * 4 + 63) & ~63
    oC1 = cur
    cur = (cur + NB * 4 + 63) & ~63
    oC2 = cur
    cur = (cur + (NB if DD == 3 else 1) * 4 + 63) & ~63
    oD2 = cur
    cur = (cur + NB * 4 + 63) & ~63
    oTT = cur
    cur = (cur + NB * 4 + 63) & ~63
    oIX = cur
    cur = (cur + NB * 4 + 63) & ~63
    oIXB = cur
    cur = (cur + (0 if GMP else NB * 4) + 63) & ~63
    oRAW = cur
    cur = (cur + (0 if GMP else NB * DD * 4) + 63) & ~63
    oRAWH = cur
    cur = (cur + ((NB * DD * 2) if (FP16 and not GMP) else 0) + 63) & ~63
    oQY0 = cur
    cur = (cur + QM * 4 + 63) & ~63
    oQY1 = cur
    cur = (cur + QM * 4 + 63) & ~63
    oQY2 = cur
    cur = (cur + (QM if DD == 3 else 1) * 4 + 63) & ~63
    oQCT = cur
    cur = (cur + QM * 4 + 63) & ~63
    oQFL = cur
    cur = (cur + QM * 4 + 63) & ~63
    ubEnd = cur
    oW0 = (ubEnd + 63) & ~63
    oW1 = oW0 + WSLOT * 8
    wEnd = oW1 + WSLOT * 8
    return dict(NB=NB, WSLOT=WSLOT, LV_MK=LV_MK, oC0=oC0, oD2=oD2, oTT=oTT,
                oIXB=oIXB, oRAW=oRAW, oRAWH=oRAWH, ubEnd=ubEnd,
                oW0=oW0, wEnd=wEnd,
                ubok=ubEnd <= 188 * 1024, wok=wEnd <= 188 * 1024,
                blocks=(17515 + NB - 1) // NB)


if __name__ == "__main__":
    LIM = 188 * 1024
    print("UB limit (188 KiB) = %d" % LIM)
    for NB in (2048, 4096):
        for WS in (4096, 2048, 1024):
            d = layout(NB, WSLOT=WS)
            print("NB=%-5d WSLOT=%-5d ubEnd=%7d (%5.1f%%)  wEnd=%7d (%5.1f%%)  "
                  "ubok=%d wok=%d  blocks=%d"
                  % (NB, WS, d["ubEnd"], 100.0 * d["ubEnd"] / LIM,
                     d["wEnd"], 100.0 * d["wEnd"] / LIM,
                     d["ubok"], d["wok"], d["blocks"]))
    d1 = layout(2048)
    d2 = layout(4096, WSLOT=2048)
    print("\nNB=2048 footprint detail:", {k: d1[k] for k in
          ("LV_MK", "oC0", "oD2", "oTT", "oIXB", "oRAW", "oRAWH", "ubEnd", "wEnd")})
    print("NB=4096 footprint detail:", {k: d2[k] for k in
          ("LV_MK", "oC0", "oD2", "oTT", "oIXB", "oRAW", "oRAWH", "ubEnd", "wEnd")})
    print("\nNB-dependent bytes 2048 -> 4096 : %d -> %d (+%d)"
          % (d1["ubEnd"] - 10240 - 64, d2["ubEnd"] - 10240 - 64,
             d2["ubEnd"] - d1["ubEnd"]))
    # bucket B arithmetic
    for NB in (2048, 4096):
        b = (17515 + NB - 1) // NB
        print("NB=%d blocks/core=%d  B=%.0f cycle  d(vs 9 blocks)=%+.0f"
              % (NB, b, b * 1317, (b - 9) * 1317))
    body = 91031.0
    print("save with NB=4096 = 4*1317 = %d cycle = %.3f%% of body = %.2f us"
          % (4 * 1317, 100.0 * 4 * 1317 / body, 4 * 1317 / 1800.0))
    print("c3 predicted = 64.311 - %.2f = %.2f us" % (4 * 1317 / 1800.0,
                                                     64.311 - 4 * 1317 / 1800.0))
