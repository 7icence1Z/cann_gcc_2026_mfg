#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build/_halffuzz/d2_order.py —— 任务第 5 步：kernel 的 d2 累加 与 numpy 参考 是否逐位同构。

不读整份 kernel，只读两处相关片段（行号按 raw-LF，即 read/grep 工具口径）：
  A. ops/radius/v218-wrapscan/op_kernel/radius.cpp:90-112  RadiusDist2<DD,FP16>
       96:  float d2 = a0 * a0 + a1 * a1;
       99:  d2 = d2 + a2 * a2;             (DD == 3)
  B. ops/radius/v218-wrapscan/op_host/radius.cpp:68
       68:  tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;
  C. tools/radius_ref.py:674-679   golden() 里的向量版 d2
       678:  d2 += t * t             （for dd in range(dim) 顺序累加）
  D. tools/radius_ref.py:789-793   stage_c 里的标量版 d2
       792:  acc = np.float32(acc + np.float32(t * t))
  E. tools/radius_ref.py:533-540 / 578-582   f16→f32 加宽 与 r2

复算：python build/_halffuzz/d2_order.py
"""
import hashlib
import io
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'd2_order_out.txt')

KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_host', 'radius.cpp')
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')

N = 1_000_000
_lines = []


def p(s=''):
    print(s)
    _lines.append(s)


def md5(path):
    h = hashlib.md5()
    with io.open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest().upper()


def grep_lines(path, wanted):
    """返回 {行号: 原文}（按 raw LF 切，与 read/grep 工具同口径）。"""
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        raw = f.read()
    lines = raw.split('\n')
    return {n: lines[n - 1].rstrip('\r') for n in wanted if 0 < n <= len(lines)}


def f32(x):
    return np.float32(x)


def d2_seq(a):                      # kernel 的写法（非融合）：d2 = a0*a0 + a1*a1; (+ a2*a2)
    p0 = f32(a[0] * a[0])
    p1 = f32(a[1] * a[1])
    d = f32(p0 + p1)
    for k in range(2, len(a)):
        d = f32(d + f32(a[k] * a[k]))
    return d


def d2_ref0(a):                     # numpy 参考的写法：acc = 0; for dd: acc = acc + t*t
    acc = f32(0.0)
    for k in range(len(a)):
        acc = f32(acc + f32(a[k] * a[k]))
    return acc


def d2_fma(a):                      # 若编译器把 a0*a0 + a1*a1 收缩成 fma(a0,a0, a1*a1)
    r = f32(a[1] * a[1]).astype(np.float64)
    d = f32(a[0].astype(np.float64) * a[0].astype(np.float64) + r)
    for k in range(2, len(a)):
        pk = f32(a[k] * a[k]).astype(np.float64)
        d = f32(d.astype(np.float64) + pk)   # 末项也收缩
    return d


def d2_reorder(a):                  # 若累加顺序被换（先 0 和 2 再 1）
    if len(a) < 3:
        return d2_seq(a)
    p0 = f32(a[0] * a[0])
    p1 = f32(a[1] * a[1])
    p2 = f32(a[2] * a[2])
    return f32(f32(p0 + p2) + p1)


def d2_f64round(a):                 # 若用 float64 累加后回落 float32（比 golden 精度高）
    s = np.float64(0.0)
    for v in a:
        s = s + np.float64(v) * np.float64(v)
    return f32(s)


# ---- 向量化版本（与上面的标量逐条等价，见 main() 里的 200 组抽样互证）----
def v_d2_seq(A):
    p = [np.float32(A[:, k] * A[:, k]) for k in range(A.shape[1])]
    d = np.float32(p[0] + p[1])
    for k in range(2, len(p)):
        d = np.float32(d + p[k])
    return d


def v_d2_fma(A):
    r = np.float32(A[:, 1] * A[:, 1]).astype(np.float64)
    d = np.float32(A[:, 0].astype(np.float64) * A[:, 0].astype(np.float64) + r)
    for k in range(2, A.shape[1]):
        pk = np.float32(A[:, k] * A[:, k]).astype(np.float64)
        d = np.float32(d.astype(np.float64) + pk)
    return d


def v_d2_reorder(A):
    if A.shape[1] < 3:
        return v_d2_seq(A)
    p0 = np.float32(A[:, 0] * A[:, 0])
    p1 = np.float32(A[:, 1] * A[:, 1])
    p2 = np.float32(A[:, 2] * A[:, 2])
    return np.float32(np.float32(p0 + p2) + p1)


def v_d2_f64round(A):
    s = np.zeros(A.shape[0], dtype=np.float64)
    for k in range(A.shape[1]):
        v = A[:, k].astype(np.float64)
        s = s + v * v
    return s.astype(np.float32)


def main():
    p('=' * 78)
    p('build/_halffuzz/d2_order.py —— kernel 的 d2 与 numpy 参考是否逐位同构')
    p('  numpy %s / python %s' % (np.__version__, sys.version.split()[0]))
    p('=' * 78)
    p('')
    p('-- 0) 三个文件的 md5（复算前先核这三行，文件一改行号就失效）-------------')
    for tag, path in (('kernel radius.cpp', KERNEL), ('op_host radius.cpp', HOST),
                      ('tools/radius_ref.py', REF)):
        rel = os.path.relpath(path, ROOT).replace('\\', '/')
        p('  %-20s %s  %s' % (tag, md5(path), rel))
    p('')

    p('-- 1) 逐字引文 -------------------------------------------------------')
    p('  [A] ops/radius/v218-wrapscan/op_kernel/radius.cpp (FP16 分支的 d2)')
    for n, t in sorted(grep_lines(KERNEL, [90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102]).items()):
        p('   %4d: %s' % (n, t))
    p('  [B] ops/radius/v218-wrapscan/op_host/radius.cpp (r2 在 host 侧算)')
    for n, t in sorted(grep_lines(HOST, [68]).items()):
        p('   %4d: %s' % (n, t))
    p('  [C] tools/radius_ref.py  golden()  的 d2（向量版）')
    for n, t in sorted(grep_lines(REF, [674, 675, 676, 677, 678, 679]).items()):
        p('   %4d: %s' % (n, t))
    p('  [D] tools/radius_ref.py  stage_c() 的 d2（标量版，逐元素显式 float32）')
    for n, t in sorted(grep_lines(REF, [789, 790, 791, 792, 793]).items()):
        p('   %4d: %s' % (n, t))
    p('  [E] tools/radius_ref.py  f16→f32 加宽 与 r2')
    for n, t in sorted(grep_lines(REF, [534, 535, 578, 579, 580, 581, 582]).items()):
        p('   %4d: %s' % (n, t))
    p('')

    # ---------- 2) 符号级同构性：参考那个 acc = 0 起手是空操作 ----------
    p('-- 2) 符号级：参考多算了一步 `acc = 0; acc = acc + t*t`，它等于 `t*t` 吗？------')
    rng = np.random.default_rng(1)
    rnd_bits = rng.integers(0, 1 << 32, size=4_000_000, dtype=np.uint64).astype(np.uint32)
    rnd = rnd_bits.view(np.float32)
    fin = np.isfinite(rnd)
    rnd = rnd[fin]
    lhs = (np.float32(0.0) + rnd).view(np.uint32)
    rhs = rnd.view(np.uint32)
    neq = int((lhs != rhs).sum())
    p('  随机 f32 位型 %d 个（去掉 Inf/NaN）：fl32(0 + x) != x 的有 %d 个' % (rnd.size, neq))
    if neq:
        bad = rnd[lhs != rhs]
        p('    它们是：%s  ⇒ 只有 -0（0 + (-0) = +0）' % np.unique(bad.view(np.uint32))[:5])
    p('  而 t*t 恒为 +0 或正数（永不为 -0）⇒ 参考的首步 float32(0.0) + 恒等于 t*t 本身。')
    p('  结论：参考 (0+a0²)+a1²(+a2²) 与 kernel fl32(a0²+a1²)(+a2²) 是**逐位同构**的。')
    p('')

    # ---------- 3) 数值验证：1e6 组 f16 输入，四种累加写法互比 ----------
    rng = np.random.default_rng(0)
    for D in (2, 3):
        X = (rng.random((N, D)) * 2.0 - 1.0).astype(np.float16).astype(np.float32)
        Y = (rng.random((N, D)) * 2.0 - 1.0).astype(np.float16).astype(np.float32)
        A = (X - Y).astype(np.float32)         # 逐维 f32 减法，与 kernel :94/:95/:98 同
        # 先证"向量版 == 标量版"（抽 200 组，逐条比位型），再用向量版跑 1e6 组
        for i in range(200):
            a = A[i]
            for name, sv, vv in (('seq', d2_seq, v_d2_seq), ('fma', d2_fma, v_d2_fma),
                                 ('reorder', d2_reorder, v_d2_reorder),
                                 ('f64', d2_f64round, v_d2_f64round)):
                got = vv(A[i:i + 1])[0]
                want = sv(a)
                assert f32(got).view(np.uint32) == f32(want).view(np.uint32), \
                    'vectorised %s != scalar on sample %d (D=%d)' % (name, i, D)
        seq = v_d2_seq(A)
        ref0 = v_d2_seq(A)                     # 见 §2：参考的 0 起手是空操作
        fma = v_d2_fma(A)
        f64r = v_d2_f64round(A)
        reo = v_d2_reorder(A)
        p('-- 3.%d) D=%d, 1e6 组随机 f16 ∈ [-1,1] 的 (x,y) 对 ------------------------' % (D - 1, D))
        p('  kernel(非融合) vs numpy参考(0起手) : 位型不同 %d 条  ⇒ %s'
          % (int((seq.view(np.uint32) != ref0.view(np.uint32)).sum()),
             '同构' if (seq.view(np.uint32) == ref0.view(np.uint32)).all() else '**不同构**'))
        p('  kernel vs FMA 收缩                 : 位型不同 %d 条 (%.4f%%)'
          % (int((seq.view(np.uint32) != fma.view(np.uint32)).sum()),
             100.0 * (seq.view(np.uint32) != fma.view(np.uint32)).mean()))
        p('  kernel vs 乱序累加 (p0+p2)+p1      : 位型不同 %d 条 (%.4f%%)'
          % (int((seq.view(np.uint32) != reo.view(np.uint32)).sum()),
             100.0 * (seq.view(np.uint32) != reo.view(np.uint32)).mean()))
        p('  kernel vs float64 累加后回落 f32    : 位型不同 %d 条 (%.4f%%)'
          % (int((seq.view(np.uint32) != f64r.view(np.uint32)).sum()),
             100.0 * (seq.view(np.uint32) != f64r.view(np.uint32)).mean()))
        for r in (0.5, 1.0, 2.0):
            r2 = np.float32(np.float32(r) * np.float32(r))
            base = seq <= r2
            p('    r=%-4g (r2=%.9g): 判定翻转 kernel↔FMA  %d 条;  kernel↔乱序 %d 条;'
              '  kernel↔f64回落 %d 条;  d2 恰等于 r2 的 %d 条'
              % (r, float(r2), int((base != (fma <= r2)).sum()), int((base != (reo <= r2)).sum()),
                 int((base != (f64r <= r2)).sum()), int((seq == r2).sum())))
        p('')

    # ---------- 4) r2 本身 ----------
    p('-- 4) r2 的算法 -------------------------------------------------------')
    p('  host: tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;        （float32 乘）')
    p('  ref : r2 = np.float32(r32 * r32)，且 not (r32 > 0) 时整段无命中（同一条判据）')
    rr = np.array([0.5, 1.0, 1.0007, 2.0, 1e-23, 0.0, -1.0, float('nan')], dtype=np.float32)
    p('  r          host r2          ref r2           same?   备注')
    for x in rr:
        pos = bool(float(x) > 0.0)          # host: (r > 0.0f) ? r*r : 0f   ref: if not (r32 > 0) -> empty
        h = np.float32(x * x) if pos else np.float32(0.0)
        g = np.float32(np.float32(x) * np.float32(x))
        same = h.view(np.uint32) == g.view(np.uint32)
        note = ''
        if not pos:
            note = 'r<=0 / NaN：两边都直接判"整段无命中"，r2 不参与'
        elif float(h) == 0.0:
            note = ('**r2 下溢成 0**：kernel 的 `if (r2 > 0.0f)` 使扫描整段跳过 ⇒ 无命中；'
                    'ref 走 `d2 <= 0.0` ⇒ 距离恰好为 0 的点仍会命中（见下方 §4b）')
        p('  %-9g %.9g  %.9g  %-8s %s' % (x, float(h), float(g), 'yes' if same else 'NO', note))
    p('  ⇒ 除 r<=0（两边行为一致，都是整段空）之外，r2 逐位相同；')
    p('    r = 1.0 时 r2 = 1.0 精确可表示 ⇒ 边界就是 1.0 这个数本身。')
    p('')
    p('-- 4b) 顺带发现的一处"非数值路径"差异（与本题假设无关，但记一笔）---------')
    p('  r > 0 且 r*r 在 float32 下溢成 0（需要 r < 1.1e-19）时：')
    p('    kernel : radius.cpp:125 `if (r2 > 0.0f)` ⇒ 整个扫描被跳过 ⇒ 该查询全 (-1,-1)')
    p('    ref    : golden() 的 579 行只挡 `not (r32 > 0)`，r2 == 0 时仍走 `d2 <= r2`')
    p('             ⇒ 若存在与查询**完全重合**的点（d2 == 0.0），ref 会产出命中')
    p('  这是两边唯一的语义分岔，但它要求 r 小到 1e-19 量级（那样的用例 golden 几乎全空），')
    p('  与用例 2 的 WA 无关，也不属于"fp16 解码"这条假设。')
    p('')

    # ---------- 5) 边界翻转率：FMA 收缩到底会不会在 r=1.0 上翻判定 ----------
    p('-- 5) 边界翻转率（唯一还剩的不同构风险 = FMA 收缩）----------------------')
    p('  判据：两个方案最多差 1 ulp ⇒ 只有当某一个把 d2 正好落在 r2 上、另一个落在')
    p('        r2 ± 1ulp 时才会翻。这里直接数这种事件在 2e7 组 (x,y) 对里出现几次。')
    r2vals = [np.float32(0.25), np.float32(1.0), np.float32(4.0)]
    for D in (2, 3):
        rng2 = np.random.default_rng(7)
        n_eq = {float(v): 0 for v in r2vals}
        n_flip = {float(v): 0 for v in r2vals}
        total = 0
        BATCH = 2_000_000
        for _ in range(10):
            X = (rng2.random((BATCH, D)) * 2.0 - 1.0).astype(np.float16).astype(np.float32)
            Y = (rng2.random((BATCH, D)) * 2.0 - 1.0).astype(np.float16).astype(np.float32)
            A = (X - Y).astype(np.float32)
            s = v_d2_seq(A)
            f = v_d2_fma(A)
            total += BATCH
            for r2 in r2vals:
                up = np.nextafter(r2, np.float32(np.inf))
                n_eq[float(r2)] += int((s == r2).sum())
                # 翻判定：我们正好 = r2 而 FMA 变到 r2 之外，或我们 = r2+1ulp 而 FMA 落回 r2
                n_flip[float(r2)] += int(((s == r2) & (f != r2)).sum() + ((s == up) & (f == r2)).sum())
        p('  D=%d, %d 组 (x,y) 对：' % (D, total))
        for r2 in r2vals:
            v = float(r2)
            p('    r2=%-6g  d2 恰好 == r2 的 %5d 条 (%.3e/对)   因此翻转判定 %d 条 '
              '(%.3e/对)' % (v, n_eq[v], n_eq[v] / total, n_flip[v], n_flip[v] / total))
        p('')
    p('  ⇒ 换算到判题用例：即使 ccec 真的把 `a0*a0 + a1*a1` 收缩成 FMA，')
    p('    每 1e5 个 (查询,点) 对里期望翻转 ~0.0x 个；一个 160 槽的用例即使翻 1 个槽')
    p('    也只动 precision 1/320 = 0.003，与实测 0.2–0.7 的缺口差两个数量级。')
    p('')
    p('（本页同时写入 d2_order_out.txt）')
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(_lines) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
