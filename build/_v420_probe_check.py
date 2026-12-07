# -*- coding: utf-8 -*-
"""[v420-shapeprobe] 本地 CPU 逐元素复算：替代 _suite_vec（本包**故意**语义错，_suite_vec 必 FAIL）。

复算口径 = 判题口径：输出是 (2, m*K) 的 int64，判题**逐元素**比对，
    precision p = matched / (2*m*K)。
本包的污染 = 对每条查询 i 把第 0 槽的**两个元素**（row0 与 row1）都写成哨兵 -2。
于是：matched = 2*m*K - 2*m ⇒ p = 1 - 1/K   （m 在分母里消掉 ⇒ 直接读 K）。

三条断言：
  A1 判题口径下丢的元素数 == 2*m（与数据/半径/批数/空槽比例无关）；
  A2 p 的浮点值 == 1 - 1/K（双精度逐位可复现）；
  A3 被污染的**位置集合** == {(0, i*K), (1, i*K) : i < m}（不多不少）。

另附两个"同一发里换位置"的备用设计（只做算术复算，本包**不**启用）：
  B 只污染 row0（row1 保持原值）⇒ 丢 m 个元素 ⇒ p = 1 - 1/(2*K)
  C 只污染前 floor(m/2) 条查询的两个元素 ⇒ p = 1 - floor(m/2)/(m*K) ⇒ m*K
用法：python -X utf8 -B ops/radius/v420-shapeprobe/local_probe_check.py
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'tools'))
import radius_ref as ref            # noqa: E402  (冻结的参考实现，不修改)

POISON = -2                          # 与 radius.cpp 的 RADIUS_POISON 逐字一致
CELL = 'full-none-global-scan'       # 判题 golden 口径 = 全局全量升序扫（单批下 == closed）
CELL_SEG = 'closed-none-global-scan'  # 多批下本内核实现的是闭窗（本复算只借它当"正确基线"）


def positions(m, k, design='A', R=1024):
    """污染位置集合（(row, s) 对）。**只用 (i,k) 或绝对下标，不看批/窗/臂/数据**。"""
    pos = set()
    if design == 'A':                # 启用：每条查询第 0 槽的两个元素
        for i in range(m):
            pos.add((0, i * k))
            pos.add((1, i * k))
    elif design == 'B':              # 每条查询：只污染 row0
        for i in range(m):
            pos.add((0, i * k))
    elif design == 'C':              # 只污染前 floor(m/2) 条查询的两个元素
        for i in range(m // 2):
            pos.add((0, i * k))
            pos.add((1, i * k))
    elif design == 'D':              # 绝对前缀：row1 的前 R 个元素（与 m/K 无关）
        for s in range(R):
            pos.add((1, s))
    else:
        raise ValueError(design)
    return pos


def matched(golden, pos):
    """把 pos 上的元素换成哨兵，返回 (逐元素命中数, 污染后的输出)。"""
    out = golden.copy()
    for (r, s) in pos:
        out[r, s] = POISON
    return int(np.count_nonzero(out == golden)), out


def run(label, n, m, k, d=2, bx=1, by=None, r=1.0, dtype='f32', seed=7, ign=False,
        cell=None):
    case = ref.gen_case(seed, n=n, m=m, d=d, bx=bx, by=by, k=k, r=r,
                        ignore_same=ign, dtype=dtype)
    if cell is None:
        cell = CELL_SEG if ((case.ptr_x.size - 1) > 1 or (case.ptr_y.size - 1) > 1) else CELL
    gold = ref.golden(case, cell)
    E = m * k
    assert gold.shape == (2, E), (gold.shape, (2, E))
    rows = []
    R = 1024
    for design in ('A', 'B', 'C', 'D'):
        pos = positions(m, k, design, R)
        mt, out = matched(gold, pos)
        p = mt / (2.0 * E)
        lost = 2 * E - mt
        if design == 'A':
            want_lost, want_p = 2 * m, 1.0 - 1.0 / k
        elif design == 'B':
            want_lost, want_p = m, 1.0 - 1.0 / (2 * k)
        elif design == 'C':
            want_lost = 2 * (m // 2)
            want_p = 1.0 - (m // 2) / (float(m * k))
        else:                        # D：绝对前缀（R < E 时丢 R 个）
            want_lost = min(R, E)
            want_p = 1.0 - want_lost / (2.0 * E)
        ok = (lost == want_lost) and (abs(p - want_p) < 1e-15)
        # A3：位置集合 = 实际不等的元素集合
        bad = {(int(r_), int(s_)) for r_, s_ in zip(*np.nonzero(out != gold))}
        ok = ok and (bad == pos)
        if design == 'A':
            assert ok, (label, lost, want_lost, p, want_p, len(bad), len(pos))
        rows.append((design, lost, want_lost, p, ok))
    filled = int(np.count_nonzero(gold[0] >= 0))
    print('%-34s n=%-7d m=%-5d K=%-4d d=%d bx=%d by=%d r=%-8g  E=%-6d 空槽=%d'
          % (label, n, m, k, d, case.ptr_x.size - 1, case.ptr_y.size - 1,
             r, E, E - filled))
    for design, lost, want_lost, p, ok in rows:
        print('   design %s : 丢 %-6d (期望 %-6d)  p = %.17g   %s'
              % (design, lost, want_lost, p, 'OK' if ok else 'FAIL'))
    return rows


def main():
    print('== 本包启用的设计 A：每条查询第 0 槽的 row0+row1 ⇒ p = 1 - 1/K ==')
    cases = [
        ('单批 m=190 n=131071 K=64', dict(n=131071, m=190, k=64, d=2, r=1.0)),
        ('单批 同形状 稀疏 r=0.02', dict(n=131071, m=190, k=64, d=2, r=0.02)),
        ('单批 同形状 r=0（全空槽）', dict(n=131071, m=190, k=64, d=2, r=0.0)),
        ('多批 bx=by=2 m=40 K=32', dict(n=2048, m=40, k=32, d=2, bx=2, by=2, r=0.5)),
        ('小 m=20 n=2048 K=64', dict(n=2048, m=20, k=64, d=2, r=1.0)),
        ('小 fp16 m=20 n=2048 K=64', dict(n=2048, m=20, k=64, d=2, r=1.0, dtype='f16')),
        ('D=3 m=60 n=4096 K=64 ign', dict(n=4096, m=60, k=64, d=3, r=0.3, ign=True)),
    ]
    allok = True
    for label, kw in cases:
        rows = run(label, **kw)
        allok = allok and all(r[4] for r in rows)
    print('\nRESULT:', 'ALL OK' if allok else 'FAIL')
    return 0 if allok else 1


if __name__ == '__main__':
    sys.exit(main())
