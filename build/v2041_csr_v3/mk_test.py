# -*- coding: utf-8 -*-
"""由 build/v2038_csr_v2/test_csr40.py 派生：只换 PKG + 追加 3 条 `al > 512` / D=3 排池用例。

用法： python -B build/v2041_csr_v3/test_csr40.py
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2038_csr_v2', 'test_csr40.py')
DST = os.path.join(HERE, 'test_csr40.py')

s = open(SRC, encoding='utf-8', newline='').read()
if s.count("PKG = 'v2038-csr-v2'") != 1:
    raise SystemExit('PKG 锚点不唯一')
s = s.replace("PKG = 'v2038-csr-v2'", "PKG = 'v2041-csr-v3'")
s = s.replace("OUTD = os.path.join(HERE, '_csr40')", "OUTD = os.path.join(HERE, '_csr40')")

ANCHOR = "    ('c4scale-r10-d2-ign',   16000,  3072,  2, 64,  0.10, 0,  1,  1,  0, 1),   # ★used≈360 ⇒ al=384 + ign 惩罚路 + 同集\n]"
if s.count(ANCHOR) != 1:
    raise SystemExit('CASES 尾锚点不唯一')
NEW = ("    ('c4scale-r10-d2-ign',   16000,  3072,  2, 64,  0.10, 0,  1,  1,  0, 1),   # ★used≈360 ⇒ al=384 + ign 惩罚路 + 同集\n"
       "    # ==== [v2041] 追加 3 条：闸门上限 256 -> 1024（al > 512 的通用归并树真跑）====\n"
       "    ('pool-768-d2',          20000,  3072,  2, 64,  0.14, 0,  0,  0,  0, 1),   # ★al≈768（三级归并 = 5 run）\n"
       "    ('pool-1024-d2',         20000,  3072,  2, 64,  0.18, 0,  0,  0,  0, 1),   # ★al≈1024（满长度）\n"
       "    ('pool-1024-d3-f16',     16000,  2048,  3, 64,  0.30, 1,  1,  1,  0, 1),   # ★D=3 走同一条排池路（ppz 置换）\n"
       "]")
s = s.replace(ANCHOR, NEW)
open(DST, 'w', encoding='utf-8', newline='\n').write(s)
print('wrote %s  %d B' % (DST, len(s.encode('utf-8'))))
