# -*- coding: utf-8 -*-
"""把 v234 的 kernel 复制到 build/ 并插入 printf，用来在本地 case04 上看清执行路径。

只在 build/ 下使用：包里的 kernel 一个字符都不动。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v234-localslot', 'op_kernel', 'radius.cpp')
DST = os.path.join(ROOT, 'build', '_v234_dbg_k.cpp')

t = open(SRC, encoding='utf-8', newline='').read()

# 1) 函数入口打印参数
old = """    if (a.q1 > a.q0 && a.k > 0) {"""
new = """    printf("[dbg] q0=%lld q1=%lld k=%lld m=%lld n=%lld bx=%lld by=%lld seg=%d ign=%d r2=%g\\n",
           (long long)a.q0, (long long)a.q1, (long long)a.k, (long long)a.m, (long long)a.n,
           (long long)a.bx, (long long)a.by, (int)a.seg, (int)a.ignSame, (double)a.r2);
    if (a.q1 > a.q0 && a.k > 0) {"""
assert t.count(old) == 1
t = t.replace(old, new)

# 2) 每个查询打印命中数（在 RadiusScanQuery 的收尾填充处）
old2 = """radius_done:
    // C6: 未命中槽位必须是 (-1, -1)"""
new2 = """radius_done:
    printf("[dbg] i=%lld slot=%lld cnt=%lld\\n", (long long)i, (long long)slot, (long long)cnt);
    // C6: 未命中槽位必须是 (-1, -1)"""
assert t.count(old2) == 1
t = t.replace(old2, new2)

open(DST, 'w', encoding='utf-8', newline='\n').write(t)
print('wrote', DST, len(t), 'chars')
sys.exit(0)
