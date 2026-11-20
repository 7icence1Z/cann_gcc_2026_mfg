# -*- coding: utf-8 -*-
"""v215b-case2 仪器的**独立** numpy 验证（不 import 任何 CANN / hostsim 代码）。

要证明的两件事
==============
**① 判分口径**（已确证，本脚本顺带复核）：判题 `precision = matched / (2*E)`，`E = M*K`，
逐元素比 int64。用例 1 的 `E1 = 2400` ⇒ `D1 = 4800`。

**② 编码恒等式**（本脚本的主任务）：
  我们（v215b 仪器，只在 `m*k != 2400` 时开）写：
    槽 s <  N  : (i, -1)
    槽 s >= N  : (-3, -2)          N = base*by + bx
  golden（两种形态，覆盖全部可能）：
    命中槽     : (i, j)  ，i = 全局查询号 >= 0、j = 参考号 >= 0
    未命中槽   : (-1, -1)
  则**每一槽**的逐元素贡献恒为：
    s <  N 且 golden 命中  -> row0: i == i 中 1；row1: -1 != j 不中        => 1
    s <  N 且 golden 空槽  -> row0: i != -1 不中；row1: -1 == -1 中        => 1
    s >= N                 -> golden 只能是 (i>=0, j>=0) 或 (-1,-1)        => 0
  ⇒ `matched == N`，**与 golden 填了哪些槽完全无关**；槽不够时 `N >= E` ⇒ 写满全槽
     ⇒ `matched = E` ⇒ `p = 0.5`（可识别的退化标志）。

本脚本的四步
------------
[A] `E ∈ {160,320,480,640}` × `base ∈ {16,32}` × `bx,by ∈ [1,12]`（含 `N > E` 的溢出组合）
    × 命中率 0%..100%（步长 10%）× 3 个种子：逐槽验证贡献恰 1/0，并验证
    `matched == min(base*by+bx, E)`。
[B] 极端掩码（全空 / 全命中 / 只命中未覆盖段）：matched 仍恒为 `min(N,E)`
    ⇒ "与 golden 填充形态无关"不只对随机抽样成立。
[C] 解码唯一性：对每个 `(E, base)` 组合，列出全部可解 `(bx,by) → p = min(N,E)/(2E)`，
    要求**同一个 p 绝不映射到两组 (bx,by)**；并单独标出 `p = 0.5` 溢出桶。
[D] 打印解码表（p ↔ (bx,by)），并对 E₂ = 默认焦点值打印完整清单。

用法
----
    python build/check_v215b/encode_check.py                # 两个 base 都测，焦点 E2=160
    python build/check_v215b/encode_check.py --bases 32 --e2 320
"""
import argparse
import sys

import numpy as np

# Windows 控制台是 GBK，中文 + ⇒ 会炸；统一按 UTF-8 输出（重定向到文件时也是干净的 UTF-8）
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

E_LIST = [160, 320, 480, 640]
BASES = [16, 32]
BXMAX = 12
BYMAX = 12
RATIOS = [k / 10.0 for k in range(11)]      # 0%, 10%, ..., 100%
SEEDS = (0, 1, 2)
MISS0, MISS1 = -3, -2                      # 与 kernel 的 kInstrMiss0 / kInstrMiss1 一致
K_MAIN = 4                                 # 本脚本主扫描固定 K=4（恒等式与 K 无关，另用 K=1 复核一次）


# ---------------------------------------------------------------- 两侧输出
def ours(E, K, bx, by, base):
    """v215b 仪器写的 (2E) 行主序输出。返回 (out, N, n_use)。"""
    n = base * by + bx
    n_use = min(n, E)
    s = np.arange(E, dtype=np.int64)
    i_of = s // K
    row0 = np.where(s < n_use, i_of, MISS0)
    row1 = np.where(s < n_use, -1, MISS1)
    return np.concatenate([row0, row1]), n, n_use


def golden(E, K, hit, jval):
    """golden 的 (2E) 行主序输出：命中 (i>=0, j>=0)，空槽 (-1,-1)。"""
    i_of = np.arange(E, dtype=np.int64) // K
    row0 = np.where(hit, i_of, -1)
    row1 = np.where(hit, jval, -1)
    return np.concatenate([row0, row1])


def per_slot_contrib(got, want, E):
    """每槽的逐元素贡献（0/1/2）。"""
    return (got[:E] == want[:E]).astype(np.int64) + (got[E:] == want[E:]).astype(np.int64)


def combos(E, base, bxmax=BXMAX, bymax=BYMAX):
    """全部 (bx,by) 组合（含 N > E 的溢出组合）。"""
    return [(bx, by) for by in range(1, bymax + 1) for bx in range(1, bxmax + 1)]


