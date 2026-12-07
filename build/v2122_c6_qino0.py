# -*- coding: utf-8 -*-
"""扫描 layout_model 在整个 c6 可达格上会产出哪些「臂 + qInO0」组合。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v2122_c6_audit import layout_model

NS = (256, 512, 1024, 2048, 4096, 6000, 8191, 8192)
MS = (512, 768, 1024, 1536, 2048, 3072, 4096, 6144, 8192, 12000, 16384,
      24576, 32768, 48000, 53248, 65536, 82000, 98304, 120000, 131072, 163840)
seen = {}
for n in NS:
    for k in range(1, 64):
        for m in MS:
            L = layout_model(n, m, k, False, 2)
            if L is None:
                continue
            key = (L['qInO0'], L['kScal'], 1 if L['stB'] > 0 else 0)
            seen.setdefault(key, []).append((n, m, k))
print('可达的 (qInO0, kScal, staged) 组合：')
for key in sorted(seen):
    v = seen[key]
    n0, m0, k0 = v[0]
    print('  qInO0=%d kScal=%d staged=%d   例数=%4d   首例 n=%d m=%d k=%d'
          % (key[0], key[1], key[2], len(v), n0, m0, k0))
