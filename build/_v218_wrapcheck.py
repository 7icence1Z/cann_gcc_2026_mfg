# -*- coding: utf-8 -*-
"""v218 环绕扫描的自建语义核验（**不是门禁项**，S6 矩阵里没有 wrap 格）。

做法（与 tools/cell_diff.py 完全同一条链路，只把"语义格"换成本文件里的 wrap 参考）：
  1. 用 ref_api.gen_case 生成 cell_diff 的同一批 12 个用例 → ref_api.dump_case 落文件；
  2. 用 tools/radius_hostsim.py --io-* 把**真 kernel** 编译成 build/radius_io.exe 并跑出输出；
  3. 与本文件里的 wrap 参考逐元素比。
参考语义（题面 + 本炮唯一变量）：
  扫描序 = xf, xf+1, …, n-1, 0, 1, …, xf-1（xf = ptr_x[b]，seg 开时）；b >= Bx ⇒ 整段空；
  自剔除沿用字面式 (j - xf) != (i - ptr_y[b])（第二段 j-xf < 0，故永不匹配）；
  取扫描序前 K；row0 = i、row1 = j（全局）；空槽 (-1,-1)。
自检：bx == 1 的用例上，本参考必须与 ref_api.golden(..., 'suffix-attrlocal-global-scan') 逐元素相同
      （因为 xf = px[0] = 0 ⇒ 环绕退化成纯升序全量扫）—— 这条用来验证本文件的参考本身没写错。
"""
import importlib.util
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.abspath(os.path.join(__file__, '..')))
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
WORK = os.path.join(ROOT, 'build', 'v218_wrapcheck')
IO_EXE = os.path.join(ROOT, 'build', 'radius_io.exe')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')

# cell_diff.PLAN 的同一批用例（保持逐字一致，便于与 S6 的表交叉核对）
PLAN = [
    dict(n=60, m=20, d=2, bx=1, by=1, k=8, r=1.0, ignore_same=False),
    dict(n=60, m=20, d=3, bx=1, by=1, k=8, r=1.0, ignore_same=True),
    dict(n=80, m=24, d=2, bx=2, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=80, m=24, d=2, bx=3, by=3, k=4, r=1.0, ignore_same=True),
    dict(n=50, m=18, d=2, bx=2, by=3, k=4, r=1.0, ignore_same=False),
    dict(n=50, m=18, d=2, bx=3, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=3, m=5, d=2, bx=4, by=4, k=2, r=2.0, ignore_same=False),
    dict(n=12, m=6, d=2, bx=2, by=2, k=32, r=5.0, ignore_same=False),
    dict(n=40, m=10, d=2, bx=2, by=2, k=6, r=0.0, ignore_same=False),
    dict(n=64, m=16, d=3, bx=2, by=2, k=4, r=1.0, ignore_same=True, dtype='f16'),
    dict(n=100, m=8, d=2, bx=5, by=5, k=3, r=1.2, ignore_same=False),
    dict(n=7, m=1, d=2, bx=1, by=1, k=1, r=10.0, ignore_same=False),
]


