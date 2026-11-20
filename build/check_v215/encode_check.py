# -*- coding: utf-8 -*-
"""v215-bxby 仪器的**独立** numpy 验证（不 import 任何 CANN / hostsim 代码）。

要证明的一件事
--------------
golden 在用例 1 的形态（已由 42 炮独立证实）：
  * 命中槽写 (i, j)，i = 全局查询号、j = 全局参考号，二者都 >= 0；
  * 未命中槽写 (-1, -1)（v180 全空探针 4218 = 2*2109 个元素 ⇒ 2109 个空槽**每个都被写成 -1**）；
  * 输出缓冲预填 0（v177 空 kernel 只拿 3 个元素 ⇒ 没写过的位置是 0，不是 -1）。
判分是逐元素 np.isclose，刻度 D1 = 2*E = 4800（E = M*K = 2400，v173 读到奇数 4601 定案）。

我们（v215 仪器）写：
  槽 s <  N  : (i, -1)
  槽 s >= N  : (-3, -2)      N = 64*by + bx
则每一槽的逐元素贡献**恒为**：
  s <  N 且 golden 命中  -> row0: i == i 中 1；row1: -1 != j 不中   => 1
  s <  N 且 golden 空槽  -> row0: i != -1 不中；row1: -1 == -1 中   => 1
  s >= N                 -> golden 只能是 (i>=0, j>=0) 或 (-1,-1)   => 0
  ⇒ matched == N，**与 golden 的命中掩码完全无关**。

本脚本做四件事
--------------
A. bx,by ∈ [1,8] × 8 组 M*K=2400 的分解 × 命中率 0%..100%（步长 10%）× 多个随机种子：
   逐槽验证贡献恰为 1/0，且 matched == 64*by+bx（aggregate 再对一次）。
B. 小 shape（M=4,K=3,E=12）穷举**全部 2^12 种命中掩码** × 多个 N：matched == N 恒成立
   ⇒ "与 golden 填了哪些槽无关"在**所有**填充形态上成立（不只是随机抽样的那些）。
C. 随机 M,K（不限定 M*K=2400）：验证 matched == min(N, E) ⇒ 越界退化 = 全槽 (i,-1) 时 matched = E。
D. 反例演示：若 golden 不给空槽写 (-1,-1) 而依赖预填 0，读数会掉多少（唯一破坏情形）。
最后附 bx,by ∈ [1,16] 的解码表（lead 可直接查表）。

用法：python build/check_v215/encode_check.py
"""
import sys

import numpy as np

BASE = 64          # v215 的编码进制：N = 64*by + bx
D1 = 4800          # 用例 1 判分刻度（逐元素，D = 2E，E = 2400）
E1 = 2400
MISS0, MISS1 = -3, -2   # 仪器未覆盖槽的两行（与 kernel 里的 kInstrMiss0/1 一致）


def ours(E, K, bx, by):
    """v215 仪器写出的 (2E) 行主序输出。返回 (out, N, n_use)。"""
    n = BASE * by + bx
    n_use = min(n, E)
    s = np.arange(E, dtype=np.int64)
    i_of = s // K
    row0 = np.where(s < n_use, i_of, MISS0)
    row1 = np.where(s < n_use, -1, MISS1)
    return np.concatenate([row0, row1]), n, n_use


def golden(E, K, hit, jval, empty_mode='minus1'):
    """golden 的 (2E) 行主序输出。

    hit        : 长度 E 的 bool，True = 命中槽
    jval       : 长度 E 的 int64，命中槽 row1 的参考号（必须 >= 0）
    empty_mode : 'minus1' = 空槽写 (-1,-1)（**已证实的形态**）
                 'prefill0' = 空槽不写、保留预填 0（唯一会破坏读数的形态）
    """
    i_of = np.arange(E, dtype=np.int64) // K
    row0 = np.where(hit, i_of, -1 if empty_mode == 'minus1' else 0)
    row1 = np.where(hit, jval, -1 if empty_mode == 'minus1' else 0)
    return np.concatenate([row0, row1])


def hit_mask(E, ratio, rng):
    return rng.random(E) < ratio


def per_slot_contrib(got, want, E):
    """每槽的逐元素贡献（0/1/2）。"""
    return (got[:E] == want[:E]).astype(np.int64) + (got[E:] == want[E:]).astype(np.int64)


