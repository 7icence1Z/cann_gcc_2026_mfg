# -*- coding: utf-8 -*-
r"""v1542b 连续分布点云生成器（`ab2dt.cloud` 的补集，不是替代）。

为什么需要它：`build/research/2dtile/ab2dt.py::cloud` 的点是 `0.5` 的整数倍 ⇒
任何非零距离 ≥ 0.5 ⇒ `r ∈ {0.1, 0.126}` 两档的命中集**逐点相同**（本目录 `cap_calc.log` 【E】已证）。
本生成器把坐标做成连续均匀 / 高斯混合 / 团簇三种，**用 `h`（每查询平均命中数）反解 `r`**，
使 "稀疏 / 贴 k / 顶满" 三档在本机可造、可复现。

契约（与题面一致的只有两条）：点集 `x`=(n,d) fp32、查询 `y`=(m,d) fp32；域为 `[0,L]^d`。
可复现 = 固定 seed + 固定 numpy 版本 + 参数全落盘（`gen_cloud.log` 记 sha256）。

用法:
  python -B build\cb01\v1542b\gen_cloud.py                 # 造全套档位并落盘
  python -B build\cb01\v1542b\gen_cloud.py --n 4700 --h 2.0 --d 2 --kind uniform
"""
import argparse
import hashlib
import io
import json
import math
import os
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'clouds')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


# ---------------------------------------------------------------- 半径反解
def r_for_h(h, n, L=1.0, d=2):
    """均匀分布下「每查询平均命中数 = h」的半径（连续坐标，无离散退化）。

    D=2：h = n·π·(r/L)²            ⇒ r = L·sqrt(h/(π·n))
    D=3：h = n·(4/3)π·(r/L)³      ⇒ r = L·((3h)/(4πn))^(1/3)
    """
    if d == 2:
        return L * math.sqrt(h / (math.pi * n))
    return L * ((3.0 * h) / (4.0 * math.pi * n)) ** (1.0 / 3.0)


def gen(n, m, d, L, kind, seed, cluster=8):
    """连续点云。三种分布共用同一 `h` 反解口径（团簇档的 h 会偏高，日志里单列实测值）。"""
    rng = np.random.default_rng(seed)
    if kind == 'uniform':
        x = rng.random((n, d)).astype(np.float32) * np.float32(L)
        y = rng.random((m, d)).astype(np.float32) * np.float32(L)
    elif kind == 'gauss':
        # 截断到 [0,L]：拒绝采样，保证域外不出现（题面查询/点都在域内）
        def pick(k):
            out = np.empty((0, d), dtype=np.float32)
            while len(out) < k:
                c = rng.normal(0.5 * L, 0.18 * L, size=(k, d)).astype(np.float32)
                c = c[(c >= 0).all(1) & (c <= L).all(1)]
                out = np.vstack([out, c])
            return out[:k]
        x = pick(n); y = pick(m)
    elif kind == 'cluster':
        # 团簇：cluster 个中心，点按中心+小方差；查询同样分布（h 会明显高于反解值）
        cen = rng.random((cluster, d)).astype(np.float32) * np.float32(L)
        def pick(k):
            idx = rng.integers(0, cluster, size=k)
            return np.clip(cen[idx] + rng.normal(0, 0.012 * L, size=(k, d)), 0, L).astype(np.float32)
        x = pick(n); y = pick(m)
    else:
        raise SystemExit('kind?')
    return x, y


def real_h(x, y, r, d, cap=400):
    """实测每查询命中数（对 y 的前 cap 条精确计数；D=2 用广播，D=3 逐条）。"""
    ys = y[:cap]
    r2 = float(r) * float(r)
    if d == 2:
        d2 = (x[None, :, 0] - ys[:, None, 0]) ** 2 + (x[None, :, 1] - ys[:, None, 1]) ** 2
        cnt = (d2 <= r2).sum(1)
    else:
        cnt = np.array([int((((x - q) ** 2).sum(1) <= r2).sum()) for q in ys])
    return float(cnt.mean()), int(cnt.max()), float((cnt >= 1).mean())


def sha(a):
    return hashlib.sha256(a.tobytes()).hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=4700)
    ap.add_argument('--m', type=int, default=4000)
    ap.add_argument('--d', type=int, default=2)
    ap.add_argument('--L', type=float, default=1.0)
    ap.add_argument('--h', type=float, default=None)
    ap.add_argument('--kind', default=None)
    ap.add_argument('--seed', type=int, default=20261126)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    log('=' * 100)
    log('v1542b 连续点云生成器 —— 用 h 反解 r（ab2dt.cloud 是 0.5 格点，无法表达 h≈2）')
    log('=' * 100)
    log('域 = [0, L]^d，L=%.3f；n=%d m=%d d=%d；r = %s'
        % (a.L, a.n, a.m, a.d, 'L·sqrt(h/(πn))' if a.d == 2 else 'L·((3h)/(4πn))^(1/3)'))
    log('')

    # 默认全套档位：c6 判题量级（n≈4700）
    JOBS = []
    if a.h is not None:
        JOBS = [(a.kind or 'uniform', a.h)]
    else:
        JOBS = [('uniform', 0.5), ('uniform', 2.0), ('uniform', 8.0),
                ('uniform', 16.0), ('uniform', 37.0), ('gauss', 2.0), ('cluster', 2.0)]

    log('%-9s %9s %9s %8s | %8s %8s %8s | %s' %
        ('kind', 'r', 'r/L', 'r*1e3', 'h_set', 'h_real', 'h_max', 'sha256[:16]'))
    man = []
    for kind, h in JOBS:
        # 可复现：PYTHONHASHSEED 随进程变 ⇒ 禁用 hash()，用 crc32(tag) 派生种子
        import zlib
        sd = (a.seed + zlib.crc32(('%s-%g-%d' % (kind, h, a.n)).encode())) % 2 ** 31
        x, y = gen(a.n, a.m, a.d, a.L, kind, sd)
        r = r_for_h(h, a.n, a.L, a.d)
        hm, hmax, cov = real_h(x, y, r, a.d)
        tag = '%s-h%g-n%d' % (kind, h, a.n)
        np.save(os.path.join(OUT, tag + '.x.npy'), x)
        np.save(os.path.join(OUT, tag + '.y.npy'), y)
        man.append(dict(tag=tag, kind=kind, n=a.n, m=a.m, d=a.d, L=a.L, h_set=h,
                        r=r, r_over_L=r / a.L, h_real=hm, h_max=hmax, cover=cov,
                        sha_x=sha(x), sha_y=sha(y)))
        log('%-9s %9.5f %9.5f %8.3f | %8.2f %8.3f %8d | %s'
            % (kind, r, r / a.L, r * 1e3, h, hm, hmax, sha(x)))
    log('')
    log('注：`gauss`/`cluster` 的 h_real 与 h_set 不等是**预期**的（h 反解只对均匀分布精确）。')
    log('    要"精确 h"的档位请用 kind=uniform；要"团簇不规则"的档位接受 h_real 偏差。')

    with io.open(os.path.join(HERE, 'gen_cloud.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    with io.open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(man, indent=1, ensure_ascii=False) + '\n')
    log('落盘：clouds/*.npy + clouds/manifest.json + gen_cloud.log')
    return 0


sys.exit(main())
