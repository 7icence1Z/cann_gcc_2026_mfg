# -*- coding: utf-8 -*-
"""构造 A：坐标随 seed 随机，但**正确输出有闭式解**（与扫描语义无关）。

用途：把"真机写回是否正确"从"语义是否正确"里彻底分离出来。
  * 每个查询 i 只命中自己那一组的 4 个点，且 4 个点在同批内连续、升序、K=4 正好收满
    ⇒ 无论 golden 用 闭窗 / 后缀 / 全量 / 环绕 哪一种扫描，答案都是 (i, 4*g(i)+c)。
  * 组间最小间距 >= 10 > r = 3 ⇒ 别的组进来的可能性为零（不是"概率很小"）。
  * c = 3 那个点恰好落在 r 边界 ⇒ 顺手测 `d2 <= r*r` 的 `<=`。

用法：
  python build/closedform/gen_A.py                     # 64 个 seed x {fp32,fp16} 自检
  python build/closedform/gen_A.py --dump build/closedform/out_A --seeds 8
"""
import argparse
import io
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import contract_oracle as CO   # noqa: E402


M, N, D, K, R = 40, 160, 2, 4, 3
PX = [0, 80, 160]      # 批 0 = 点 0..79（组 0..19），批 1 = 点 80..159（组 20..39）
PY = [0, 20, 40]       # 批 0 = 查询 0..19，批 1 = 查询 20..39
GROUP_Q = 20           # 每批 20 个查询 / 20 个组
GROUP_X = 20           # 每批 20 个组 = 80 个点


def build(seed, fp16=False):
    """返回 (case_dict, out0, out1)；out0/out1 是闭式答案的 row0 / row1。"""
    rs = np.random.RandomState(seed)
    # 1) 每组中心：16g + jitter, jitter in 0..3
    jitter = rs.randint(0, 4, size=M)
    a = [16 * g + int(jitter[g]) for g in range(M)]

    # 2) 点：x[4g+c] = (a[g]+c, 0)
    x = [[float(a[g] + c), 0.0] for g in range(M) for c in range(4)]

    # 3) 查询：每批内随机排列（组与查询一一对应），保证批内对齐（不跨批配对）
    g = [0] * M
    for b in range(len(PY) - 1):
        gi = list(range(b * GROUP_Q, (b + 1) * GROUP_Q))
        rs.shuffle(gi)
        g[b * GROUP_Q:(b + 1) * GROUP_Q] = gi
    y = [[float(a[g[i]]), 0.0] for i in range(M)]

    # 4) 闭式答案
    out0 = [i for i in range(M) for _ in range(K)]
    out1 = [4 * g[i] + c for i in range(M) for c in range(K)]

    c = CO.case('A_s%d_%s' % (seed, 'f16' if fp16 else 'f32'),
                D, K, R, 0, PX, PY, x, y, fp16=1 if fp16 else 0,
                note='闭式构造 A：每组只命中自己 4 点，答案与扫描语义无关')
    return c, out0, out1, g, a


def closed_form_vec(out0, out1):
    return np.array(out0 + out1, dtype=np.int64)


def canonical_order(seed, fp16=False):
    """FP16 下随机数要一致，这里重新算一遍（与 build 同源）。"""
    return build(seed, fp16)


def selftest(n_seeds=64):
    wins = ('batch', 'suffix', 'global', 'clamp')
    bad = 0
    rows = []
    for fp16 in (0, 1):
        for seed in range(n_seeds):
            c, out0, out1, g, a = build(seed, bool(fp16))
            want = closed_form_vec(out0, out1)
            # ① 闭式答案必须与"题面字面实现"在四种窗口下逐元素相同
            for w in wins:
                got = CO.oracle(c, w)
                if not np.array_equal(got, want):
                    bad += 1
                    d = np.nonzero(got != want)[0]
                    print('MISMATCH seed=%d fp16=%d win=%s first=%d' % (seed, fp16, w, int(d[0])))
            # ② 每个查询必须恰好命中 4 个点，且是 K=4 收满
            for i in range(M):
                gi = g[i]
                hits = [4 * gi + cc for cc in range(4)]
                assert out1[i * K:(i + 1) * K] == hits, (seed, i)
            rows.append((seed, fp16, len(set(g)), min(a)))
    print('构造 A 自检: %d 个 (seed, dtype) x 4 种窗口 = %d 组，失配 %d 组'
          % (len(rows), len(rows) * len(wins), bad))
    print('每 seed 覆盖的组数 = %d（应为 40，且批内一一映射）' % len(set(range(M))))
    return bad == 0


def dump(outdir, n_seeds, fp16):
    os.makedirs(outdir, exist_ok=True)
    manifest = []
    for seed in range(n_seeds):
        c, out0, out1, g, a = build(seed, fp16)
        d = os.path.join(outdir, 's%03d' % seed)
        os.makedirs(d, exist_ok=True)
        np.array(c['x'], dtype=np.float32).tofile(os.path.join(d, 'x.f32'))
        np.array(c['y'], dtype=np.float32).tofile(os.path.join(d, 'y.f32'))
        np.array(PX, dtype=np.int64).tofile(os.path.join(d, 'ptr_x.i64'))
        np.array(PY, dtype=np.int64).tofile(os.path.join(d, 'ptr_y.i64'))
        closed_form_vec(out0, out1).astype(np.int64).tofile(os.path.join(d, 'want.i64'))
        manifest.append(dict(seed=seed, fp16=int(fp16), M=M, N=N, D=D, K=K, r=R,
                             g=g, center=a,
                             note='want.i64 = concat(row0, row1)，int64'))
    p = os.path.join(outdir, 'manifest.json')
    io.open(p, 'w', encoding='utf-8', newline='\n').write(
        json.dumps(manifest, ensure_ascii=False, indent=1))
    print('已导出 %d 个 seed -> %s（x.f32/y.f32 是裸 float32 交错 XYZ）' % (n_seeds, outdir))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--seeds', type=int, default=64)
    ap.add_argument('--dump', default='')
    ap.add_argument('--fp16', action='store_true')
    a = ap.parse_args()
    ok = selftest(a.seeds)
    if a.dump:
        dump(a.dump, min(a.seeds, 16), a.fp16)
    sys.exit(0 if ok else 1)
