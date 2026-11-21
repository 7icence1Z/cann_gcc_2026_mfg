# -*- coding: utf-8 -*-
"""临时探针 2：在 RadiusGridScan 入口与 chunk 循环前各插一条 fprintf，确认崩溃点是否在预铺之前。
用完必须重跑 mk465.py。"""
import io

p = 'ops/radius/v465-row0dma/op_kernel/radius.cpp'
s = io.open(p, encoding='utf-8', newline='').read()

anchor = '    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512'
assert s.count(anchor) == 1
s = s.replace(anchor, '    fprintf(stderr, "GS-IN DD=%d FP16=%d k=%ld m=%ld n=%ld\\n", (int)DD, (int)FP16,'
                       ' (long)a.k, (long)a.m, (long)a.n);\n' + anchor)

anchor2 = '    // ===== [v465 · 本包唯一变量] row0（查询号列）'
assert s.count(anchor2) == 1
s = s.replace(anchor2, '    fprintf(stderr, "GS-BEFORE-PRE ubEnd=%u\\n", (unsigned)ubEnd);\n' + anchor2)

io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('probes2 in', len(s))
