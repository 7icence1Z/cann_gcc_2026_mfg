# -*- coding: utf-8 -*-
"""统计一个输出文件的行质量（每行 k 个槽里有多少命中）。用法: stat_out.py <file> <k>"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
p, k = sys.argv[1], int(sys.argv[2])
with io.open(p, encoding='utf-8') as f:
    t = f.read().split()
E = int(t[0])
o0 = [int(x) for x in t[1:1 + E]]
m = E // k
full = 0
zero = 0
tot = 0
hist = {}
for r in range(m):
    row = o0[r * k:(r + 1) * k]
    h = sum(1 for v in row if v >= 0)
    tot += h
    hist[h] = hist.get(h, 0) + 1
    if h == k:
        full += 1
    if h == 0:
        zero += 1
print('rows=%d  k=%d  满行=%d  空行=%d  平均命中=%.2f' % (m, k, full, zero, tot / m))
print('命中数直方图(前 8 档): %s' % sorted(hist.items())[:8])
print('最高命中档: %s' % sorted(hist.items())[-4:])
print('row0: %s' % o0[:k])
