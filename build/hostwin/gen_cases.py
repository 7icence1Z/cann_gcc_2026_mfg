#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""[v170-hostwin] TP1 用例生成器（从零写，不依赖任何已有用例文件）。

输出：build/hostwin/cases/case_NNN.txt（hostsim IO 格式）+ build/hostwin/cases/manifest.json

IO 文件格式（由 tools/radius_hostsim.py 的 IO_MAIN 定义，按 token 读，空白分隔）：
    N M D K IGN DTYPE   R_HEX   BX BY   ptr_x[0..BX]   ptr_y[0..BY]   X_HEX   Y_HEX
其中 R_HEX = float.hex()；X_HEX/Y_HEX 是原始小端字节的连续十六进制。

覆盖轴（对应验收要求的"覆盖"清单）：
    D = 2 / 3；dtype = f32 / f16；bx = 1；bx > 1；by > bx；含空 batch；
    M*K 很小 / 很大；r = 0；ign = 0 / 1；以及 d2 恰好 == r*r 的等号边界、重复点、
    N=0 / M=0、r 极大 / 极小、单点批、批数远大于点数等退化形态。
"""
import json
import os
import random

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.join(HERE, 'cases')

RNG = random.Random(20261117)


# ---------------------------------------------------------------- 批次切分
def _composition(rng, total, parts):
    """把 total 个点随机切成 parts 个非负段（stars and bars，允许空段）。"""
    if parts <= 1:
        return [total]
    cuts = sorted(rng.sample(range(total + parts - 1), parts - 1))
    sizes, prev = [], -1
    for c in cuts:
        sizes.append(c - prev - 1)
        prev = c
    sizes.append(total + parts - 2 - prev)
    return sizes


def make_batches(rng, total, parts, zero_idx=(), one_idx=()):
    """把 total 个点切成 parts 个非负段（允许空批），可强制若干段为 0 / 1。

    约束不可行（例如要求 12 个单点批但只有 9 个点）时，逐步丢弃约束而不是报错 ——
    生成器只负责造用例，不该因为一条定向用例写得过火就整体失败。
    """
    if parts <= 1:
        return [total]
    zeros = [i for i in zero_idx if 0 <= i < parts]
    ones = [i for i in one_idx if 0 <= i < parts and i not in zeros]
    while len(zeros) + len(ones) > parts or total - len(ones) < 0 or (
            not [i for i in range(parts) if i not in zeros and i not in ones]
            and total - len(ones) != 0):
        if ones:
            ones.pop(0)
        elif zeros:
            zeros.pop(0)
        else:
            return _composition(rng, total, parts)
    sizes = [0] * parts
    for i in ones:
        sizes[i] = 1
    free = [i for i in range(parts) if i not in zeros and i not in ones]
    rem = total - len(ones)
    sub = _composition(rng, rem, len(free)) if free else []
    for i, v in zip(free, sub):
        sizes[i] = v
    if sum(sizes) != total or min(sizes) < 0:      # 理论不可达；兜底成纯随机切分
        return _composition(rng, total, parts)
    return sizes


# ---------------------------------------------------------------- 坐标生成
def gen_coords(rng, count, dim, kind):
    if kind == 'grid':
        palette = [0.0, 0.5, 1.0, 2.0, -1.0]
        return [[rng.choice(palette) for _ in range(dim)] for _ in range(count)]
    if kind == 'dup':
        base = [[rng.randint(-2, 2) * 0.5 for _ in range(dim)] for _ in range(3)]
        return [list(rng.choice(base)) for _ in range(count)]
    if kind == 'tight':
        return [[rng.uniform(-0.01, 0.01) for _ in range(dim)] for _ in range(count)]
    return [[rng.uniform(-1.0, 1.0) for _ in range(dim)] for _ in range(count)]


def quantize(vals, fp16):
    if fp16:
        return np.asarray(vals, dtype=np.float32).astype(np.float16)
    return np.asarray(vals, dtype=np.float32)


# ---------------------------------------------------------------- 单个用例
def build_case(spec):
    rng = RNG
    # 题面：N, M ∈ [1, 1e6]。N=0 在 IO 格式里无法表达（X_HEX 会是空 token，
    # 驱动按 token 读会错位），所以这里钳到 1 —— 空批（ptr 相邻相等）仍然照测。
    N = max(1, spec['N'])
    M = spec['M']
    D, K = spec['D'], spec['K']
    bx, by = spec['bx'], spec['by']

    xs = gen_coords(rng, N, D, spec.get('xkind', 'uniform'))
    if spec.get('ycopy'):
        # y 从 x 里取行（ign=1 的"同一点集"语义；也可测重复点）
        ys = [list(xs[rng.randrange(N)]) if N else [0.0] * D for _ in range(M)]
    else:
        ys = gen_coords(rng, M, D, spec.get('ykind', spec.get('xkind', 'uniform')))

    xz, xo = spec.get('xzero', ()), spec.get('xone', ())
    yz, yo = spec.get('yzero', ()), spec.get('yone', ())
    nx = make_batches(rng, N, bx, zero_idx=xz, one_idx=xo)
    ny = make_batches(rng, M, by, zero_idx=yz, one_idx=yo)
    px = [0]
    for v in nx:
        px.append(px[-1] + v)
    py = [0]
    for v in ny:
        py.append(py[-1] + v)
    assert px[-1] == N and py[-1] == M

    fp16 = spec['fp16']
    dtype = 'f16' if fp16 else 'f32'
    xa = quantize(xs, fp16)
    ya = quantize(ys, fp16)
    r = float(np.float32(spec['r']))
    r_hex = float(r).hex()

    lines = [
        '%d %d %d %d %d %s' % (N, M, D, K, 1 if spec['ign'] else 0, dtype),
        r_hex,
        '%d %d' % (bx, by),
        ' '.join(str(v) for v in px),
        ' '.join(str(v) for v in py),
        xa.tobytes().hex(),
        ya.tobytes().hex(),
    ]
    tag = spec['tag']
    name = 'case_%03d.txt' % spec['idx']
    with open(os.path.join(CASES, name), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')

    return {
        'file': name, 'tag': tag, 'N': N, 'M': M, 'D': D, 'K': K,
        'ign': int(bool(spec['ign'])), 'dtype': dtype, 'r': r,
        'bx': bx, 'by': by, 'E': M * K,
        'empty_batch': any(v == 0 for v in nx) or any(v == 0 for v in ny),
        'by_gt_bx': by > bx, 'bx_gt_1': bx > 1,
        'x_bounds': px, 'y_bounds': py,
    }


# ---------------------------------------------------------------- 用例清单
def make_specs():
    specs = []

    def add(tag, D, K, ign, fp16, N, M, bx, by, r, **kw):
        s = dict(tag=tag, D=D, K=K, ign=ign, fp16=fp16, N=N, M=M, bx=bx, by=by, r=r)
        s.update(kw)
        specs.append(s)
        return s

    # ---- A. 主轴网格：D×dtype×拓扑(bx=1 / bx>1 / by>bx)×ign×r(0 / 1) = 72 例 ----
    #   规模刻意小，保证 200 例总量能跑完；每条查询的命中形态由 r 与坐标决定。
    topo = [
        ('bx1', 1, 1),          # 单批：bx == 1 ⇒ 走"整段"路径
        ('bxbx', 3, 3),         # bx > 1 且 by == bx ⇒ 没有无主批
        ('bybx', 2, 5),         # ★ by > bx ⇒ 存在无主批（模式 0 = 空窗，模式 1 才有分歧）
    ]
    for D in (2, 3):
        for fp16 in (False, True):
            for tname, bx, by in topo:
                for ign in (0, 1):
                    for r in (0.0, 1.0):
                        add('grid/%s' % tname, D, 4, ign, fp16,
                            N=17 + D, M=9 + bx, bx=bx, by=by, r=r,
                            xkind='grid', ycopy=(ign == 1))

    # ---- B. first-K 截断：K 从 1 到 64；小 M*K 与大 M*K 各若干 ----
    for K in (1, 2, 3, 7, 32, 64):
        add('K=%d' % K, 2, K, 0, False, N=40, M=6, bx=1, by=1, r=1.0, xkind='tight')
    add('E-small', 2, 1, 1, False, N=1, M=1, bx=1, by=1, r=1.0)
    add('E-large', 2, 64, 0, False, N=300, M=400, bx=1, by=1, r=0.8)
    add('E-large-f16', 3, 32, 1, True, N=257, M=512, bx=2, by=2, r=0.8, ycopy=True)
    add('E-large-bigK', 2, 128, 0, False, N=50, M=200, bx=1, by=1, r=2.0)

    # ---- C. 批次拓扑（含空批、单点批、批数 >> 点数）----
    add('empty-middle', 2, 4, 1, False, N=20, M=15, bx=4, by=4, r=1.0,
        xzero=(1,), yzero=(2,), ycopy=True)
    add('empty-head-tail', 3, 4, 0, True, N=20, M=16, bx=5, by=3, r=1.0,
        xzero=(0, 4), yzero=(0, 2))
    add('single-point-batches', 2, 4, 1, False, N=12, M=12, bx=6, by=12, r=3.0,
        xone=tuple(range(6)), yone=tuple(range(12)), ycopy=True)
    add('many-batches-few-points', 2, 2, 0, False, N=5, M=4, bx=8, by=9, r=2.0)
    add('by-gt-bx-strong', 3, 8, 0, False, N=24, M=30, bx=2, by=7, r=1.0)
    add('by-gt-bx-strong-ign', 3, 8, 1, True, N=24, M=30, bx=2, by=7, r=1.0, ycopy=True)
    add('by-gt-bx-many-orphan', 2, 4, 1, False, N=18, M=40, bx=3, by=10, r=1.0,
        yzero=(4, 5), ycopy=True)
    add('bx-gt-by', 2, 4, 1, True, N=30, M=9, bx=7, by=2, r=1.0, ycopy=True)

    # ---- D. 等号边界：整数网格 + r=1 / r=2，d2 恰好 == r*r ----
    add('boundary-r1', 2, 8, 0, False, N=12, M=6, bx=1, by=1, r=1.0, xkind='grid')
    add('boundary-r2', 2, 8, 0, True, N=12, M=6, bx=1, by=1, r=2.0, xkind='grid')
    add('boundary-r1-sqrt2ish', 2, 8, 0, False, N=12, M=6, bx=1, by=1, r=1.5, xkind='grid')
    add('boundary-r1-batched', 2, 8, 1, False, N=12, M=9, bx=3, by=3, r=1.0,
        xkind='grid', ycopy=True)

    # ---- E. 退化 ----
    add('N=1', 2, 4, 0, False, N=1, M=5, bx=1, by=1, r=1.0)
    add('N=1-f16', 3, 4, 1, True, N=1, M=5, bx=1, by=1, r=1.0)
    add('M=0', 2, 4, 0, False, N=10, M=0, bx=1, by=1, r=1.0)
    add('M=0-batched', 3, 4, 1, True, N=10, M=0, bx=3, by=3, r=1.0)
    add('r=1e30', 3, 32, 0, False, N=12, M=5, bx=1, by=1, r=1e30)
    add('r=1e30-f16', 2, 32, 1, True, N=12, M=5, bx=1, by=1, r=1e30, ycopy=True)
    add('r=1e-8', 2, 8, 0, False, N=40, M=7, bx=1, by=1, r=1e-8)
    add('r=0-batched', 3, 8, 1, False, N=30, M=20, bx=4, by=6, r=0.0, ycopy=True)
    add('r=0-f16', 2, 8, 0, True, N=30, M=20, bx=1, by=1, r=0.0)

    # ---- F. 重复点 / 密集命中（first-K 在扫描序下的截断最容易在这里做错）----
    add('dups-tight', 2, 4, 0, False, N=30, M=20, bx=1, by=1, r=0.05, xkind='dup')
    add('dups-tight-ign', 2, 4, 1, True, N=30, M=20, bx=1, by=1, r=0.05,
        xkind='dup', ycopy=True)
    add('dups-batched', 3, 6, 1, False, N=36, M=24, bx=4, by=4, r=0.05,
        xkind='dup', ycopy=True)
    add('all-hit', 2, 16, 0, False, N=10, M=8, bx=1, by=1, r=1e30, xkind='tight')
    add('all-hit-batched', 2, 16, 0, True, N=10, M=8, bx=2, by=2, r=1e30, xkind='tight')

    # ---- G. 随机填充到 ≥ 200 例（每例独立抽参数，覆盖未被定向例覆盖的组合）----
    rand_i = 0
    while len(specs) < 205:
        rand_i += 1
        D = RNG.choice([2, 3])
        fp16 = RNG.random() < 0.5
        bx = RNG.choice([1, 1, 2, 2, 3, 4, 5, 7])
        by = RNG.choice([1, 2, 2, 3, 4, 5, 6, 9])
        N = RNG.choice([0, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89])
        M = RNG.choice([0, 1, 2, 3, 5, 8, 13, 21, 34, 55])
        K = RNG.choice([1, 2, 3, 4, 5, 8, 16, 32, 64])
        r = RNG.choice([0.0, 0.3, 1.0, 1.0, 1.5, 3.0, 1e30])
        ign = RNG.random() < 0.5
        if M * K > 60000:          # 控制单例输出规模（dump 体积 / 运行时间）
            continue
        xz = (RNG.randrange(bx),) if (bx >= 2 and RNG.random() < 0.5) else ()
        yz = (RNG.randrange(by),) if (by >= 2 and RNG.random() < 0.5) else ()
        xo = (RNG.randrange(bx),) if (bx >= 3 and RNG.random() < 0.3) else ()
        add('rand%d' % rand_i, D, K, int(ign), fp16, N, M, bx, by, r,
            xzero=xz, yzero=yz, xone=xo,
            xkind=RNG.choice(['uniform', 'grid', 'tight', 'dup']),
            ycopy=ign and RNG.random() < 0.7)
    for i, s in enumerate(specs):
        s['idx'] = i + 1
    return specs


def main():
    os.makedirs(CASES, exist_ok=True)
    for f in os.listdir(CASES):
        if f.endswith('.txt') or f.endswith('.json'):
            os.remove(os.path.join(CASES, f))
    specs = make_specs()
    manifest = [build_case(s) for s in specs]
    with open(os.path.join(CASES, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    def pct(n):
        return '%d (%.0f%%)' % (n, 100.0 * n / len(manifest))

    print('生成 %d 个用例 → %s' % (len(manifest), CASES))
    print('  D=2            :', pct(sum(c['D'] == 2 for c in manifest)))
    print('  D=3            :', pct(sum(c['D'] == 3 for c in manifest)))
    print('  f32 / f16      :', pct(sum(c['dtype'] == 'f32' for c in manifest)), '/',
          pct(sum(c['dtype'] == 'f16' for c in manifest)))
    print('  bx == 1        :', pct(sum(c['bx'] == 1 for c in manifest)))
    print('  bx > 1         :', pct(sum(c['bx'] > 1 for c in manifest)))
    print('  by > bx        :', pct(sum(c['by_gt_bx'] for c in manifest)))
    print('  含空 batch     :', pct(sum(c['empty_batch'] for c in manifest)))
    print('  ign 0 / 1      :', pct(sum(c['ign'] == 0 for c in manifest)), '/',
          pct(sum(c['ign'] == 1 for c in manifest)))
    print('  r == 0         :', pct(sum(c['r'] == 0.0 for c in manifest)))
    Es = [c['E'] for c in manifest]
    print('  M*K: min=%d max=%d 中位=%d' % (min(Es), max(Es), sorted(Es)[len(Es) // 2]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