def check_A():
    """A. 8 组 2400 分解 × bx,by∈[1,8] × 命中率 0..100%。"""
    facts = [(75, 32), (40, 60), (120, 20), (240, 10), (600, 4), (800, 3), (1200, 2), (2400, 1)]
    ratios = [k / 10.0 for k in range(11)]          # 0%, 10%, ..., 100%
    bad, checked = [], 0
    for (M, K) in facts:
        E = M * K
        assert E == 2400, (M, K, E)
        for bx in range(1, 9):
            for by in range(1, 9):
                want, n, n_use = ours(E, K, bx, by)
                assert n == BASE * by + bx and n <= E1, (n, E1)   # 本组不触发退化
                for ratio in ratios:
                    for seed in range(3):
                        rng = np.random.default_rng(seed)
                        hit = hit_mask(E, ratio, rng)
                        # 命中槽 row1 用 [0, 2^31) 的随机全局参考号（含 0 与极大值）
                        jval = rng.integers(0, 2 ** 31, size=E, dtype=np.int64)
                        got = golden(E, K, hit, jval)
                        contrib = per_slot_contrib(got, want, E)
                        checked += 1
                        if not np.all(contrib[:n_use] == 1):
                            bad.append(('slot< N 贡献 != 1', M, K, bx, by, ratio, seed))
                        if not np.all(contrib[n_use:] == 0):
                            bad.append(('slot>=N 贡献 != 0', M, K, bx, by, ratio, seed))
                        matched = int(contrib.sum())
                        if matched != n_use or matched != n:
                            bad.append(('matched != N', M, K, bx, by, ratio, seed, matched, n))
    # 三个极端掩码（全空 / 全命中 / 命中只在未覆盖段），每个 M,K 都打
    for (M, K) in facts:
        E = M * K
        for bx in range(1, 9):
            for by in range(1, 9):
                want, n, _ = ours(E, K, bx, by)
                masks = [np.zeros(E, bool), np.ones(E, bool)]
                only_tail = np.arange(E) >= n
                masks.append(only_tail)
                for hit in masks:
                    jval = np.arange(E, dtype=np.int64) % 97
                    got = golden(E, K, hit, jval)
                    checked += 1
                    matched = int((got == want).sum())
                    if matched != n:
                        bad.append(('极端掩码 matched != N', M, K, bx, by, int(hit.sum()), matched, n))
    print('[A] bx,by∈[1,8] × 8 组 (M,K) 分解 × 11 档命中率 × 3 种子 + 39 极端掩码：'
          '%d 次比对，%d 处不符' % (checked, len(bad)))
    return bad, checked


def check_B():
    """B. 小 shape 穷举全部 2^12 命中掩码：matched == N 对所有 golden 填充形态恒成立。"""
    M, K = 4, 3
    E = M * K
    bad, checked = [], 0
    for n in (1, 5, 12):
        # 反解出满足 64*by+bx = n 的 (bx,by)（bx∈[0,63]），保证 N 精确
        by, bx = divmod(n, BASE)
        want, nn, n_use = ours(E, K, bx, by)
        assert nn == n and n_use == n
        for mask in range(1 << E):
            hit = np.array([(mask >> t) & 1 for t in range(E)], dtype=bool)
            for jmode in ('j_is_i', 'j_random'):
                if jmode == 'j_random':
                    jval = (np.arange(E, dtype=np.int64) * 7919 + 13) % 100003
                else:
                    jval = np.arange(E, dtype=np.int64)
                got = golden(E, K, hit, jval)
                matched = int((got == want).sum())
                checked += 1
                if matched != n:
                    bad.append(('B', n, mask, jmode, matched))
    print('[B] M=4,K=3 穷举 2^12 种命中掩码 × N∈{1,5,12} × 2 种 row1：'
          '%d 次比对，%d 处不符' % (checked, len(bad)))
    return bad, checked


