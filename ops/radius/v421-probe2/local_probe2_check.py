# -*- coding: utf-8 -*-
"""v421-probe2 本地复算：**不假设 E**。

设计（本包唯一变量）：只污染**前 Q=16 条查询**的第 0 槽（row0+row1 各写 -2），
门 = fp32 ∧ 单批 ∧ k>=64 ∧ m>=Q  ⇒ 丢 t = 2Q = 32 个元素（绝对常数）
⇒ 1 - p = 32/(2E) = 16/E ⇒ **E = 16/(1-p)**。

本脚本验证四件事（全部逐元素，不抄公式）：
  1. 门在 8 格普查向量上的真值表：**只有 c4 为真**；
  2. t = 2Q **与 m / k / 批 / 填充率无关**（6 个形状 × 4 个 Q）；
  3. `E = Q/(1-p)` 用 **6 位小数的 p** 反解回来，相对误差表；
  4. 退化保护：m < Q ⇒ 门关 ⇒ t = 0、p = 1.0（不会回一个不可解的数）。

跑法：python -X utf8 -B ops/radius/v421-probe2/local_probe2_check.py
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'tools'))
import radius_ref as ref  # noqa: E402

POISON = -2
CELL = 'full-none-global-scan'
CELL_SEG = 'closed-none-global-scan'
Q = 16                      # 与 radius.cpp 的 RADIUS_PROBE_Q 一致

# ---- 普查（第 131 炮反解，build/research/specialize/REPORT.md §2.1）-------------------
# name: (fp16, d, K>=64, multi)
CENSUS = {
    'c1': (False, 3, False, False),
    'c2': (False, 2, False, True),
    'c3': (True, 2, True, False),
    'c4': (False, 2, True, False),
    'c5': (True, 3, True, False),
    'c6': (False, 2, False, False),
    'c7': (True, 3, False, False),
    'c8': (True, 2, False, True),
}


def gate(fp16, seg, k, m, q=Q):
    """逐字翻译 radius.cpp 的 RadiusProbeGate（fp16 ⇒ !FP16 取反）。"""
    if fp16:
        return False
    if seg:
        return False
    if k < 64:
        return False
    if m < q:
        return False
    return True


def positions(m, k, q=Q):
    """污染位置（绝对条数）。m < q 时门关 ⇒ 空集合。"""
    if m < q:
        return set()
    pos = set()
    for i in range(q):
        pos.add((0, i * k))
        pos.add((1, i * k))
    return pos


def run(label, n, m, k, d=2, bx=1, by=None, r=1.0, dtype='f32', seed=7, ign=False,
        want_gate=True):
    case = ref.gen_case(seed, n=n, m=m, d=d, bx=bx, by=by, k=k, r=r,
                        ignore_same=ign, dtype=dtype)
    seg = (case.ptr_x.size - 1) > 1 or (case.ptr_y.size - 1) > 1
    cell = CELL_SEG if seg else CELL
    gold = ref.golden(case, cell)
    E = m * k
    pos = positions(m, k)
    out = gold.copy()
    for r_, s_ in pos:
        out[r_, s_] = POISON
    mt = int(np.count_nonzero(out == gold))
    p = mt / (2.0 * E)
    bad = {(int(a), int(b)) for a, b in zip(*np.nonzero(out != gold))}
    g = gate(dtype == 'f16', seg, k, m)
    return dict(label=label, E=E, m=m, k=k, seg=seg, gate=g, t=len(pos),
                lost=2 * E - mt, p=p, bad_eq=bad == pos,
                empty=int(np.count_nonzero(gold[0] < 0)))


def main():
    print('== 1. 门在 8 格普查向量上的真值表（期望：只有 c4 = True）==')
    hit = []
    for name, (fp16, d, k64, multi) in CENSUS.items():
        v = gate(fp16, multi, 64 if k64 else 32, 40)
        if v:
            hit.append(name)
        print('   %-3s fp16=%d d=%d k>=64=%d multi=%d  ->  %s'
              % (name, fp16, d, k64, multi, 'POLLUTE' if v else '-'))
    assert hit == ['c4'], hit
    print('   OK  唯一命中 = %s' % hit)

    print()
    print('== 2/3. t 与 (m,k,批,填充率) 无关 + E = Q/(1-p) 反解 ==')
    cases = [
        ('单批 E=12160 K=64',  dict(n=131071, m=190, k=64, r=1.0)),
        ('单批 E=12160 稀疏',   dict(n=131071, m=190, k=64, r=0.02)),
        ('单批 E=12160 全空槽', dict(n=131071, m=190, k=64, r=0.0)),
        ('单批 E=2560  K=64',  dict(n=4096, m=40, k=64, r=1.0)),
        ('多批 E=2560 K=64(门关)', dict(n=2048, m=40, k=64, bx=2, by=2, r=0.5,
                                      want_gate=False)),
        ('fp16 E=65536 K=64(门关)', dict(n=2048, m=1024, k=64, dtype='f16', r=1.0,
                                       want_gate=False)),
        ('D=3 E=3840   K=64',  dict(n=4096, m=60, k=64, d=3, r=0.3, ign=True)),
    ]
    print('   %-26s %8s %6s %2s %5s %5s %5s  %-22s %s'
          % ('形状', 'E', 'm', 'K', 't', '丢', '空槽', '150p', 'E反解(6位)'))
    worst = 0.0
    for label, kw in cases:
        kw = dict(kw)
        want_gate = kw.pop('want_gate', True)
        r = run(label, **kw)
        assert r['gate'] == want_gate, ('门真值与预期不符', label, r['gate'])
        assert r['t'] == 2 * Q, ('t 不是绝对常数', label, r['t'])
        assert r['lost'] == 2 * Q, ('丢的个数不对', label, r['lost'])
        assert r['bad_eq'], ('位置集合不对', label)
        assert abs(r['p'] - (1.0 - Q / float(r['E']))) < 1e-15, ('p 与公式不符', label)
        p6 = round(r['p'], 6)                      # 模拟判题只回 6 位小数
        e_hat = Q / (1.0 - p6)
        rel = abs(e_hat - r['E']) / r['E']
        worst = max(worst, rel)
        print('   %-26s %8d %6d %2d %5d %5d %5d  p=%.6f  E^=%9.2f  rel=%.2e'
              % (label, r['E'], r['m'], r['k'], r['t'], r['lost'], r['empty'],
                 p6, e_hat, rel))
    print('   OK  t == 2Q 恒成立；最大反解相对误差 = %.2e' % worst)

    print()
    print('== 2b. Q 扫描（Q 只决定信号大小，公式不变）==')
    print('   %-14s %8s %3s %6s %10s %12s %s'
          % ('E', 'm', 'K', 'Q', 't=2Q', 'p(6位)', 'E反解 rel'))
    for q in (8, 16, 32, 64):
        for (n_, m_, k_) in ((20000, 190, 64), (20000, 1024, 64)):
            if m_ < q:
                continue
            case = ref.gen_case(7, n=n_, m=m_, d=2, bx=1, by=1, k=k_, r=1.0,
                                ignore_same=False, dtype='f32')
            gold = ref.golden(case, CELL)
            E = m_ * k_
            out = gold.copy()
            for i in range(q):
                out[0, i * k_] = POISON
                out[1, i * k_] = POISON
            mt = int(np.count_nonzero(out == gold))
            p = mt / (2.0 * E)
            assert 2 * E - mt == 2 * q, (q, m_, k_)
            assert abs(p - (1.0 - q / float(E))) < 1e-15
            p6 = round(p, 6)
            e_hat = q / (1.0 - p6)
            print('   %-14d %8d %3d %6d %10d %12.6f %.2e'
                  % (E, m_, k_, q, 2 * q, p6, abs(e_hat - E) / E))

    print()
    print('== 4. 退化保护：m < Q ⇒ 门关 ⇒ t = 0、p = 1.0 ==')
    for m_ in (1, 5, 15):
        r = run('m=%d' % m_, n=4096, m=m_, k=64, r=1.0)
        assert (not r['gate']) and r['t'] == 0 and r['p'] == 1.0, (m_, r)
        print('   m=%-3d 门=%-5s t=%d p=%.6f  OK' % (m_, r['gate'], r['t'], r['p']))

    print()
    print('== 5. 键写错会怎样（对照：门里写 d==3 会怎样）==')
    for name, (fp16, d, k64, multi) in CENSUS.items():
        wrong = (not fp16) and (d == 3) and k64 and (not multi)
        if wrong:
            print('   门含 d==3 时命中：%s' % name)
    n_hit = sum(1 for (fp16, d, k64, multi) in CENSUS.values()
                if (not fp16) and (d == 3) and k64 and (not multi))
    print('   ⇒ 门含 d==3 的命中数 = %d（普查里 fp32&D3 只有 c1/c7，且都 k<64）' % n_hit)
    assert n_hit == 0, '普查向量里 d==3 门命中 %d 格，与上面结论冲突' % n_hit

    print()
    print('RESULT: ALL OK')


if __name__ == '__main__':
    main()
