# -*- coding: utf-8 -*-
"""v2278 诊断：把 `csr-c6-k12-n8k b40` 的错行定位到"行内容来自哪个查询 / 哪种移位"。"""
import importlib.util
import os
import zlib

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

NAME, N, M, D, K, R, DT, IGN, SAME, HF, BX, BY = (
    'csr-c6-k12-n8k', 8192, 4096, 2, 12, 6.0, 'f32', 0, False, 400, 1, 1)
c = ab.case_of(NAME, N, M, D, K, R, ign=bool(IGN), dtype=DT,
               seed=(zlib.crc32(NAME.encode('utf-8')) & 0xFFFF) + 7,
               nohit=False, same=SAME, bx=BX, by=BY, half=HF)[1]
g = ab.REF.golden(c, rs.cell_name(c))

dump = os.path.join(ROOT, 'build', 'v2202_suite', '_out', 'v2278-c6-rowdirect_%s_b40.txt' % NAME)
raw = open(dump, encoding='utf-8', errors='replace').read()
toks = raw.split()
E = int(toks[0])
got = np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, E)
MQ = E // K
print('E=%d  M=%d  k=%d  b40' % (E, MQ, K))

bad = np.argwhere(got != g)
qs = sorted(set(int(x[1] // K) for x in bad))
print('bad tok=%d  查询区 q%d..q%d 共 %d 条' % (bad.shape[0], qs[0], qs[-1], len(qs)))

grows = {}
for q in range(MQ):
    grows.setdefault(tuple(int(v) for v in g[1, q * K:(q + 1) * K]), []).append(q)


def show(q, tag):
    gr = [(int(g[0, q * K + t]), int(g[1, q * K + t])) for t in range(K)]
    gt = [(int(got[0, q * K + t]), int(got[1, q * K + t])) for t in range(K)]
    same_set = sorted(x[1] for x in gr) == sorted(x[1] for x in gt)
    print('%s q%-5d set=%s' % (tag, q, 'SAME(仅顺序)' if same_set else 'DIFF'))
    print('   gold', gr)
    print('   got ', gt)


for q in qs[:4]:
    show(q, 'MIS')

for q in qs[:4]:
    key = tuple(int(v) for v in got[1, q * K:(q + 1) * K])
    src = grows.get(key)
    print('q%-5d 的 got 行 == gold 行(哪个查询) -> %s' % (q, src[:6] if src else '无'))
    if not src:
        # 试：整行按 (i,j) 对匹配
        kp = tuple(int(v) for v in got[0, q * K:(q + 1) * K])
        hit = [qq for qq in range(MQ)
               if tuple(int(v) for v in g[0, qq * K:(qq + 1) * K]) == kp]
        print('         按 i 行匹配 -> %s' % (hit[:6] if hit else '无'))

# 每行实际命中数（非 -1）分布
cnt_g = (g[1].reshape(MQ, K) >= 0).sum(1)
cnt_o = (got[1].reshape(MQ, K) >= 0).sum(1)
diff = np.nonzero(cnt_g != cnt_o)[0]
print('命中数不一致的查询 %d 条, 前 10: %s (gold/got %s)' % (
    diff.size, diff[:10].tolist(),
    [(int(cnt_g[x]), int(cnt_o[x])) for x in diff[:10]]))
print('首 4 条 mismatch 的 slot:',
      [int(x[1] % K) for x in bad[:6]])
