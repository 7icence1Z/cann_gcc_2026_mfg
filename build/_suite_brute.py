# -*- coding: utf-8 -*-
"""v547-brutevec 专用 A/B：补 `_suite_vec` 覆盖不到的格（`ignSame` / fp16 D=3 / bx=1+by>1 /
边界 n / 多核两行归属），**并证明新臂真的被执行 / 真的 fail-open**。

为什么要单开一个套件：
  * `_suite_vec` 的 29 格里 `ign=True` 只有两条，都是 `m=1025` ⇒ 新臂的 `m<=80` 闸把它们挡在外面
    ⇒ **`ignSame` 那条取出剔除在本臂里一次都没跑过**（这正是最容易写错的一条：漏了就多写一个槽）。
  * `_suite_vec` 的 fp16 格只有 D=2 会进闸（`f16-d2-n2049-k4`），而判题 **c7 是 fp16·D=3**
    ⇒ 必须单独补 fp16+D=3。
  * 判题 **c8 是 `bx=1 ∧ by>1`**（第 158 炮解开的形态），`_suite_vec` 全 `bx=by=1`。

**执行证明（不靠仪器注入）**：`shim2dt.h` 的 `g_n_cvi` 只数 `CreateVecIndex`，而全包唯一一处
活调用就是本臂的造表（`radius.cpp` L489）⇒ 列 B 跑到 `cvi > 0` 就等于**本臂真的接管了**；
反之闸不命中的格必须 `cvi == 0`（**fail-open 证明**）。

用法： python -X utf8 -B build\\_suite_brute.py [包名，默认 v547-brutevec] [-v]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
PKG = argv[0] if argv else 'v547-brutevec'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_brute')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/_suite_brute.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


def stats(err):
    """drv.cpp 把计数打在 `STAT/ST2/ST3/GATE` 四行里；`ab.parse_stat` 只认 `STAT`/`GATE`
    ⇒ 这里自己收 `ST2`/`ST3`（`cvi` 在 `ST3` 上）。"""
    d = {}
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln:
            continue
        if ln.split(' ', 1)[0] not in ('STAT', 'GATE', 'ST1', 'ST2', 'ST3'):
            continue
        for it in ln.split()[1:]:
            if '=' in it:
                k, v = it.split('=', 1)
                try:
                    d[k] = int(v)
                except ValueError:
                    pass
    return d


def case_of2(name, n, m, d, k, r, ign=False, dtype='f32', seed=1, bx=1, by=1,
             half=400, coincide=0, tailhit=False, nohit=False):
    """`ab.case_of` 的超集：多一个 `coincide`（把前 c 个查询的 `gx[i] = gy[i]`）。

    `coincide` 是**唯一能造出 `j == i` 命中**的办法：`ab.case_of` 的 `same=True` 要求 `n == m`，
    而闸要求 `n >= 256 ∧ m <= 80` ⇒ 两者互斥 ⇒ 必须用别的构造（否则 `ignSame` 那条永远测不到）。
    """
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    gy = ab.cloud(rng, m, d, half)
    if nohit:
        gy = (gy + np.float32(1000.0)).astype(np.float32)
    if coincide:
        gx = gx.copy()
        for i in range(min(coincide, n, m)):
            gx[i] = gy[i]
    if tailhit:
        gx = gx.copy()
        gx[n - 1] = gy[0]
    px = [int(round(n * i / bx)) for i in range(bx + 1)]
    py = [int(round(m * i / by)) for i in range(by + 1)]
    c = ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)
    return (name, c)


# name                   n     m    d  k   r     dt    ign  half bx by prb  bn  coin tail  gate
CASES = [
    # ---- 闸命中：本臂必须接管（cvi > 0）----
    ('brv-f16-d3-n1025',   1025, 33, 3, 8, 6.0,  'f16', False, 400, 1, 1, 1, 1, 0, False, True),
    ('brv-f16-d2-by4',     1025, 20, 2, 4, 6.0,  'f16', False, 400, 1, 4, 1, 1, 0, False, True),
    ('brv-f32-d3-by4',     1025, 33, 3, 8, 6.0,  'f32', False, 400, 1, 3, 1, 1, 0, False, True),
    ('brv-f32-d3-ign',     1025, 33, 3, 8, 6.0,  'f32', True,  400, 1, 1, 1, 1, 6, False, True),
    ('brv-f16-d3-ign',     1025, 33, 3, 8, 6.0,  'f16', True,  400, 1, 1, 1, 1, 6, False, True),
    ('brv-f32-d2-ign-full', 256, 75, 2, 8, 100.0,'f32', True,    4, 1, 1, 1, 1, 8, False, True),
    ('brv-f32-d3-fullk',    256, 75, 3, 32, 100.0,'f32', False,  4, 1, 1, 1, 1, 0, False, True),
    ('brv-f16-d2-fullk',    256, 20, 2, 8, 100.0,'f16', False,   4, 1, 1, 1, 1, 0, False, True),
    # r = 0 是**闸外**格：标量链 `if (r > 0.0f || r2 > 0.0f)` 不成立 ⇒ 一个命中都不判，
    #   而本臂会按 `d2 <= 0` 判出"完全重合点"⇒ **语义不同** ⇒ 必须被 `a.r > 0` 挡在外面。
    #   下面这两条（含 `coincide`：造出真实重合点）就是在证这件事：cvi 必须为 0 且输出相同。
    ('brv-f16-n4096',      4096, 33, 3, 32, 6.0, 'f16', False, 400, 1, 1, 1, 1, 0, False, True),
    ('brv-f32-n4096',      4096, 33, 2, 8, 6.0,  'f32', False, 400, 1, 1, 1, 1, 0, False, True),
    ('brv-f16-n257',        257, 33, 3, 8, 6.0,  'f16', False, 400, 1, 1, 1, 1, 0, False, True),
    ('brv-f16-tailhit',    1025, 33, 2, 4, 6.0,  'f16', False, 400, 1, 1, 1, 1, 0, True,  True),    ('brv-f32-bn40',       1025, 33, 3, 8, 6.0,  'f32', False, 400, 1, 1, 1, 40, 0, False, True),
    ('brv-f16-bn40-by4',   1025, 20, 3, 4, 6.0,  'f16', False, 400, 1, 4, 1, 40, 0, False, True),
    # ---- 闸不命中：本臂必须**一眼都不看**（cvi == 0，fail-open）----
    ('off-r0',             1025, 33, 3, 8, 0.0,  'f32', False, 400, 1, 1, 1, 1, 0, False, False),
    ('off-r0-coincide',    1025, 33, 3, 8, 0.0,  'f32', False, 400, 1, 1, 1, 1, 6, False, False),
    ('off-n4097',          4097, 33, 3, 8, 6.0,  'f32', False, 400, 1, 1, 1, 1, 0, False, False),
    ('off-m81',            1025, 81, 3, 8, 6.0,  'f32', False, 400, 1, 1, 1, 1, 0, False, False),
    ('off-k64',            1025, 33, 3, 64, 6.0, 'f32', False, 400, 1, 1, 1, 1, 0, False, False),
    ('off-bx2',            1025, 20, 2, 4, 6.0,  'f16', False, 400, 2, 1, 1, 1, 0, False, False),
    ('off-n255',            255, 33, 2, 8, 6.0,  'f32', False, 400, 1, 1, 1, 1, 0, False, False),
    ('off-ign-m81',        1025, 81, 3, 8, 6.0,  'f32', True,  400, 1, 1, 1, 1, 6, False, False),
]


def main():
    print('== 专用 A/B：%s   (%d 个用例 × 2 列) ==' % (PKG, len(CASES)))
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, half, bx, by, prb, bn, coin, tail, gated) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = case_of2(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, bx=bx, by=by,
                          half=half, coincide=coin, tailhit=tail)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, bn, 0, prb)
        rB, eB = ab.run(exB, c, oB, bn, 0, prb)
        if rA is None or rB is None:
            print('  %-20s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        st = stats(eB)
        cviA = stats(eA).get('cvi', 0)
        cviB = st.get('cvi', 0)
        same_bytes = (rA == rB)
        why = []
        if not same_bytes:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            why.append('首个差异 @ offset %d' % p)
            bad += 1
        if gated and cviB <= 0:
            why.append('**闸命中但新臂没跑**（cvi=0）')
            bad += 1
        if (not gated) and cviB != 0:
            why.append('**闸不该命中却跑了**（cvi=%d）' % cviB)
            bad += 1
        if cviA != 0:
            why.append('A 列居然有 CreateVecIndex（cvi=%d）' % cviA)
            bad += 1
        if VERBOSE or why:
            why.append('cvi=%d cmp=%d gmsk=%d' % (cviB, st.get('cmp', 0), st.get('gmsk', 0)))
        print('  %-20s A==B:%-5s 闸:%-3s %s' % (name, same_bytes, '命中' if gated else '放过',
                                               '  '.join(why)))
    print('')
    print('RESULT: %s   (%d 处不一致 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
