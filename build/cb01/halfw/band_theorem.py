# -*- coding: utf-8 -*-
# =====================================================================
# [halfw] Q3 定理回路：翻转 <=> d2_f 落在 r² 的 8u 带内（与 |d2| 大小无关）
#
# 证明（逐级舍入标准误差分析，u = 2^-11）：
#   减 D 次：|a^h_i - a_i| <= u|a_i|                       ->  (1+d)
#   平方 D 次：t^h_i = a_i²(1+d)²(1+g) = s_i(1+2d+g)       ->  相对误差 <= 3u
#   加 D-1 次：每个加法再 u                               ->  累计 <= (3D + D-1)u
#   ⇒ |d2_h - d2_f| <= (4D-1)u · d2_f
#   阈值：|r2_h - r2_f| <= u · r2_f
#   于是：d2_f > r2_f(1+8u) ⇒ d2_h >= d2_f(1-(4D-1)u) > r2_f(1+u) >= r2_h  ⇒ 两边都判"不中"
#        d2_f < r2_f(1-8u) ⇒ d2_h <= d2_f(1+(4D-1)u) < r2_f(1-u) <= r2_h  ⇒ 两边都判"中"
#   ⇒ **翻转的必要条件是 |d2_f - r2_f| <= 8u·r2_f**，与点有多远无关。
#   又 d2_f ≈ r2_f ⇒ |dx| <= r(1+4e-3) ⇒ 只看近阈值点。
#
# 本脚本不是再采样一遍，而是把这条件当"断言"去证伪：找出**落在 8u·r² 带外**却翻转的点。
# 只要有一个，定理就是错的。
#
# 用法： python -B build/cb01/halfw/band_theorem.py
# =====================================================================
import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
U = 2.0 ** -11
OUT = []


def log(s=''):
    OUT.append(s)
    print(s)


def cloud(rng, m, d, half=400, step=0.5):
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float32)


def gen_half(rng, m, d, span=200.0):
    return rng.uniform(-span, span, size=(m, d)).astype(np.float16).astype(np.float32)


def d2_f32(X, Y):
    s = None
    for k in range(X.shape[1]):
        t = ((X[:, k] - Y[:, k]).astype(np.float32)) ** 2
        s = t if s is None else s + t
    return s.astype(np.float32)


def d2_f16(X, Y):
    Xh, Yh = X.astype(np.float16), Y.astype(np.float16)
    s = None
    for k in range(X.shape[1]):
        a = Xh[:, k] - Yh[:, k]
        t = a * a
        s = t if s is None else s + t
    return s


def run(name, D, n, src, r_list, seed):
    rng = np.random.default_rng(seed)
    X = src(rng, n, D)
    Y = src(rng, 64, D)
    log('')
    log('== %s  D=%d n=%d 源=%s ==' % (name, D, n, src.__name__))
    log('   %-8s %-10s %-12s %-12s %-12s %-10s'
        % ('r', '翻转(点)', '带外翻转', '带内点数', '带占点数%', '判定'))
    bad_total = 0
    for r in r_list:
        r2f = np.float32(np.float32(r) * np.float32(r))
        r2h = np.float16(r2f)
        band = 8.0 * U * float(r2f)          # 定理的带半宽
        nf = nb = nin = 0
        tot = 0
        for q in range(Y.shape[0]):
            f = d2_f32(X, Y[q:q + 1])
            h = d2_f16(X, Y[q:q + 1])
            mf = f <= r2f
            mh = h <= r2h
            fl = mf != mh
            nf += int(np.count_nonzero(fl))
            outside = np.abs(f.astype(np.float64) - float(r2f)) > band
            nb += int(np.count_nonzero(fl & outside))
            nin += int(np.count_nonzero(~outside))
            tot += len(f)
        bad_total += nb
        log('   %-8g %-10d %-12d %-12d %-12.4f %-10s'
            % (r, nf, nb, nin, 100.0 * nin / max(tot, 1),
               'OK' if nb == 0 else '**定理被证伪**'))
    return bad_total


def main():
    log('=' * 100)
    log('[halfw] 8u 带定理的证伪试验（本地 fixture，非实测）')
    log('=' * 100)
    RL = [0.5, 2.0, 6.0, 20.0, 50.0, 100.0]
    bad = 0
    bad += run('c3  格点', 2, 16385, cloud, RL, 3001)
    bad += run('c5  格点', 3, 61440, cloud, [2.0, 6.0, 20.0, 50.0, 100.0], 3002)
    bad += run('c3  通用half', 2, 16385, gen_half, RL, 3003)
    bad += run('c5  通用half', 3, 61440, gen_half, [2.0, 6.0, 20.0, 50.0, 100.0], 3004)
    log('')
    log('带外翻转合计 = %d  ⇒ %s'
        % (bad, '8u 带定理未被证伪' if bad == 0 else '定理错，必须重推'))
    with io.open(os.path.join(HERE, 'band_theorem_out.txt'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(OUT) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
