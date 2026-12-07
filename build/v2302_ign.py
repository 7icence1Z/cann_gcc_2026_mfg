# -*- coding: utf-8 -*-
"""`v2302-flat-idx-dynnb` 的 **bn=40 / c4 形态** 压测（判题拓扑，40 AIV）。

## 判据（v2，2026-12-03 改口径）

**只看 `ndiff`**：`ndiff == 0` ⇒ PASS，否则 FAIL。

⚠️ **`csrok`/`csrno` 不再当"臂进没进"的证据**：那两个计数是 `RadiusGlobalCSR` 的**返回值**
（v2302_pwprobe 实测：把 `pw` 门砸到 8 也一样 `ok=40`），`RadiusFlatIdx2` 返回 false 它照样是 true。
⇒ "臂真跑了"只能由 **`build/v2302_flatprobe.py`（每核 `over`/`stg`/`Σnqt == m`）** 或
**阈值破坏探针（`pw` 强制 ≤16 ⇒ `ndiff` 必须 >0）** 证明。这里只证**语义正确**。

## 用例族（每族都必须 PASS）

  float   —— 连续均匀浮点（±200）`m == n`：判题 c4 的坐标形态，但**不是**判题 c4 的形状
  diffmn  —— **`m != n`**：x 有 `m` 条查询、y 有 `n` 个点（判题 c4 = `n ∈ [16384,24576)`、`m = 24576`）
             ⇒ 这是 `v2293` 在判题机上**整臂回退**的那一格（旧门 `if (a.ignSame && m != n) return false`）
  dup     —— **大量重复坐标**（每个点复制一份 ⇒ 零距道恒 >= 2）
             ⇒ 这是 `v2293` 的第二个回退点（`zv > 1`）。旧法只能整臂回退，新法按 id 剔除必须**精确**
  lattice —— `ab2dt.cloud` 的 0.5 格点（n=24576 落 160801 格位 ⇒ ~1.9e3 对重复坐标）
  cluster —— 24568 点挤 ±63 + 8 个钉角点撑 bbox ⇒ 必然 `RCAP` 截断（前缀 = first-K 的靶向用例）

用法：`python -X utf8 -B build/v2302_ign.py [--r=0.02,0.05,0.09] [--kind=float,diffmn,dup]`
"""
import os
import sys

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2302-flat-idx-dynnb'
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_v2302')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS          # noqa: E402
import ab2dt as ab              # noqa: E402

RS.OUTD = ISO

N = 24576
M = 20000   # 只给 `diffmn` 用（必须 != N，否则那一族退化成 m == n，等于没测）
K = 64
RATIOS = [0.02, 0.05, 0.09]
KINDS = ['float', 'diffmn', 'dup', 'lattice', 'cluster']
for _a in sys.argv[1:]:
    if _a.startswith('--n='):
        N = int(_a[4:])
    elif _a.startswith('--m='):
        M = int(_a[4:])
    elif _a.startswith('--r='):
        RATIOS = [float(x) for x in _a[4:].split(',')]
    elif _a.startswith('--kind='):
        KINDS = _a[7:].split(',')


