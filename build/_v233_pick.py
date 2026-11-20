# -*- coding: utf-8 -*-
"""[v233] 为 A 组挑 r：A 组要的是"max_hits <= K"（这才是与 v218 逐位相同的不变量）。

对每个 A 配置扫一条 r 网格，取**最大的** r 使得 max_hits <= K —— 这既保证逐位相同，
又让用例尽量贴近"刚好不超 K"的边界（cnt == K 时"后 K" == "前 K" 仍是同一集合）。
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _v233_ab as AB  # noqa: E402

CFG = [
    ('A1', 2331, 60, 20, 2, 8),
    ('A2', 2332, 80, 24, 2, 4),
    ('A3', 2333, 40, 10, 3, 6),
    ('A4', 2334, 100, 8, 2, 4),
    ('A5', 2335, 7, 40, 2, 8),
    ('A6', 2336, 12, 6, 2, 32),
    ('A7', 2337, 40, 10, 2, 6),
    ('A8', 2338, 50, 20, 2, 5),
    ('A9', 2339, 3, 5, 2, 4),
]


def main():
    print('%-4s %-26s %-10s %-10s %s' % ('tag', 'config', 'max_hits<=K', 'best_r', 'note'))
    for tag, seed, n, m, d, k in CFG:
        best_r, best_mh = None, -1
        for r in np.arange(0.0, 3.0, 0.01):
            case = AB.gen(seed, n, m, d, 1, 1, k, float(r), False) if tag != 'A8' else \
                AB.mk_case(AB.rand_points(seed, n, 2), [0, n], [0, n], float(r), k, False)
            mh = AB.max_hits(case)
            if mh <= k:
                best_r, best_mh = float(r), mh
        print('%-4s n=%-4d m=%-4d d=%d k=%-3d  max_hits=%-3d  r=%.2f  %s'
              % (tag, n, m, d, k, best_mh, best_r,
                 '（贴边：max_hits == K）' if best_mh == k else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
