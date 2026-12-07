# -*- coding: utf-8 -*-
"""v1754 的 UB 布局账：**逐字复刻** op_kernel/radius.cpp 里 RadiusGridScan 的偏移累加，
对比 v1752（无 oMSK / 无 +64 尾缝）与 v1754（合入 v1460），并对 WSLOT 两种档位算 wEnd。

判据（源码里就是这两道闸）：ubEnd <= 188*1024 一律 return false；
`oW0 + cand*16 <= 188*1024` 才放大 WSLOT。故账必须逐格 <= 192512。
"""
import itertools

QM = 512
ALIGN = lambda x: (x + 63) & ~63
GATE = 188 * 1024          # = 192512
UB_TOTAL = 192 * 1024      # 硬件 UB


def layout(DD, FP16, NB, with_gmask):
    """返回 (ubEnd, nwtot)；顺序与源码 L957-L985 完全一致。"""
    cur = 0
    LV_MK = (((NB // 8) + 32) + 31) // 32 * 32
    cur = ALIGN(cur + LV_MK)                       # oMK
    pad = 64 if with_gmask else 0
    cur = ALIGN(cur + (NB + pad) * 4)              # oC0
    cur = ALIGN(cur + (NB + pad) * 4)              # oC1
    cur = ALIGN(cur + ((NB + pad) if DD == 3 else 1) * 4)   # oC2
    cur = ALIGN(cur + NB * 4)                      # oD2
    cur = ALIGN(cur + NB * 4)                      # oTT
    cur = ALIGN(cur + NB * 4)                      # oIX（保留空槽）
    cur = ALIGN(cur + NB * 4)                      # oIXB
    cur = ALIGN(cur + NB * DD * 4)                 # oRAW
    cur = ALIGN(cur + (NB * DD * 2 if FP16 else 0))  # oRAWH
    cur = ALIGN(cur + QM * 4)                      # oQY0
    cur = ALIGN(cur + QM * 4)                      # oQY1
    cur = ALIGN(cur + (QM if DD == 3 else 1) * 4)  # oQY2
    cur = ALIGN(cur + QM * 4)                      # oQCT
    cur = ALIGN(cur + QM * 4)                      # oQFL
    nwtot = DD * NB // 32
    if with_gmask:
        cur = ALIGN(cur + DD * nwtot * 4)          # oMSK
    return cur, nwtot


def wslot_for(ubEnd, nqMax, k):
    """复刻 v1604/v1752 的运行时 WSLOT 逻辑；返回 (WSLOT, wEnd, segGate)。"""
    oW0 = ALIGN(ubEnd)
    nslotMax = nqMax * k
    WSLOT = 4096
    if nslotMax > 4096:
        cand = (nslotMax + 63) & ~63
        if oW0 + cand * 16 <= GATE:
            WSLOT = cand
    wEnd = oW0 + WSLOT * 16
    return WSLOT, wEnd, nslotMax > WSLOT


# 判题 8 格的形状（DD/FP16/k 取自 build/v1740_c6_gate.py、v1720_sparse_gate.py 与 AGENTS §0.3）
# nqMax = min(每核查询数, QM)：每核查询数 = m / bn
CASES = [
    ("c1 (D=3 f32 k32)",        3, False, 32,  75 // 20 + 1),
    ("c2 (D=2 f32 k32 seg)",    2, False, 32,   20),      # c2 m 未测 ⇒ 用 m=20 的上界样例（每核 1 条）
    ("c3 (D=2 f16 k64)",        2, True,  64,  (56130 // 40) + 1),
    ("c4 (D=2 f32 k64)",        2, False, 64,  (6000 // 40) + 1),
    ("c5 (D=3 f16 k64)",        3, True,  64,  (5100 // 40) + 1),
    ("c6 (D=2 f32 k16)",        2, False, 16,  (43264 // 40) + 1),
    ("c7 (D=2 f16 k32)",        2, True,  32,  (75 // 20) + 1),
    ("c8 (D=2 f16 k32 seg)",    2, True,  32,   20),
    ("最坏 DD=3 f32 (N>=NB)",   3, False, 64,  512),
    ("最坏 DD=3 f16 (N>=NB)",   3, True,  64,  512),
    ("最坏 DD=2 f32 (N>=NB)",   2, False, 64,  512),
    ("最坏 DD=2 f16 (N>=NB)",   2, True,  64,  512),
]

print(f"{'判题格':26s} {'NB':>5s} {'ubEnd':>8s} {'nwtot':>6s} {'WSLOT':>6s} {'wEnd':>8s} "
      f"{'余量B':>8s} {'segGate':>7s}  v1752 wEnd (Δ)")
rows, bad = [], 0
for name, DD, FP16, k, nq in CASES:
    NB = 512 if (DD == 2 and not FP16 and k < 64) else 2048
    ubEnd, nwtot = layout(DD, FP16, NB, True)
    ubEnd0, _ = layout(DD, FP16, NB, False)
    nq = min(nq, QM)
    WSLOT, wEnd, seg = wslot_for(ubEnd, nq, k)
    _, wEnd0, seg0 = wslot_for(ubEnd0, nq, k)
    margin = UB_TOTAL - wEnd
    ok = ubEnd <= GATE and wEnd <= GATE and wEnd <= UB_TOTAL
    if not ok:
        bad += 1
    print(f"{name:26s} {NB:5d} {ubEnd:8d} {nwtot:6d} {WSLOT:6d} {wEnd:8d} {margin:8d} "
          f"{'ON' if seg else 'off':>7s}  {wEnd0:8d} ({wEnd - wEnd0:+d})  "
          f"ubQ={ubEnd / GATE * 100:.1f}% wQ={wEnd / GATE * 100:.1f}%  {'OK' if ok else 'BAD'}")
    rows.append((name, ubEnd, wEnd, margin))

# c6 的精确数字（用户给的账：wEnd 155904 -> ？）
print("\n=== c6 专账（DD=2 f32 k16, NB=512, nqMax=512） ===")
for tag, wg in (("v1752", False), ("v1754", True)):
    ubEnd, nwtot = layout(2, False, 512, wg)
    WSLOT, wEnd, seg = wslot_for(ubEnd, 512, 16)
    print(f"  {tag}: ubEnd={ubEnd} nwtot={nwtot} oW0={ALIGN(ubEnd)} WSLOT={WSLOT} "
          f"wEnd={wEnd} 余量={UB_TOTAL - wEnd} (=188KB 闸余量 {GATE - wEnd})")

print(f"\nRESULT: {'PASS' if bad == 0 else 'FAIL'} (超闸 {bad} 格；闸 = 188 KiB = {GATE} B，硬件 UB = {UB_TOTAL} B)")