def mk_case(kind, n, m, r, ign, seed=7):
    """全部 f32 / D=2 / K=64 / 单批。`m == n` 时 x 与 y 是同一张表（`ignSame` 的原产地）。"""
    rng = np.random.default_rng(seed)
    if kind == 'lattice':
        return ab.case_of('ign-lat', n, n, 2, K, r, ign=ign, dtype='f32',
                          seed=seed, same=True, half=400)[1]
    if kind == 'cluster':
        g = np.empty((n, 2), dtype=np.float32)
        g[:n - 8] = rng.uniform(-63.0, 63.0, size=(n - 8, 2)).astype(np.float32)
        g[n - 8:] = np.array([[-200, -200], [200, 200], [-200, 200], [200, -200],
                              [-199, -199], [199, 199], [-199, 199], [199, -199]],
                             dtype=np.float32)
        return ab.REF._mk_case(g, g.copy(), r, K, [0, n], [0, n], ignore_same=ign, dtype='f32')
    if kind == 'dup':
        # 每个点复制一份（两份坐标逐位相同）⇒ 每条查询的零距道数 >= 2
        # ⇒ v2293 的 `zv > 1` 守卫**必然**置 over（整臂回退）；新实现必须按 id 只剔掉自己那一道。
        base = rng.uniform(-200.0, 200.0, size=(n // 2, 2)).astype(np.float32)
        g = np.concatenate([base, base], axis=0)          # [p0,p0,p1,p1,...]
        assert g.shape[0] == (n // 2) * 2
        return ab.REF._mk_case(g, g.copy(), r, K, [0, g.shape[0]], [0, g.shape[0]],
                               ignore_same=ign, dtype='f32')
    if kind == 'diffmn':
        # x 与 y 是**两张不同的表**（m != n）：判题 c4 的真形状
        gx = rng.uniform(-200.0, 200.0, size=(m, 2)).astype(np.float32)
        gy = rng.uniform(-200.0, 200.0, size=(n, 2)).astype(np.float32)
        return ab.REF._mk_case(gx, gy, r, K, [0, m], [0, n], ignore_same=ign, dtype='f32')
    g = rng.uniform(-200.0, 200.0, size=(n, 2)).astype(np.float32)
    return ab.REF._mk_case(g, g.copy(), r, K, [0, n], [0, n], ignore_same=ign, dtype='f32')


def main():
    exe, _dt = RS.build_exe(PKG, '_v2302ign')
    if not exe or not os.path.isfile(exe):
        print('RESULT: FAIL（编译失败）')
        return 1
    rows = []
    for kind in KINDS:
        for r in RATIOS:
            for ign in (0, 1):
                n = N
                m = M if kind == 'diffmn' else N
                c = mk_case(kind, n, m, r, ign)
                f = os.path.join(ISO, 'p_%s_%g_%d.txt' % (kind, r, ign))
                raw, err = ab.run(exe, c, f, 40)
                if raw is None:
                    rows.append((kind, r, ign, -1, -1, -2, 'FAIL'))
                    print('%-8s r=%-6g ign=%d  ndiff=??  RAW-None  %s' % (kind, r, ign, err[:60]))
                    continue
                st = RS.parse_all(err or '')
                ok = int(st.get('csrok', 0))
                no = int(st.get('csrno', 0))
                v = np.array([int(t) for t in raw.split()[1:]], dtype=np.int64)
                gg = ab.REF.golden(c, RS.cell_name(c)).reshape(-1)
                nd = int(np.count_nonzero(v != gg)) if v.size == gg.size else -1
                cls = 'PASS' if nd == 0 else 'FAIL'
                rows.append((kind, r, ign, ok, no, nd, cls))
                print('%-8s r=%-6g ign=%d  pts/q=%d/%d  ndiff=%6d  (csrok=%2d 供参考)  %s'
                      % (kind, r, ign, m, n, nd, ok, cls), flush=True)
    npass = sum(1 for x in rows if x[6] == 'PASS')
    nfail = len(rows) - npass
    gaps = []
    for kind in KINDS:
        for ign in (0, 1):
            if not any(x[0] == kind and x[2] == ign and x[6] == 'PASS' for x in rows):
                gaps.append('%s/ign=%d' % (kind, ign))
    print('-' * 96)
    print('总计 %d 行：PASS %d / FAIL %d' % (len(rows), npass, nfail))
    if gaps:
        print('失败/零覆盖（该族没有一行逐字节相同）：' + ' '.join(gaps))
    print('RESULT: ' + ('PASS' if (nfail == 0 and not gaps) else 'FAIL'))
    return 0 if (nfail == 0 and not gaps) else 1


if __name__ == '__main__':
    sys.exit(main())
