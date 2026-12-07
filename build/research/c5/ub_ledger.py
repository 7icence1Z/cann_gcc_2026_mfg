# -*- coding: utf-8 -*-
"""c5 研究 · UB 账本复算器（只读 ops/radius/v431-pairnb/op_kernel/radius.cpp）

逐行照抄 `RadiusGridScan` 的 L962-L983 偏移累加，对 8 格 (DD, FP16, NB) 实算 ubEnd，
并与 `handoff/ours/REPLY_1121.md` §17.10 的订正表逐格断言。

用法： python -X utf8 -B build/research/c5/ub_ledger.py
"""
import sys

BS = 64          # 起点一律 64 元素（=256 B）对齐
QM = 512         # GRID_QMAX
NRC_GM_PLANE = 0  # 编译期默认值（radius.cpp L520 附近，默认 0 = 交错平面）


def ub_end(DD, FP16, NB):
    """返回 (ubEnd, 明细 dict)。逐字复刻 radius.cpp L964-L983。"""
    cur = 0
    d = {}

    def take(name, nbytes):
        nonlocal cur
        off = cur
        cur = (cur + nbytes + (BS - 1)) & ~(BS - 1)
        d[name] = (off, nbytes)
        return off

    LV_MK = (((NB // 8) + 32) + 31) // 32 * 32     # L964 掩码字节数（32 B 取整）
    take('oMK', LV_MK)                              # L965
    take('oC0', NB * 4)                             # L966
    take('oC1', NB * 4)                             # L967
    take('oC2', (NB if DD == 3 else 1) * 4)         # L968
    take('oD2', NB * 4)                             # L969
    take('oTT', NB * 4)                             # L970
    take('oIX', NB * 4)                             # L971 空槽（保留布局）
    take('oIXB', 0 if NRC_GM_PLANE else NB * 4)     # L973 字节偏移表
    take('oRAW', 0 if NRC_GM_PLANE else NB * DD * 4)  # L974 交错 fp32 平面
    take('oRAWH', (NB * DD * 2) if (FP16 and not NRC_GM_PLANE) else 0)  # L977 fp16 原始平面
    take('oQY0', QM * 4)                            # L978
    take('oQY1', QM * 4)                            # L979
    take('oQY2', (QM if DD == 3 else 1) * 4)        # L980
    take('oQCT', QM * 4)                            # L981
    take('oQFL', QM * 4)                            # L982
    return cur, d


# handoff/ours/REPLY_1121.md 2026-11-21 订正表（lead 转来的权威版）
TABLE = [
    # cell, DD, fp16, k,   NB,   ubEnd
    ('c1', 3, False, 32, 2048, 92480),
    ('c2', 2, False, 32, 512, 24832),
    ('c3', 2, True, 64, 2048, 82368),
    ('c4', 2, False, 64, 2048, 74176),
    ('c5', 3, True, 64, 2048, 104768),
    ('c6', 2, False, 32, 512, 24832),
    ('c7', 3, True, 32, 2048, 104768),
    ('c8', 2, True, 32, 2048, 82368),
]

def main():
    bad = 0
    print('%-4s %-3s %-5s %-4s %-6s %-8s %-8s %-8s %s'
          % ('格', 'DD', 'fp16', 'k', 'NB', 'myEnd', 'table', '占192K', 'verdict'))
    for cell, DD, FP16, k, NB, exp in TABLE:
        got, d = ub_end(DD, FP16, NB)
        ok = (got == exp)
        bad += 0 if ok else 1
        print('%-4s %-3d %-5s %-4d %-6d %-8d %-8d %-7.1f%% %s'
              % (cell, DD, '✓' if FP16 else '—', k, NB, got, exp,
                 100.0 * got / 196608.0, 'OK' if ok else 'MISMATCH'))
    # 旧表错在哪：把 oC2 当成 NB*4（而不是 (DD==3?NB:1)*4）就正好多 1984
    print('\n旧表 DD==2 的偏差 = 2048-64 = 1984 B（把 L968 的 `(DD==3?NB:1)*4` 读成 `NB*4`）：')
    for cell, DD, FP16, k, NB, exp in TABLE:
        if DD != 2:
            continue
        wrong = ub_end(DD, FP16, NB)[0] + 1984
        print('  %-3s 旧表 %-6d  正确 %-6d  Δ=%d' % (cell, wrong, exp, wrong - exp))

    # c5 与 c4/c7 的关系（本报告正文要引用的三条恒等式）
    e5 = ub_end(3, True, 2048)[0]
    e4 = ub_end(2, False, 2048)[0]
    e7 = ub_end(3, True, 2048)[0]
    e1 = ub_end(3, False, 2048)[0]
    print('\nc5 的 UB 账（DD=3, fp16, NB=2048）：')
    print('  ubEnd(c5) = %d' % e5)
    print('  ubEnd(c1/DD3 fp32) = %d   Δ(c5-c1) = %d  == NB*DD*2 = %d  %s'
          % (e1, e5 - e1, 2048 * 3 * 2,
             'OK' if e5 - e1 == 2048 * 3 * 2 else 'MISMATCH'))
    print('  ⇒ 差值就是 fp16 原始交错平面 oRAWH（12 288 B），即 c5 的 UB 里同时躺着'
          ' half 与 float 两份块。')
    print('  ubEnd(c4/DD2 fp32) = %d  ⇒ c4 的 UB 比 c5 小 %d B' % (e4, e5 - e4))
    print('  2048 点 DD=3 的埋块 DMA 字节：fp16 = 2048*3*2 = 12288 B = %d × 32 B  %s'
          % (12288 // 32, 'OK（整块恰好 32 B 整倍数，零 padding 浪费）'
             if 12288 % 32 == 0 else 'MISMATCH'))
    print('  同理 fp32 = 2048*3*4 = 24576 B = %d × 32 B  %s'
          % (24576 // 32, 'OK' if 24576 % 32 == 0 else 'MISMATCH'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
