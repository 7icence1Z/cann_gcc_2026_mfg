# -*- coding: utf-8 -*-
"""v2328-us4-b10 的**专项**验证：`bn=10` 下 `m=75 / k=32 / D=3` 的端到端对拍 + 分区自检。

为什么单开这一发：
  AGENTS §9 ⑳ —— 34 用例门禁全是 `bn=1`（或 bn=40），而本包改的正是**每核查询数**（`cap` 20→10）。
  `bn=1` 下 `q0=0,q1=75`，`cap` 这个旋钮**一次都不生效** ⇒ 34/34 全绿对本包的机制零覆盖。
  本脚本用判题拓扑 `bn=10` 真跑，并要求：
    ① 逐字节 == golden（diff == 0）
    ② `Σnq == 75`
    ③ **0 空核**（每个核都拿到 7 或 8 条）
  另外把父包的 `bn=19`（v2098 的 bstar）与 `bn=1` 也跑一遍，确认分区改变没有改坏语义。

用法: python -X utf8 -B build/v2328_b10_case.py [包名]
"""
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))

import run_suite as rs          # noqa: E402
import v2325_us_tu as U         # noqa: E402  （µs key 的 TU 构造器，复用，不重写）

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2328-us4-b10'
M, N, D, K = 75, 1025, 3, 32


def part(m, bn, small_us=True):
    """kernel `Process` 的分区，逐字复刻（L5151–5152：SMALL_US 走 int32 除法）。"""
    out = []
    for bid in range(bn):
        if small_us:
            q0 = (M * bid) // bn
            q1 = (M * (bid + 1)) // bn
        else:
            q0 = (m * bid) // bn
            q1 = (m * (bid + 1)) // bn
        out.append((q0, q1))
    return out


def show(m, bn):
    ps = part(m, bn)
    nqs = [b - a for a, b in ps]
    empty = sum(1 for x in nqs if x <= 0)
    print('  bn=%-3d 每核 nq = %-46s Σ=%d  空核=%d  max=%d'
          % (bn, str(nqs), sum(nqs), empty, max(nqs)))
    return sum(nqs), empty, max(nqs)


def main():
    print('=' * 100)
    print('[v2328 专项] 包 %s   shape: n=%d m=%d d=%d k=%d  （ck1/c7 的 m=75、k=32）' % (PKG, N, M, D, K))
    print('=' * 100)
    print('分区自检（kernel L5151：q0 = (int32)(m*bid)/(int32)bn）:')
    ok_part = True
    for bn in (1, 10, 19, 40):
        s, e, mx = show(M, bn)
        if e != 0 or s != M:
            ok_part = False
    print('  ⇒ Σnq==75 且 0 空核: %s' % ('PASS' if ok_part else 'FAIL'))
    print('  ⚠️ SmallDirect 的 `nq > 16 ⇒ return false` 上限（kernel L2152）：')
    for bn in (10, 19):
        nqs = [b - a for a, b in part(M, bn)]
        print('     bn=%-3d max nq=%d  (薄路径上限 16)' % (bn, max(nqs)))

    exe, cdt = U.build_exe_us(PKG)
    print('\nµs key 编译: OK  %.2f s  (%s)' % (cdt, os.path.basename(exe)))

    okall = ok_part
    for dt, half in (('f32', 400), ('f16', 400)):
        c = rs.ab.case_of('v2328-b10-d3k32-%s' % dt, N, M, D, K, 6.0,
                          ign=False, dtype=dt, seed=(zlib.crc32(dt.encode()) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=half)[1]
        for bn in (1, 10, 19, 40):
            if bn > M:
                continue
            out = os.path.join(rs.OUTD, 'b10_%s_b%d.txt' % (dt, bn))
            raw, err = rs.ab.run(exe, c, out, bn)
            if raw is None:
                print('  %-4s bn=%-3d CRASH  %s' % (dt, bn, (err or '')[-200:]))
                okall = False
                continue
            ok, msg, det = rs.cmp_gold(raw, c)
            print('  %-4s bn=%-3d %-5s %s%s' % (dt, bn, 'PASS' if ok else 'FAIL', msg,
                                                ('  ' + det) if det else ''))
            okall = okall and ok
    print('')
    print('RESULT: %s' % ('PASS' if okall else 'FAIL'))
    return 0 if okall else 1


sys.exit(main())