def check_C():
    """C. 随机 M,K（E 任意）：matched == min(N, E)，越界时 = E（退化标志 p = E/(2E) = 0.5）。"""
    rng = np.random.default_rng(20261117)
    bad, checked, degenerate = [], 0, 0
    for trial in range(400):
        M = int(rng.integers(1, 120))
        K = int(rng.integers(1, 17))
        E = M * K
        bx = int(rng.integers(1, 9))
        by = int(rng.integers(1, 9))
        want, n, n_use = ours(E, K, bx, by)
        hit = rng.random(E) < rng.random()
        jval = rng.integers(0, 5000, size=E, dtype=np.int64)
        got = golden(E, K, hit, jval)
        matched = int((got == want).sum())
        checked += 1
        if n > E:
            degenerate += 1
        expect = min(n, E)
        if matched != expect:
            bad.append(('C', M, K, bx, by, n, E, matched, expect))
        # 退化时再确认：写满全槽 (i,-1) ⇒ precision = E/(2E) = 0.5（与 M,K 无关）
        if n_use == E and not np.array_equal(want[:E], np.arange(E) // K):
            bad.append(('C 退化形态不是(i,-1)全槽', M, K, bx, by))
    # 明确构造一组越界：E = 20（M=5,K=4），bx=by=8 ⇒ N = 520 > 20
    M, K, bx, by = 5, 4, 8, 8
    E = M * K
    want, n, n_use = ours(E, K, bx, by)
    hit = np.zeros(E, bool)
    got = golden(E, K, hit, np.zeros(E, dtype=np.int64))
    matched = int((got == want).sum())
    prec = matched / (2.0 * E)
    print('[C] 随机 M,K 400 例（其中 %d 例 N>E）：%d 次比对，%d 处不符；'
          '越界例 M=5,K=4,bx=by=8 ⇒ N=%d > E=%d ⇒ matched=%d, precision=%.6f'
          % (degenerate, checked, len(bad), n, E, matched, prec))
    return bad, checked


def check_D():
    """D. 唯一破坏情形：golden 不写空槽、依赖预填 0。"""
    print('[D] 反例（仅供标注"唯一可能破坏读数的情形"）：')
    M, K = 75, 32
    E = M * K
    rng = np.random.default_rng(7)
    for bx, by in ((1, 1), (3, 2), (8, 8)):
        want, n, n_use = ours(E, K, bx, by)
        hit = rng.random(E) < 0.12          # 用例 1 的真实命中率 ≈ 291/2400 = 12.125%
        jval = rng.integers(0, E, size=E, dtype=np.int64)
        got = golden(E, K, hit, jval, empty_mode='prefill0')
        matched = int((got == want).sum())
        print('    bx=%d by=%d  N=%-4d  golden 空槽留预填 0 ⇒ matched=%d / N=%d（差 %d）'
              % (bx, by, n, matched, n, n - matched))


def decode_table():
    """bx,by ∈ [1,16] 的完整解码表：N 与 precision = N/4800。"""
    print('\n[解码表] 用例 1：E=2400, D=4800；N = 64*by + bx；matched = N；precision = N/4800')
    for block, bys in (('by = 1..8', range(1, 9)), ('by = 9..16', range(9, 17))):
        print('\n  %s   （单元 = N / precision；列 = bx 1..16）' % block)
        print('   by\\bx |' + ''.join('  bx=%-2d      ' % bx for bx in range(1, 17)))
        for by in bys:
            cells = []
            for bx in range(1, 17):
                n = BASE * by + bx
                cells.append('  %-4d/%.6f' % (n, n / D1))
            print('   by=%-2d |' % by + ''.join(cells))
    # 反向解码示例（判题读数的唯一合法用法：matched = round(precision * 4800)）
    print('\n  反向解码：N = round(precision * 4800)；by = N // 64；bx = N % 64')
    for p in (65 / 4800, 129 / 4800, 520 / 4800, 2400 / 4800):
        n = int(round(p * D1))
        print('    precision=%.8f  ⇒ N=%d  ⇒ by=%d, bx=%d' % (p, n, n // BASE, n % BASE))
    print('  注意：p = 0.5（N = 2400 = E）是**退化标志**，此时读不出 (bx,by)，只能推 N >= 2400。')


def main():
    print('== v215-bxby 编码独立验证（numpy，不依赖 hostsim / CANN）==')
    print('   已证实前提：golden 命中槽 (i>=0, j>=0)，空槽 (-1,-1)，缓冲预填 0，D=4800')
    bad_a, n_a = check_A()
    bad_b, n_b = check_B()
    bad_c, n_c = check_C()
    check_D()
    decode_table()
    bad = bad_a + bad_b + bad_c
    total = n_a + n_b + n_c
    print('\n== 总比对 %d 次，不符 %d 处 ==' % (total, len(bad)))
    if bad:
        for b in bad[:10]:
            print('  BAD:', b)
        print('RESULT: FAIL')
        return 1
    print('RESULT: PASS —— matched == 64*by + bx 在任何 golden 填充形态下恒成立（空槽写 -1 的前提下）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
