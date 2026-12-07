# -*- coding: utf-8 -*-
"""v2570-qtilewide : RadiusGridScan 的 UB 布局复算器（纯算术，无 NPU 依赖）。

用途：给「Q×NB 矩阵臂」与「Q×D 批载臂」算 ubEnd / wEnd / 距硬上限的距离。
判据与 kernel 内 L853/L854 逐字一致： ubEnd <= 188*1024 才不 return false； wEnd <= 188*1024 才 wOK。
本脚本的旧布局列已与 v1400-qyplane/NOTES.md 的 _ubcalc.py 表逐字节吻合（D=3 fp32 92480 / fp16 104768）。

    python -X utf8 -B build/qtilewide/ub_budget.py
"""
QM = 512
WSLOT = 4096
UB = 188 * 1024          # 192512


def al(x):
    return (x + 63) & ~63


def layout(DD, FP16, NB, mat_q=0, mat_nb=0, ybulk=False):
    """mat_q/mat_nb>0 => 额外铺一个 mat_q x mat_nb 的 fp32 矩阵（64-lane 查询矩阵臂）。"""
    cur = 0
    LV = (((NB // 8) + 32) + 31) // 32 * 32
    cur = al(cur + LV)                        # oMK
    cur = al(cur + NB * 4)                    # oC0
    cur = al(cur + NB * 4)                    # oC1
    cur = al(cur + (NB if DD == 3 else 1) * 4)   # oC2
    cur = al(cur + NB * 4)                    # oD2
    cur = al(cur + NB * 4)                    # oTT (= sel)
    cur = al(cur + NB * 4)                    # oIX (= pmsk)
    cur = al(cur + NB * 4)                    # oIXB
    cur = al(cur + NB * DD * 4)               # oRAW
    cur = al(cur + (NB * DD * 2 if FP16 else 0))  # oRAWH
    cur = al(cur + QM * 4)                    # oQY0
    cur = al(cur + QM * 4)                    # oQY1
    cur = al(cur + (QM if DD == 3 else 1) * 4)   # oQY2
    cur = al(cur + QM * 4)                    # oQCT
    cur = al(cur + QM * 4)                    # oQFL
    if ybulk:
        cur = al(cur + (QM * DD + 16) * 4)             # oQYB
        cur = al(cur + ((QM * DD + 16) * 2 if FP16 else 0))  # oQYBH
    if mat_q:
        cur = al(cur + mat_q * mat_nb * 4)     # 查询矩阵
    ubEnd = cur
    oW0 = al(ubEnd)
    wEnd = oW0 + 2 * WSLOT * 8
    return ubEnd, wEnd, ubEnd <= UB, wEnd <= UB


CASES = [("D=2 fp32 NB=2048", 2, False, 2048), ("D=2 fp16 NB=2048", 2, True, 2048),
         ("D=3 fp32 NB=2048", 3, False, 2048), ("D=3 fp16 NB=2048", 3, True, 2048),
         ("D=2 fp32 NB=512 ", 2, False, 512)]

if __name__ == "__main__":
    print("硬上限 188*1024 = %d B；W 槽 = %d B\n" % (UB, 2 * WSLOT * 8))
    print("== 现有（父包 v2564）==" % ())
    for tag, DD, F, NB in CASES:
        u, w, ok1, ok2 = layout(DD, F, NB)
        print("  %-16s ubEnd=%7d  wEnd=%7d  ubOK=%s wOK=%s" % (tag, u, w, ok1, ok2))
    print("\n== + y 批载槽（PATCH_DESIGN §1）==")
    for tag, DD, F, NB in CASES:
        u0, w0, _, _ = layout(DD, F, NB)
        u, w, ok1, ok2 = layout(DD, F, NB, ybulk=True)
        print("  %-16s ubEnd %7d -> %7d (+%5d)  wEnd=%7d  head=%6d  ok=%s"
              % (tag, u0, u, u - u0, w, UB - w, ok1 and ok2))
    print("\n== + Q x NB 查询矩阵（64-lane 臂；c1 余量 = %d B）==" % (UB - 92480 - 2 * WSLOT * 8))
    for q, nb in ((64, 2048), (16, 2048), (4, 2048), (16, 512), (64, 512), (64, 128)):
        u, w, ok1, ok2 = layout(3, False, 2048, mat_q=q, mat_nb=nb)
        print("  Q=%3d NB=%4d  矩阵=%7d B  ubEnd=%7d  ok=%s" % (q, nb, q * nb * 4, u, ok1 and ok2))