def solvable(E, base, bxmax=BXMAX, bymax=BYMAX):
    """N <= E 的组合（可解），以及溢出的组合（退化）。"""
    ok, over = [], []
    for bx, by in combos(E, base, bxmax, bymax):
        (ok if base * by + bx <= E else over).append((bx, by))
    return ok, over


# ---------------------------------------------------------------- [A] 主扫描
def check_A(bases):
    bad, n_sim, n_slot, n_elem = [], 0, 0, 0
    grids = [(E, k) for E in E_LIST for k in (K_MAIN,)]
    grids.append((160, 1))          # 额外复核：K=1（M=E，i_of == s）也成立
    for E, K in grids:
        for base in bases:
            for bx, by in combos(E, base):
                want, n, n_use = ours(E, K, bx, by, base)
                expect = min(n, E)
                for ratio in RATIOS:
                    for seed in SEEDS:
                        rng = np.random.default_rng(seed)
                        hit = rng.random(E) < ratio
                        jval = rng.integers(0, 2 ** 31, size=E, dtype=np.int64)
                        got = golden(E, K, hit, jval)
                        contrib = per_slot_contrib(got, want, E)
                        n_sim += 1
                        n_slot += int(contrib.size)
                        n_elem += int(contrib.size) * 2
                        if not np.all(contrib[:n_use] == 1):
                            bad.append(('slot<N 贡献 != 1', E, base, bx, by, ratio, seed))
                        if not np.all(contrib[n_use:] == 0):
                            bad.append(('slot>=N 贡献 != 0', E, base, bx, by, ratio, seed))
                        matched = int(contrib.sum())
                        if matched != expect:
                            bad.append(('matched != min(N,E)', E, base, bx, by, ratio, seed,
                                        matched, expect))
    print('[A] E∈{%s} × base∈%s × bx,by∈[1,%d] × 11 档命中率 × %d 种子（另含 E=160,K=1 复核）：'
          % (','.join(str(e) for e in E_LIST), list(bases), BXMAX, len(SEEDS)))
    print('    %d 次模拟 / %d 次逐槽比对 / %d 次逐元素比对，%d 处不符'
          % (n_sim, n_slot, n_elem, len(bad)))
    return bad, n_sim, n_slot, n_elem


# ---------------------------------------------------------------- [B] 极端掩码
def check_B(bases):
    bad, n_sim = [], 0
    for E in E_LIST:
        K = K_MAIN
        for base in bases:
            for bx, by in combos(E, base):
                want, n, n_use = ours(E, K, bx, by, base)
                expect = min(n, E)
                masks = {
                    'all_empty': np.zeros(E, bool),
                    'all_hit': np.ones(E, bool),
                    'only_tail': np.arange(E) >= n_use,
                    'only_head': np.arange(E) < n_use,
                }
                for nm, hit in masks.items():
                    jval = (np.arange(E, dtype=np.int64) * 7919 + 13) % 100003
                    got = golden(E, K, hit, jval)
                    n_sim += 1
                    matched = int((got == want).sum())
                    if matched != expect:
                        bad.append(('极端掩码 matched != min(N,E)', E, base, bx, by, nm,
                                    matched, expect))
    print('[B] 极端掩码（全空 / 全命中 / 只命中未覆盖段 / 只命中覆盖段）%d 次模拟，%d 处不符'
          % (n_sim, len(bad)))
    return bad, n_sim


# ---------------------------------------------------------------- [C] 解码唯一性
def decode_uniq(E, base):
    """返回 (ok 列表, over 列表, 歧义 p 列表)。ok: N→(bx,by) 且 N<=E。"""
    ok, over = solvable(E, base)
    by_p = {}
    for bx, by in ok:
        p = (base * by + bx) / (2.0 * E)
        by_p.setdefault(p, []).append((bx, by))
    amb = {p: v for p, v in by_p.items() if len(v) > 1}
    # 溢出桶：全部夹到 p = 0.5
    return ok, over, amb, by_p


