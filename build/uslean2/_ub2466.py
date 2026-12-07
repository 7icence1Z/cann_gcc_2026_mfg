# -*- coding: utf-8 -*-
"""`RadiusGridScan` 的 UB 布局复算（逐行照抄 L830-854，用来定 QM 的 UB 上限）。

判据：`ubEnd <= 188 KB`（L853 否则 return false ⇒ 整格退回标量链）；
      `wEnd = ubEnd + WSLOT*8*2 <= 188 KB`（L854 `wOK` ⇒ 否则 `bs` 假 ⇒ 攒批落盘关闭）。
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
UB = 188 * 1024


def layout(DD, FP16, NB, QM, NRC=0):
    cur = 0
    def al(n, a=64):
        return (n + a - 1) // a * a
    LV_MK = (((NB // 8) + 32) + 31) // 32 * 32
    cur = cur + LV_MK; cur = al(cur)
    for _ in range(2):                        # C0 C1
        cur = al(cur + NB * 4)
    cur = al(cur + ((NB if DD == 3 else 1) * 4))     # C2
    for _ in range(2):                        # D2 TT
        cur = al(cur + NB * 4)
    cur = al(cur + NB * 4)                    # IX
    cur = al(cur + (0 if NRC else NB * 4))    # IXB
    cur = al(cur + (0 if NRC else NB * DD * 4))      # RAW
    cur = al(cur + ((NB * DD * 2) if (FP16 and not NRC) else 0))   # RAWH
    cur = al(cur + QM * 4)                    # QY0
    cur = al(cur + QM * 4)                    # QY1
    cur = al(cur + ((QM if DD == 3 else 1) * 4))   # QY2
    cur = al(cur + QM * 4)                    # QCT
    cur = al(cur + QM * 4)                    # QFL
    ubEnd = cur
    wEnd = ((ubEnd + 63) // 64 * 64) + 4096 * 8 * 2
    return ubEnd, wEnd


print('== c3 形状：DD=2 FP16 NB=2048 ==')
for QM in (512, 1024, 2048, 3072, 4096):
    u, w = layout(2, True, 2048, QM)
    print('  QM=%5d  ubEnd=%7d (%5.1f KB)  wEnd=%7d (%5.1f KB)  '
          'ubEndOK=%s  sink(wOK)=%s'
          % (QM, u, u / 1024.0, w, w / 1024.0, u <= UB, w <= UB))

print('== 参照：其余格保持 QM=512 ==')
for nm, (DD, F, NB) in {'c1/c7 fp16 D3': (3, True, 2048),
                        'c2/c8 fp32 D2': (2, False, 2048),
                        'c6 fp32 D2 k<64': (2, False, 512)}.items():
    u, w = layout(DD, F, NB, 512)
    print('  %-16s ubEnd=%7d wEnd=%7d  两门=%s' % (nm, u, w, (u <= UB, w <= UB)))

print('== 顺带：若 NB 抬到 4096（**本炮不许动**，只为给 #181 报价）==')
for QM in (256, 512):
    u, w = layout(2, True, 4096, QM)
    print('  NB=4096 QM=%4d ubEnd=%7d (%5.1f KB) wEnd=%7d sink=%s'
          % (QM, u, u / 1024.0, w, w <= UB))
for QM in (128, 256):
    u, w = layout(2, True, 4096, QM, NRC=1)
    print('  NB=4096 QM=%4d NRC=1 ubEnd=%7d (%5.1f KB) wEnd=%7d sink=%s'
          % (QM, u, u / 1024.0, w, w <= UB))
