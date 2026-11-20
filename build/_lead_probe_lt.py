# -*- coding: utf-8 -*-
"""加 'le'/'lt' 边界轴：题面 L256/L279 写 d2 <= r*r，但 5 个来源里 gcw/ty1202/zhouzirui 写的是 '<'。
   这是**从未打过**的一维（48 炮里所有包都是 <=）。"""
import hashlib
import io

P = 'tools/radius_ref.py'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
print('BEFORE md5 =', hashlib.md5(raw).hexdigest(), len(raw))

# --- 1) 找到 d2 与 r2 比较的那一行 ---
import re
cands = [(i + 1, l) for i, l in enumerate(src.split('\n')) if 'r2' in l and ('<=' in l or '<' in l)]
for n, l in cands:
    print('%5d| %s' % (n, l))