def load_ref():
    spec = importlib.util.spec_from_file_location(
        'ref_api', os.path.join(ROOT, 'tools', 'ref_api.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def wrap_golden(ref, case):
    """环绕扫描参考：scan order = [xf, n) + [0, xf)，first-K，row1 = 全局 j。"""
    x, y = ref._as_case_arrays(case)
    n, dim = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    k = int(case.k)
    out = np.full((2, m * k), -1, dtype=np.int64)
    if out.shape[1] == 0 or n == 0 or k == 0:
        return out
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    if px.size < 2:
        px = np.array([0, n], dtype=np.int64)
    if py.size < 2:
        py = np.array([0, m], dtype=np.int64)
    bx, by = int(px.size) - 1, int(py.size) - 1
    with np.errstate(over='ignore', invalid='ignore', under='ignore'):
        r32 = np.float32(case.r)
        if not (float(r32) > 0.0):
            return out
        r2 = np.float32(r32 * r32)
    b_of_i = np.searchsorted(py, np.arange(m, dtype=np.int64), side='right') - 1
    np.clip(b_of_i, 0, by - 1, out=b_of_i)
    for i in range(m):
        b = int(b_of_i[i])
        if b >= bx:                      # beyond='empty'
            continue
        xf, yb = int(px[b]), int(py[b])
        if xf > n:
            xf = n
        order = np.concatenate([np.arange(xf, n, dtype=np.int64),
                                np.arange(0, xf, dtype=np.int64)])
        if order.size == 0:
            continue
        xs = x[order]
        d2 = np.zeros(order.size, dtype=np.float32)
        for dd in range(dim):
            t = xs[:, dd] - y[i][dd]
            d2 += t * t
        hit = order[d2 <= r2]
        if hit.size and case.ignore_same:
            # 字面自剔除：(j - xf) == (i - yb) 才剔（第二段 j-xf<0 ⇒ 永不剔）
            hit = hit[(hit - xf) != (i - yb)]
        if hit.size == 0:
            continue
        hit = hit[:k]
        out[0, i * k:i * k + hit.size] = i
        out[1, i * k:i * k + hit.size] = hit
    return out


def main():
    ref = load_ref()
    os.makedirs(WORK, exist_ok=True)
    cases = []
    for i, kw in enumerate(PLAN):
        case = ref.gen_case(seed=9000 + i, **kw)
        cp = os.path.join(WORK, 'case%02d.txt' % i)
        ref.dump_case(case, cp)
        cases.append((i, kw, case, cp))

    env = dict(os.environ)
    env.setdefault('RADIUS_SEG', '1')
    env.setdefault('RADIUS_BXMODE', '1')
    env.setdefault('RADIUS_POLICY', 'suffixlocal')
    if os.path.exists(IO_EXE):
        os.remove(IO_EXE)
    cmd = [sys.executable, HOSTSIM, '--kernel', KERNEL, '--io-case', cases[0][3],
           '--io-out', os.path.join(WORK, '_build_out.txt'), '--io-bn', '1', '--keep']
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=env, cwd=ROOT)
    if not os.path.exists(IO_EXE):
        print('IO exe 没编出来：')
        print((p.stdout or '')[-3000:])
        print((p.stderr or '')[-3000:])
        return 2

    bad = 0
    print('%-6s %-46s %10s %10s' % ('case', 'shape', 'wrap-mism', 'sfx-identity'))
    for i, kw, case, cp in cases:
        op = os.path.join(WORK, 'out%02d.txt' % i)
        q = subprocess.run([IO_EXE, cp, op, '1'], capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        if q.returncode != 0:
            print('  case%02d IO 运行失败 rc=%d %s' % (i, q.returncode, (q.stderr or '')[-400:]))
            return 2
        got = ref.load_out(op)
        want = wrap_golden(ref, case)
        if got.shape != want.shape:
            print('  case%02d 形状不符 got=%s want=%s' % (i, got.shape, want.shape))
            return 2
        mism = int((got != want).sum())
        bad += mism
        # 自检：bx==1 时 wrap 参考必须等于 suffix-attrlocal-global-scan 格
        ident = ''
        if int(np.asarray(case.ptr_x).size) - 1 == 1:
            sfx = ref.golden(case, 'suffix-attrlocal-global-scan')
            ident = '0' if (np.asarray(sfx) == want).all() else 'DIFF(%d)' % int(
                (np.asarray(sfx) != want).sum())
        shape = 'bx=%d by=%d D=%d k=%d n=%d m=%d r=%s%s' % (
            kw['bx'], kw['by'], kw['d'], kw['k'], kw['n'], kw['m'], kw['r'],
            ' f16' if kw.get('dtype') == 'f16' else '')
        print('case%02d %-46s %10d %10s' % (i, shape, mism, ident))
        if mism:
            d = np.argwhere(got != want)
            print('        前 6 处不同 (row, slot) got/want: %s'
                  % [(int(a), int(b), int(got[a, b]), int(want[a, b])) for a, b in d[:6]])
    print('\n合计错元素 = %d（0 ⇒ 真 kernel 逐元素 = 环绕扫描参考）' % bad)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
