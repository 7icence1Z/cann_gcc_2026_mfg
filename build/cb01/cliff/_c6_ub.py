# -*- coding: utf-8 -*-
"""`v940-c2vec` 的 `RadiusGridScan` UB 静态布局逐字节复算（回答「能不能整批次铺 `i` 平面」）。

公式**逐行**抄自 `ops/radius/v940-c2vec/op_kernel/radius.cpp` L958–L991（`NRC_GM_PLANE = 0`，
见 L878）；`QM = GRID_QMAX = 512`（L850）、`WSLOT = WCHUNK = 4096`（L980–L981）、
闸门 188 KB = 192512 B（L989 / L991）。

用途：① 回答「c6 上 wEnd 是多少、还剩多少 UB」；② 回答「整批次（m·kk 个 int64）铺 `i` 平面放得下吗」；
③ 给出每个格子 `wOK` 与「攒批臂覆盖到的最大 m」。**这不是实测**，是把内核里的算术原样重放。
"""
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
QM = 512
WSLOT = WCHUNK = 4096
GATE = 188 * 1024          # L989 / L991
NRC_GM_PLANE = 0           # L878


def a64(x):
    return (x + 63) & ~63


def layout(NB, DD, FP16):
    cur = 0
    lv_mk = ((NB // 8 + 32) + 31) // 32 * 32          # L960
    o_mk = cur; cur = a64(cur + lv_mk)                # L961
    o_c0 = cur; cur = a64(cur + NB * 4)               # L962
    o_c1 = cur; cur = a64(cur + NB * 4)               # L963
    o_c2 = cur; cur = a64(cur + (NB if DD == 3 else 1) * 4)   # L964
    o_d2 = cur; cur = a64(cur + NB * 4)               # L965
    o_tt = cur; cur = a64(cur + NB * 4)               # L966
    o_ix = cur; cur = a64(cur + (0 if NRC_GM_PLANE else NB * 4))       # L967
    o_ixb = cur; cur = a64(cur + (0 if NRC_GM_PLANE else NB * 4))      # L969
    o_raw = cur; cur = a64(cur + (0 if NRC_GM_PLANE else NB * DD * 4))  # L970
    o_rawh = cur; cur = a64(cur + ((NB * DD * 2) if (FP16 and not NRC_GM_PLANE) else 0))  # L973
    o_qy0 = cur; cur = a64(cur + QM * 4)              # L974
    o_qy1 = cur; cur = a64(cur + QM * 4)              # L975
    o_qy2 = cur; cur = a64(cur + (QM if DD == 3 else 1) * 4)   # L976
    o_qct = cur; cur = a64(cur + QM * 4)              # L977
    o_qfl = cur; cur = a64(cur + QM * 4)              # L978
    ub_end = cur                                       # L979
    o_w0 = a64(ub_end)                                 # L982
    o_w1 = o_w0 + WSLOT * 8                            # L983
    w_end = o_w1 + WSLOT * 8                           # L984
    return dict(lv_mk=lv_mk, o_mk=o_mk, o_c0=o_c0, o_c1=o_c1, o_c2=o_c2, o_d2=o_d2,
                o_tt=o_tt, o_ix=o_ix, o_ixb=o_ixb, o_raw=o_raw, o_rawh=o_rawh,
                o_qy0=o_qy0, o_qy1=o_qy1, o_qy2=o_qy2, o_qct=o_qct, o_qfl=o_qfl,
                ub_end=ub_end, o_w0=o_w0, o_w1=o_w1, w_end=w_end,
                hard_ok=(ub_end <= GATE), wOK=(w_end <= GATE))


def main():
    print('== UB 静态布局复算（v940 L958–L991，NRC_GM_PLANE=0, QM=512, WSLOT=4096, 闸=192512 B）==')
    print('')
    print('  %-6s %-3s %-4s %8s %8s %8s %8s %10s %6s %6s'
          % ('NB', 'DD', 'f16', 'ubEnd', 'oW0', 'oW1', 'wEnd', 'headroom', 'hard', 'wOK'))
    rows = []
    for NB, DD, F in ((512, 2, False), (2048, 2, False), (2048, 2, True), (2048, 3, False), (2048, 3, True)):
        L = layout(NB, DD, F)
        rows.append((NB, DD, F, L))
        print('  %-6d %-3d %-4s %8d %8d %8d %8d %10d %6s %6s'
              % (NB, DD, 'yes' if F else 'no', L['ub_end'], L['o_w0'], L['o_w1'], L['w_end'],
                 GATE - L['w_end'], 'OK' if L['hard_ok'] else 'FALSE', 'OK' if L['wOK'] else 'off'))
    print('')
    print('  闸门 188 KB = %d B；`headroom` = 闸 − wEnd = 攒批缓冲之后**还剩多少 UB**。' % GATE)
    print('')
    print('== 整批次铺 `i` 平面需要多少 UB（`m·kk` 个 int64 = 8·m·kk B，另需 int32 中转 m·kk·4 B）==')
    for NB, DD, F, L in rows:
        hr = GATE - L['w_end']
        print('  NB=%-5d DD=%d f16=%d  headroom=%7d B ⇒ 只放 int64 平面: m·kk <= %6d；'
              '加 int32 中转: m·kk <= %6d'
              % (NB, DD, F, hr, hr // 8, hr // 12))
    print('')
    print('== 攒批臂（`bs`）覆盖到的最大 m（逐核 nq·kk <= WSLOT=4096 且 a0/b0 全包住）==')
    print('  判题机核数：c3/c4/c5/c6 = 40，c1/c2/c7/c8 = 20（AGENTS §4(b)）')
    print('')
    print('  %-4s %-4s %-4s %10s %10s %12s %12s'
          % ('格子', 'bn', 'k', 'nq上限', 'm上限', 'int64 面 m·kk', '可用 B(8·m·kk)'))
    cells = [('c1', 20, 8), ('c1', 20, 64), ('c2', 20, 16), ('c2', 20, 32),
             ('c3', 40, 64), ('c7', 20, 32), ('c8', 20, 8),
             ('c6', 40, 8), ('c6', 40, 16), ('c6', 40, 32), ('c6', 40, 48), ('c6', 40, 63)]
    for nm, bn, k in cells:
        nq_max = WSLOT // k
        m_max = nq_max * bn
        print('  %-4s %-4d %-4d %10d %10d %12d %12d'
              % (nm, bn, k, nq_max, m_max, m_max * k, 8 * m_max * k))
    print('')
    print('读法：`m上限` = 该 k 下攒批臂还能覆盖的查询数上限；超过它 `bs=false` ⇒ `i` 平面一律走')
    print('`RadiusPut` 的 GM 标量存（父包原路），本轮 `v1600` 的机制**结构性不覆盖**。')


main()
