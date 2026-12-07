#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v1932 容量模型核算：内核式 bbox/NS → 每格/每行点数 → 8 对齐后的真实占用 vs TCAP/JRCAP。

用途：回答「G13 候选容量闸到底会在哪些 (n, NS, 密度) 上把手臂整核退回去」，
      并给出**与数据无关**的 NS 上限（`NC` 只由 NS 定，最坏填充 = 7·NC）。
用法： python -X utf8 -B build/v1932_sort32/cap_geo_v1932.py [用例名子串...]
"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import test_v1932_sort32 as T          # noqa: E402

TCAP = 8192 + 4 * 1156      # 12816：idP 平面元素数（与手臂常量同式）
JRCAP = 10400               # 行压实平面元素数
LANES = 128


def bucket(v, mn, inv, nsm1):
    t = (v - mn) * inv
    if t < 0.0:
        t = 0.0
    if t > nsm1:
        t = nsm1
    return int(math.floor(float(np.float32(t))))


def one(case, name):
    n, m, d, k, B = T.dims(case)
    x = np.asarray(case.x, dtype=np.float64)
    r = float(case.r)
    stp = max(1, n >> 6)
    xs = x[0:n:stp, 0][:64]
    ys = x[0:n:stp, 1][:64]
    xmn0, xmx0 = xs.min(), xs.max()
    ymn0, ymx0 = ys.min(), ys.max()
    mx, my = (xmn0 + xmx0) * 0.5, (ymn0 + ymx0) * 0.5
    sx, sy = (xmx0 - xmn0) * 1.06, (ymx0 - ymn0) * 1.06
    xmn, ymn = mx - sx * 0.5, my - sy * 0.5
    want = 3.0 * math.sqrt(float(n)) / 8.0
    NS = int(math.floor(want))
    if want > NS:
        NS += 1
    NS = max(3, min(34, NS))
    if r > 0 and sx > 0 and sy > 0:
        NS = max(3, min(NS, int(min(sx, sy) / r)))
    if NS < 3:
        return None
    invx, invy = (float(NS)) / sx, (float(NS)) / sy
    nsm1 = float(NS - 1)
    NC = NS * NS
    cnt = [0] * NC
    row = [0] * NS
    for j in range(n):
        bx = bucket(float(x[j, 0]), xmn, invx, nsm1)
        by = bucket(float(x[j, 1]), ymn, invy, nsm1)
        cnt[by * NS + bx] += 1
        row[by] += 1
    cells = sum((c + 7) & ~7 for c in cnt)
    # 行压实：行内按 x 再分块，每块 <=1024 点（QCH），块首 8 对齐 ⇒ 每块 ≤7 填充
    rows = 0
    for rr in range(NS):
        c = row[rr]
        nch = (c + 1023) // 1024
        rows += c + 7 * max(1, nch)
    fits = cells + LANES <= TCAP
    return dict(name=name, n=n, m=m, k=k, r=r, NS=NS, NC=NC, cells=cells,
                worst=n + 7 * NC, rows=rows, jrfit=rows <= JRCAP, fits=fits,
                maxcell=max(cnt), rowmax=max(row))


def main():
    pats = sys.argv[1:]
    rows = []
    for it in T.matrix() + T.frozen():
        if pats and not any(p in it['name'] for p in pats):
            continue
        st = one(it['case'], it['name'])
        if st:
            rows.append(st)
    print('%-24s %6s %5s %4s %6s %6s %7s %6s %7s %5s'
          % ('case', 'n', 'm', 'NS', 'NC', 'cells', 'worst', 'TCAP?', 'rows', 'JR?'))
    for s in rows:
        print('%-24s %6d %5d %4d %6d %6d %7d %6s %7d %5s'
              % (s['name'][:24], s['n'], s['m'], s['NS'], s['NC'], s['cells'],
                 s['worst'], 'ok' if s['fits'] else 'OVER', s['rows'],
                 'ok' if s['jrfit'] else 'OVER'))
    print('\n结论：8 对齐后的真实占用 = Σ roundup8(每格点数)（实测用 cells 列）；'
          '与数据无关的最坏上界 = n + 7·NC ≤ %d 要求 NC ≤ %d（NS ≤ %d）。'
          % (TCAP - LANES, (TCAP - LANES - 8192) // 7, int(math.isqrt((TCAP - LANES - 8192) // 7))))


if __name__ == '__main__':
    main()
