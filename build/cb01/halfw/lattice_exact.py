# -*- coding: utf-8 -*-
# =====================================================================
# [halfw] Q3 配套：0.5 格点上 fp16-native d2 的**穷举**精确域
#
# fp16_d2_flip.py 是采样（证明"会翻"）。本脚本反过来把**整个输入域枚举完**，
# 回答"在哪些输入域里 fp16 逐级舍入与 fp32 逐位相同"。
#
# 判据：对 0.5 格点上所有差值向量 (a0..a_{D-1}) ∈ {0.5k : |k| ≤ 2M}，
#       比较 half 链与 fp32 链的 d2 位模式（不是"差不多"，是逐 bit）。
# 结论形式：|dx| ≤ M、r² 在 half 中可精确表示 ⇒ 决策与 fp32 完全相同。
#
# 用法： python -B build/cb01/halfw/lattice_exact.py
# =====================================================================
import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = []


def log(s=''):
    OUT.append(s)
    print(s)


def bits(x):
    return np.asarray(x, dtype=np.float32).view(np.uint32)


def chain_f32(A):
    s = None
    for k in range(A.shape[1]):
        a = A[:, k].astype(np.float32)
        t = (a * a).astype(np.float32)
        s = t if s is None else (s + t).astype(np.float32)
    return s


def chain_f16(A):
    s = None
    for k in range(A.shape[1]):
        a = A[:, k].astype(np.float16)
        t = (a * a)
        s = t if s is None else (s + t)
    return s


def exact_domain(D, M):
    """|dx| ≤ M 的 0.5 格点上，half 链与 fp32 链是否逐 bit 相同。返回 (ok, 反例)。"""
    k = np.arange(-2 * M, 2 * M + 1, dtype=np.int64)
    vals = (k * 0.5).astype(np.float32)
    grids = np.meshgrid(*([vals] * D), indexing='ij')
    A = np.stack([g.ravel() for g in grids], axis=1)
    f = chain_f32(A)
    h = chain_f16(A)
    hf = h.astype(np.float32)
    bad = bits(f)[np.isnan(f) == False] != bits(hf)[np.isnan(f) == False]
    nbad = int(np.count_nonzero(bad))
    if nbad:
        i = int(np.flatnonzero(bad)[0])
        return False, (A[i], float(f[i]), float(hf[i]), nbad, len(A))
    return True, (None, None, None, 0, len(A))


def main():
    log('=' * 100)
    log('[halfw] 0.5 格点上 fp16-native d2 的穷举精确域（本地 fixture，非实测）')
    log('=' * 100)
    log('  half 尾数 11 bit ⇒ 可精确表示的定点数上限约 2^11 × 最小 ulp；')
    log('  本脚本不推公式，直接把差值向量枚举完，逐 bit 比。')
    log('')
    for D in (2, 3):
        log('  -- D=%d --' % D)
        log('   %-8s %-10s %-12s %-10s %s' % ('M=|dx|max', '组合数', 'bit不符', '判定', '备注'))
        safe = None
        for M in (2, 4, 8, 16, 24, 32, 40, 48, 64):
            ok, (a, fv, hv, nbad, tot) = exact_domain(D, M)
            note = ''
            if not ok:
                note = '首个反例 a=%s : f32=%r -> half=%r' % (
                    np.asarray(a, dtype=np.float64).tolist(), fv, hv)
            log('   %-8d %-10d %-12d %-10s %s'
                % (M, tot, nbad, '精确' if ok else '有误差', note))
            if ok:
                safe = M
            else:
                break
        log('   [结论] D=%d：|dx| ≤ %s 时 half 链与 fp32 链**逐 bit 相同**'
            % (D, safe))
        log('')
    # r² 可精确表示的半径集合（half 能精确装的 r²）
    rs = [0.1, 0.126, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 6.0, 100.0]
    log('  -- 阈值 r² 在 half 中是否精确 --')
    for r in rs:
        r2f = np.float32(np.float32(r) * np.float32(r))
        r2h = np.float16(r2f)
        log('   r=%-8g r²=%-12.8g half=%-12.8g %s'
            % (r, float(r2f), float(r2h),
               '精确' if float(r2h) == float(r2f) else '**偏移**'))
    with io.open(os.path.join(HERE, 'lattice_exact_out.txt'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(OUT) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
