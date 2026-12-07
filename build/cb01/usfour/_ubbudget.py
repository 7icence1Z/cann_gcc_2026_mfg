# -*- coding: utf-8 -*-
"""usfour · UB 预算静态核算（v1520-us4qg vs 父包 v940-c2vec）

只读源码里的布局算式，把它原样重算一遍（不编译、不上机）。用途：
  v1520 = v940 + [v1460 gmask] + [v1400 qyplane] + [v1370 QT]，必须证明：
    ① `ubEnd <= 188 KB` 的静态闸在**所有判题形状**上仍成立（破了就整条向量臂交回标量链 ⇒ 灾难）；
    ② `wOK = (wEnd <= 188 KB)` 的真假**与父包逐格相同**（破了 c4/c5/c6 会掉进逐字标量写）；
    ③ 所有被移动的槽仍是 64 B 对齐、32 B 写粒度安全。

v1520 相对 v940 的三处 UB 增量（逐字读源码）：
  gmask   c0/c1 各 +64 float（DD==3 时 c2 也 +64）⇒ +256·DD B，**在 oMK 之后 ⇒ 后面所有槽平移**
          oMSK = DD * nwtot * 4，nwtot = DD*NB/32 ⇒ DD²·NB/8 B（追加在 oQFL 之后，末尾）
  qyplane oQYH0/1/2 = FP16 ? QM*2 : 0（QYH2 仅 DD==3）⇒ fp16 D3 +3072 B / D2 +2048 B（也在末尾）
  QT      0 B（复用 oMK 的 LV_MK 容量，闸 `T'·qtMSK <= LV_MK`）
NB 只有两档：`GrdChunk<DD>::NB` 是 enum = 2048（L921），另一档是 `(DD==2 ∧ !FP16 ∧ k<64) ⇒ 512`（L972）。
"""
QM = 512
WSLOT = 4096
LIM = 188 * 1024


def layout(NB, DD, FP16, slack):
    """逐字复刻 radius.cpp L982-L1017 的 cur 累加（NRC_GM_PLANE = 0 路）。"""
    cur = 0
    LV_MK = ((((NB // 8) + 32) + 31) // 32) * 32
    oMK = cur; cur = (cur + LV_MK + 63) & ~63
    oC0 = cur; cur = (cur + (NB + slack) * 4 + 63) & ~63
    oC1 = cur; cur = (cur + (NB + slack) * 4 + 63) & ~63
    oC2 = cur; cur = (cur + (((NB + slack) if DD == 3 else 1) * 4) + 63) & ~63
    oD2 = cur; cur = (cur + NB * 4 + 63) & ~63
    oTT = cur; cur = (cur + NB * 4 + 63) & ~63
    oIX = cur; cur = (cur + NB * 4 + 63) & ~63
    oIXB = cur; cur = (cur + NB * 4 + 63) & ~63
    oRAW = cur; cur = (cur + NB * DD * 4 + 63) & ~63
    oRAWH = cur; cur = (cur + (NB * DD * 2 if FP16 else 0) + 63) & ~63
    oQY0 = cur; cur = (cur + QM * 4 + 63) & ~63
    oQY1 = cur; cur = (cur + QM * 4 + 63) & ~63
    oQY2 = cur; cur = (cur + ((QM if DD == 3 else 1) * 4) + 63) & ~63
    oQCT = cur; cur = (cur + QM * 4 + 63) & ~63
    oQFL = cur; cur = (cur + QM * 4 + 63) & ~63
    if slack == 0:            # v940：到此结束
        return dict(oMK=oMK, oD2=oD2, oQFL=oQFL, ubEnd=cur)
    nwtot = (DD * NB) // 32
    oMSK = cur; cur = (cur + DD * nwtot * 4 + 63) & ~63
    oQYH0 = cur; cur = (cur + (QM * 2 if FP16 else 0) + 63) & ~63
    oQYH1 = cur; cur = (cur + (QM * 2 if FP16 else 0) + 63) & ~63
    oQYH2 = cur; cur = (cur + (QM * 2 if (FP16 and DD == 3) else 0) + 63) & ~63
    return dict(oMK=oMK, oD2=oD2, oQFL=oQFL, oMSK=oMSK, ubEnd=cur)


ROWS = [
    ('c1', 3, 0, 2048, 'm=75 k=32 fp32'),
    ('c7', 3, 1, 2048, 'm=75 k=32 fp16'),
    ('c2', 2, 0, 512, 'm=20 k=32 bx>1 → k<64∧D2∧!f16 档'),
    ('c6', 2, 0, 512, '同档（cells 臂 c4/c5 不进本函数）'),
    ('c8', 2, 1, 2048, 'm=20 k=32 fp16 by>1'),
    ('c3', 2, 1, 2048, 'fp16，cells 臂回退时才进'),
    ('c4', 2, 0, 2048, 'k=64 ⇒ 不吃 512 档'),
    ('c5', 3, 1, 2048, 'fp16∧D3∧k≥64'),
]

print('%-4s %-3s %-4s %5s | %9s %9s | %9s %9s %6s | %-22s'
      % ('格', 'D', 'f16', 'NB', 'oD2_940', 'oD2_1520', 'ubEnd940', 'ubEnd1520', 'ΔB', '静态闸'))
worst = 0
for (name, DD, FP16, NB, note) in ROWS:
    a = layout(NB, DD, FP16, 0)
    b = layout(NB, DD, FP16, 64)
    wok_a = ((a['ubEnd'] + 63) & ~63) + 2 * WSLOT * 8 <= LIM
    wok_b = ((b['ubEnd'] + 63) & ~63) + 2 * WSLOT * 8 <= LIM
    ok = b['ubEnd'] <= LIM and (wok_a == wok_b)
    worst = max(worst, b['ubEnd'])
    print('%-4s D=%d f16=%d %5d | %9d %9d | %9d %9d %6d | ubEnd%s wOK %d/%d%s'
          % (name, DD, FP16, NB, a['oD2'], b['oD2'], a['ubEnd'], b['ubEnd'], b['ubEnd'] - a['ubEnd'],
             'OK' if b['ubEnd'] <= LIM else '**OVER**', 1 if wok_a else 0, 1 if wok_b else 0,
             '' if ok else '  <<<< 行为改变'))
print()
print('预算 = %d B (188 KB)；wEnd = ceil(ubEnd/64)·64 + 2·WSLOT·8 = ubEnd对齐 + 131072?  '
      '不对，见下' % LIM)
print('wEnd = oW0 + 2·WSLOT·8，oW0 = ceil(ubEnd/64)*64 ⇒ wEnd = 对齐后 ubEnd + %d B' % (2 * WSLOT * 8))
print('四格最大 ubEnd(v1520) = %d B ⇒ 余量 %d B；对应 wEnd = %d B ⇒ 余量 %d B'
      % (worst, LIM - worst, ((worst + 63) & ~63) + 2 * WSLOT * 8,
         LIM - (((worst + 63) & ~63) + 2 * WSLOT * 8)))
