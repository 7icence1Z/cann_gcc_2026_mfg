# -*- coding: utf-8 -*-
"""v2432-qownidx Step 0（只读）：c6 私有格索引的**候选上界**与建表规模实测。

判题 c6 形状：n=5184, m=15232, k=17, D=2, fp32, r=6.0, half=400（0.5 格点，[-200,200]^2）。
本脚本只算 numpy，不碰 ops/、不碰任何冻结脚本。

回答两问：
  Q5 候选数上界 —— 对每个候选格宽 h，按**精确矩形窗**（不是盲目 3x3）数每查询候选数
      （平均 / p50 / p99 / max），以及精确命中数（golden 的 nh）。
  Q4 建表规模   —— 每个 h 的格数 C、非空格数、每格占用分布 ⇒ 计数排序/前缀表的容量与 build 循环次数。
"""
import sys

import numpy as np

HALF = 400
STEP = 0.5
N = 5184
M = 15232
R = 6.0
K = 17


def cloud(rng, cnt):
    return (rng.integers(-HALF, HALF + 1, size=(cnt, 2)) * STEP).astype(np.float32)


def one(seed, hs):
    rng = np.random.default_rng(seed)
    gx = cloud(rng, N)
    gy = cloud(rng, M)
    lo = -HALF * STEP
    hi = HALF * STEP
    # 精确命中数（= golden 的 nh，用于校验命中密度）
    nh = np.empty(M, dtype=np.int32)
    for i in range(M):
        d = gx - gy[i]
        nh[i] = int(np.count_nonzero((d[:, 0] * d[:, 0] + d[:, 1] * d[:, 1]) <= R * R))
    out = {'seed': seed, 'nh_mean': nh.mean(), 'nh_max': int(nh.max()),
           'nh_ge_k': int(np.count_nonzero(nh >= K)), 'cells': {}}
    for h in hs:
        G = int(np.ceil((hi - lo) / h))
        ix = np.clip(((gx[:, 0] - lo) // h).astype(np.int32), 0, G - 1)
        iy = np.clip(((gx[:, 1] - lo) // h).astype(np.int32), 0, G - 1)
        cid = iy * G + ix
        cnt = np.bincount(cid, minlength=G * G)
        nonempty = int(np.count_nonzero(cnt))
        # 每格点数分布
        occ = cnt[cnt > 0]
        # 每查询：矩形窗 [qx-r,qx+r] x [qy-r,qy+r] 覆盖的整格范围（保证 superset）
        qx0 = np.clip(((gy[:, 0] - lo - R) // h).astype(np.int32), 0, G - 1)
        qx1 = np.clip(((gy[:, 0] - lo + R) // h).astype(np.int32), 0, G - 1)
        qy0 = np.clip(((gy[:, 1] - lo - R) // h).astype(np.int32), 0, G - 1)
        qy1 = np.clip(((gy[:, 1] - lo + R) // h).astype(np.int32), 0, G - 1)
        # 每查询的候选数 = 窗口内所有格的点数之和（2D 前缀和 O(1) 查）
        P = np.zeros((G + 1, G + 1), dtype=np.int64)
        P[1:, 1:] = cnt.reshape(G, G).cumsum(0).cumsum(1)
        cand = (P[qy1 + 1, qx1 + 1] - P[qy0, qx1 + 1]
                - P[qy1 + 1, qx0] + P[qy0, qx0])
        out['cells'][h] = {
            'G': G, 'C': G * G, 'nonempty': nonempty,
            'occ_mean': float(cnt.mean()), 'occ_of_nonempty_mean': float(occ.mean()) if occ.size else 0.0,
            'occ_max': int(cnt.max()),
            'run_mean': float(cand.mean()), 'run_p50': int(np.percentile(cand, 50)),
            'run_p99': int(np.percentile(cand, 99)), 'run_max': int(cand.max()),
        }
    return out


def main():
    hs = [6, 8, 12, 16, 24, 32, 48]
    print('[v2432_c6idx_probe] c6 n=%d m=%d k=%d r=%.1f half=%d step=%.1f  （只读 numpy）'
          % (N, M, K, R, HALF, STEP))
    print('=' * 132)
    for seed in (1, 2, 3):
        o = one(seed, hs)
        print('seed=%d  精确命中/查询 mean=%.3f  max=%d  查询数>=k: %d'
              % (seed, o['nh_mean'], o['nh_max'], o['nh_ge_k']))
        print('  %4s %5s %6s %8s %9s %9s %9s %7s %7s %7s %7s'
              % ('h', 'G', 'C', '非空格', '格均点', '非空格均', '格max', '候选均', 'p50', 'p99', 'max'))
        for h in hs:
            c = o['cells'][h]
            print('  %4d %5d %6d %8d %9.2f %9.2f %9d %7.1f %7d %7d %7d'
                  % (h, c['G'], c['C'], c['nonempty'], c['occ_mean'], c['occ_of_nonempty_mean'],
                     c['occ_max'], c['run_mean'], c['run_p50'], c['run_p99'], c['run_max']))
        print('-' * 132)
    return 0


if __name__ == '__main__':
    sys.exit(main())