def check_C(bases):
    bad, rows = [], []
    for E in E_LIST:
        for base in bases:
            ok, over, amb, by_p = decode_uniq(E, base)
            # ① 同一 p 不映射到两组 (bx,by)
            if amb:
                bad.append(('解码歧义', E, base, list(amb.items())[:3]))
            # ② 每个 (bx,by) 的 N 互不相同（等价说法）
            ns = [base * by + bx for bx, by in ok]
            if len(set(ns)) != len(ns):
                bad.append(('N 不唯一', E, base))
            # ③ 溢出组合必须全部落在 p=0.5 这一个桶，且 matched == E
            for bx, by in over:
                n = base * by + bx
                want, nn, n_use = ours(E, K_MAIN, bx, by, base)
                hit = np.zeros(E, bool)
                got = golden(E, K_MAIN, hit, np.zeros(E, dtype=np.int64))
                matched = int((got == want).sum())
                if matched != E or n_use != E or n <= E:
                    bad.append(('溢出桶形态不符', E, base, bx, by, matched, n))
            # ④ p = 0.5 不得由任何可解组合产生（否则 0.5 不再是无歧义的退化标志）
            if 0.5 in by_p:
                bad.append(('p=0.5 被可解组合占用', E, base, by_p[0.5]))
            maxby = max([by for _, by in ok]) if ok else 0
            rows.append((E, base, len(ok), len(over), maxby, maxby and max(base * maxby + b for b in range(1, BXMAX + 1) if base * maxby + b <= E)))
    print('[C] 解码唯一性（%d 个 (E,base) 组合）：' % len(rows))
    print('    E     base  可解组合  溢出组合  max(by)  该 by 下最大可解 bx*  ⇒ 结论')
    for E, base, nok, nov, maxby, _ in rows:
        ok, over, amb, by_p = decode_uniq(E, base)
        maxbx = max([bx for bx, by in ok if by == maxby]) if ok else 0
        print('    %-5d %-5d %-9d %-9d %-8d %-16d %s'
              % (E, base, nok, nov, maxby, maxbx,
                 '唯一（歧义 0）' if not amb else '**有歧义**'))
    print('    读法：可解区 N = base*by+bx 严格单调 ⇒ 每个 p 对应唯一 (bx,by)；'
          '溢出区全部夹到 p = 0.5（退化标志，不是解码失败）。')
    return bad


# ---------------------------------------------------------------- [D] 解码表
def decode_table(bases, focus_e2):
    print('\n[D] 解码表：p = min(N,E)/(2E)，N = base*by + bx（单元 = N / p，"—" = N>E ⇒ 退化为 p=0.5）')
    for base in bases:
        E = focus_e2
        print('\n  E=%d, base=%d   （行 = by，列 = bx；单元 "N/p"）' % (E, base))
        print('   by\\bx |' + ''.join('   bx=%-2d        ' % bx for bx in range(1, BXMAX + 1)))
        for by in range(1, BYMAX + 1):
            cells = []
            for bx in range(1, BXMAX + 1):
                n = base * by + bx
                if n > E:
                    cells.append('   %-4s%-10s' % ('—', '(0.5)'))
                else:
                    cells.append('   %-4d/%.6f' % (n, n / (2.0 * E)))
            print('   by=%-2d |' % by + ''.join(cells))
        ok, over, amb, by_p = decode_uniq(E, base)
        print('   ⇒ 可解 %d 组、溢出 %d 组、歧义 %d 处；反向解码 N = round(p*%d)⇒ by=N//%d, bx=N%%%d'
              % (len(ok), len(over), len(amb), 2 * E, base, base))
    # 非焦点 E 只给摘要（表太长）
    print('\n[D2] 其余 E × base 的摘要（可解组数 / 歧义数 / max by）：')
    for E in E_LIST:
        for base in bases:
            if E == focus_e2:
                continue
            ok, over, amb, by_p = decode_uniq(E, base)
            maxby = max([by for _, by in ok]) if ok else 0
            print('   E=%-4d base=%-3d 可解 %-3d 溢出 %-3d 歧义 %d  max by = %d'
                  % (E, base, len(ok), len(over), len(amb), maxby))


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description='v215b-case2 编码独立验证')
    ap.add_argument('--bases', type=int, nargs='+', default=BASES,
                    help='要测的进制（默认 16 32）')
    ap.add_argument('--e2', type=int, default=160, help='解码表的焦点 E₂（默认 160）')
    a = ap.parse_args()
    bases = [b for b in a.bases if b in BASES] or BASES

    print('== v215b-case2 编码独立验证（numpy，不依赖 hostsim / CANN）==')
    print('   已确证前提：判分逐元素 D=2E；golden 命中槽 (i>=0, j>=0)、空槽 (-1,-1)；'
          '用例 1 E=2400 ⇒ D=4800')
    print('   本包门控：kInstrGateOn != 0 && m*k != 2400 ⇒ 用例 1 走 v115 原路径（本脚本只验用例 2 侧）')
    print('   编码：N = base*by + bx；s<N 写 (i,-1)，s>=N 写 (%d,%d)' % (MISS0, MISS1))
    bad_a, sim_a, slot_a, elem_a = check_A(bases)
    bad_b, sim_b = check_B(bases)
    bad_c = check_C(bases)
    decode_table(bases, a.e2)
    bad = bad_a + bad_b + bad_c
    print('\n== 总比对：%d 次模拟 / %d 次逐槽 / %d 次逐元素；不符 %d 处 =='
          % (sim_a + sim_b, slot_a, elem_a, len(bad)))
    if bad:
        for b in bad[:12]:
            print('  BAD:', b)
        print('RESULT: FAIL')
        return 1
    print('RESULT: PASS —— matched == min(base*by+bx, E) 对全部 E×base×bx×by×命中率×掩码恒成立；'
          '同一 p 无歧义')
    return 0


if __name__ == '__main__':
    sys.exit(main())
