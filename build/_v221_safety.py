# -*- coding: utf-8 -*-
"""v221 用例 1 构造性安全 —— 本地 IO 亲测（不靠推理）。

A. 造一条 bx == by == 1 的用例：px[0] = 0 ⇒ 环绕起点 0 ⇒ 扫描序就是 [0,n) 升序
   ⇒ 排序是恒等操作 ⇒ v218 与 v221 输出必须逐字节相同。
B. 造一条 bx > 1（px[0] < px[1]）且 K 跨越环绕接缝的用例：批 1 查询的扫描序
   是 "px[1]..n-1, 0.."，前 K 个必然跨越接缝 ⇒ 排序真的改变输出
   ⇒ v218 与 v221 必须不同（证明分支不是死代码，纪律 8.3/8.5）。

同时做语义归因：v218 的输出应逐元素等于 wrap-attrlocal-global-scan 格，
v221 的应等于 wrap-attrlocal-global-scanidx 格。

所有 IO 走私有 BUILD 目录 build/_v221_io/<tag>，避开并发 agent 的共享 exe。
"""
import hashlib
import importlib.util
import io
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, 'build', '_v221_io')
V218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
V221 = os.path.join(ROOT, 'ops', 'radius', 'v221-wrapsorted', 'op_kernel', 'radius.cpp')
HARNESS = os.path.join(ROOT, 'build', '_v221_io.py')

ENV = dict(os.environ)
ENV['PYTHONIOENCODING'] = 'utf-8'
ENV['RADIUS_SEG'] = '1'        # 与 cell_diff/pre_submit 的 IO 环境一致
ENV['RADIUS_BXMODE'] = '1'
ENV['RADIUS_POLICY'] = 'suffixlocal'


def load_ref():
    spec = importlib.util.spec_from_file_location(
        'radius_ref_v221', os.path.join(ROOT, 'tools', 'radius_ref.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_and_run(ref, tag, kernel, case, out, bn=1):
    os.makedirs(WORK, exist_ok=True)
    cp = os.path.join(WORK, '%s.case.txt' % tag)
    ref.dump_case(case, cp)
    op = os.path.join(WORK, '%s.out.txt' % tag)
    p = subprocess.run([sys.executable, HARNESS, kernel,
                        os.path.join(WORK, tag), cp, op, str(bn)],
                       capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=ENV, cwd=ROOT)
    if not os.path.exists(op):
        print('IO 失败 tag=%s rc=%d' % (tag, p.returncode))
        print((p.stdout or '')[-2500:])
        print((p.stderr or '')[-2500:])
        raise SystemExit(2)
    data = open(op, 'rb').read()
    return op, data


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


def cmp_to_cells(ref, case, out_path, cell_names, label):
    got = ref.load_out(out_path)
    print('  [%s] 与语义格逐元素比对:' % label)
    for name in cell_names:
        want = ref.golden(case, ref._CELL_BY_NAME[name])
        mism = int((got != want).sum()) if got.shape == want.shape else -1
        print('    %-38s mism=%s' % (name, 'SHAPE' if mism < 0 else mism))
    return got


def main():
    ref = load_ref()
    print('kernel md5: v218=%s  v221=%s' % (md5(V218), md5(V221)))
    ok = True

    # ---------- A: bx == by == 1 ----------
    caseA = ref.gen_case(seed=9000, n=60, m=20, d=2, bx=1, by=1, k=8, r=1.0,
                         ignore_same=True)
    px = np.asarray(caseA.ptr_x)
    py = np.asarray(caseA.ptr_y)
    print('\n[A] bx=by=1 用例: n=%d m=%d k=%d r=%g ign=%s'
          % (60, 20, 8, 1.0, True))
    print('    ptr_x=%s ptr_y=%s  ⇒ px[0]=%d' % (list(px), list(py), int(px[0])))
    assert int(px[0]) == 0 and int(py[0]) == 0
    oA218, dA218 = build_and_run(ref, 'A218', V218, caseA, None)
    oA221, dA221 = build_and_run(ref, 'A221', V221, caseA, None)
    sameA = (dA218 == dA221)
    print('    v218 out md5=%s  v221 out md5=%s  same=%s'
          % (hashlib.md5(dA218).hexdigest(), hashlib.md5(dA221).hexdigest(), sameA))
    print('    行数=%d  逐字节差异=%d' % (len(dA218.splitlines()), sum(a != b for a, b in zip(dA218, dA221))))
    if not sameA:
        ok = False
        print('    !! 期望 same=True')
    cmp_to_cells(ref, caseA, oA218,
                 ['wrap-attrlocal-global-scan', 'wrap-attrlocal-global-scanidx'], 'A/v218')
    cmp_to_cells(ref, caseA, oA221,
                 ['wrap-attrlocal-global-scan', 'wrap-attrlocal-global-scanidx'], 'A/v221')

    # ---------- B: bx > 1, K 跨越环绕接缝 ----------
    caseB = ref.gen_case(seed=7101, n=12, m=6, d=2, bx=2, by=2, k=8, r=10.0,
                         ignore_same=False)
    px = np.asarray(caseB.ptr_x)
    py = np.asarray(caseB.ptr_y)
    print('\n[B] bx>1 用例: n=12 m=6 k=8 r=10 bx=2 by=2 ign=False')
    print('    ptr_x=%s ptr_y=%s  ⇒ px[0]=%d < px[1]=%d ? %s'
          % (list(px), list(py), int(px[0]), int(px[1]), int(px[0]) < int(px[1])))
    assert int(px[0]) < int(px[1]), '需要 px[0] < px[1]'
    oB218, dB218 = build_and_run(ref, 'B218', V218, caseB, None)
    oB221, dB221 = build_and_run(ref, 'B221', V221, caseB, None)
    sameB = (dB218 == dB221)
    print('    v218 out md5=%s  v221 out md5=%s  same=%s'
          % (hashlib.md5(dB218).hexdigest(), hashlib.md5(dB221).hexdigest(), sameB))
    got218 = ref.load_out(oB218)
    got221 = ref.load_out(oB221)
    nelem = int((got218 != got221).sum())
    print('    逐元素不同的元素数（v218 vs v221）=%d / %d' % (nelem, got218.size))
    if sameB or nelem == 0:
        ok = False
        print('    !! 期望 same=False（排序分支没跑到）')
    cmp_to_cells(ref, caseB, oB218,
                 ['wrap-attrlocal-global-scan', 'wrap-attrlocal-global-scanidx'], 'B/v218')
    cmp_to_cells(ref, caseB, oB221,
                 ['wrap-attrlocal-global-scan', 'wrap-attrlocal-global-scanidx'], 'B/v221')

    # 把批 1 第一条查询的槽位打出来，肉眼可见"扫描序 vs 升序"
    k = caseB.k
    i = int(py[1])
    s = slice(i * k, (i + 1) * k)
    print('\n    批 1 首查询 i=%d 的槽位 row1：' % i)
    print('      v218 (扫描序) = %s' % list(got218[1, s]))
    print('      v221 (升序)   = %s' % list(got221[1, s]))

    print('\n结论: A same=%s (期望 True)   B same=%s / 差 %d 元素 (期望 False)'
          % (sameA, sameB, nelem))
    print('SAFETY: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
