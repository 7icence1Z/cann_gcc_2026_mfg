# -*- coding: utf-8 -*-
"""v2572-yub2 UB 预算复算：父包 v2571-yub / 祖包 v2564-nettabcap / 本包 v2572-yub2。

只复算 RadiusGridScan<DD,FP16> 里的分配链（layout 从上到下逐行照抄源码）。
输出每一配置的 ubEnd / oW0 / wEnd，并判 oW0 是否移动。
用法： python -X utf8 -B build/yub2/ub_budget.py
"""
import sys

QM = 512
WSLOT = 4096
AL = 63
UBLIM = 188 * 1024


def al(x):
    return (x + AL) & ~AL


def parent(NB, DD, FP16, GM):
    cur = 0
    lv = (((NB // 8) + 32) + 31) // 32 * 32
    cur = al(cur + lv)                 # oMK
    cur = al(cur + NB * 4)             # oC0
    cur = al(cur + NB * 4)             # oC1
    cur = al(cur + (DD == 3 and NB or 1) * 4)   # oC2
    cur = al(cur + NB * 4)             # oD2
    cur = al(cur + NB * 4)             # oTT
    cur = al(cur + NB * 4)             # oIX
    cur = al(cur + (0 if GM else NB * 4))       # oIXB
    cur = al(cur + (0 if GM else NB * DD * 4))  # oRAW
    cur = al(cur + (NB * DD * 2 if (FP16 and not GM) else 0))  # oRAWH
    cur = al(cur + QM * 4)             # oQY0
    cur = al(cur + QM * 4)             # oQY1
    cur = al(cur + (DD == 3 and QM or 1) * 4)   # oQY2
    cur = al(cur + QM * 4)             # oQCT
    cur = al(cur + QM * 4)             # oQFL
    cur = al(cur + (QM * DD + 16) * 4)          # oQYB
    cur = al(cur + ((QM * DD + 16) * 2 if FP16 else 0))  # oQYBH
    return cur


def v2564(NB, DD, FP16, GM):
    cur = 0
    lv = (((NB // 8) + 32) + 31) // 32 * 32
    cur = al(cur + lv)
    cur = al(cur + NB * 4)
    cur = al(cur + NB * 4)
    cur = al(cur + (DD == 3 and NB or 1) * 4)
    cur = al(cur + NB * 4)
    cur = al(cur + NB * 4)
    cur = al(cur + NB * 4)
    cur = al(cur + NB * 4)
    cur = al(cur + NB * DD * 4)
    cur = al(cur + (NB * DD * 2 if FP16 else 0))
    cur = al(cur + QM * 4)             # oQY0
    cur = al(cur + QM * 4)             # oQY1
    cur = al(cur + (DD == 3 and QM or 1) * 4)
    cur = al(cur + QM * 4)             # oQCT
    cur = al(cur + QM * 4)             # oQFL
    return cur


def new(NB, DD, FP16, GM):
    cur = 0
    lv = (((NB // 8) + 32) + 31) // 32 * 32
    cur = al(cur + lv)
    cur = al(cur + NB * 4)
    cur = al(cur + NB * 4)
    cur = al(cur + (DD == 3 and NB or 1) * 4)
    cur = al(cur + NB * 4)
    cur = al(cur + NB * 4)
    cur = al(cur + NB * 4)
    cur = al(cur + (0 if GM else NB * 4))
    cur = al(cur + (0 if GM else NB * DD * 4))
    cur = al(cur + (NB * DD * 2 if (FP16 and not GM) else 0))
    cur = al(cur + (QM * DD + 16) * 4)          # oQY0 兼任 qyb
    cur = al(cur + QM * 4)             # oQCT
    cur = al(cur + QM * 4)             # oQFL
    if GM:                                      # 无 raw 平面 ⇒ qybh 只能真分配
        cur = al(cur + ((QM * DD + 16) * 2 if FP16 else 0))
    return cur


def row(NB, DD, FP16, GM):
    p = parent(NB, DD, FP16, GM)
    n = new(NB, DD, FP16, GM)
    v = v2564(NB, DD, FP16, GM)
    pw = al(p)
    nw = al(n)
    return dict(NB=NB, DD=DD, FP16=FP16, GM=GM, v2564=v, parent=p, new=n,
                dparent=n - p, dv2564=n - v, oW0p=pw, oW0n=nw,
                moved='YES' if pw != nw else 'no',
                wEnd=nw + 2 * WSLOT * 8, wOK=(nw + 2 * WSLOT * 8) <= UBLIM)


def main():
    cells = [
        ('c1', 2048, 3, 0), ('c2', 2048, 2, 0), ('c3', 2048, 2, 1),
        ('c4', 2048, 2, 0), ('c5', 2048, 3, 1), ('c6', 512, 2, 0),
        ('c7', 2048, 3, 1), ('c8', 2048, 2, 1),
    ]
    print('== 判题 8 格映射（GM=0）==')
    print('cell  NB   DD FP16 | v2564ub v2571ub v2572ub | Δvs父   Δvs祖 | oW0父    oW0新   移? | wEnd新  wOK')
    for nm, NB, DD, F in cells:
        r = row(NB, DD, bool(F), False)
        print('%-5s %-4d %d  %d    | %7d %7d %7d | %+6d %+6d | %7d %7d %-3s | %6d %s' % (
            nm, NB, DD, F, r['v2564'], r['parent'], r['new'], r['dparent'], r['dv2564'],
            r['oW0p'], r['oW0n'], r['moved'], r['wEnd'], 'OK' if r['wOK'] else 'OVER'))
    print('')
    print('== 全配置矩阵（含 NRC_GM_PLANE=1 死配置）==')
    print('DD FP16 GM  NB   | v2564ub v2571ub v2572ub | Δvs父   Δvs祖 | 移? | wEnd新')
    for GM in (0, 1):
        for DD in (2, 3):
            for F in (0, 1):
                for NB in (2048, 512):
                    if NB == 512 and not (DD == 2 and F == 0):
                        continue   # NB=512 只在 c6 条件出现
                    r = row(NB, DD, bool(F), bool(GM))
                    print('%d  %d    %d   %-4d | %7d %7d %7d | %+6d %+6d | %-3s | %6d' % (
                        DD, F, GM, NB, r['v2564'], r['parent'], r['new'],
                        r['dparent'], r['dv2564'], r['moved'], r['wEnd']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
