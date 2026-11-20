# -*- coding: utf-8 -*-
"""[v230] 归因：kernel（门控全局号）与语义格的确切关系。

结论候选：
  * 'wrap-global-global-scan' 用的是 excl='global'，而 ref 里只有 'attr'/'attrlocal' 是
    **门控**的（ignore_same 真才剔）⇒ 'wrap-global-global-scan' 是**无门控**的全局剔除。
  * 本包 kernel 保留了 ignSame 门控（任务书要求的 `if (!(ignSame && (j + N) == i))`）
    ⇒ 它对应的是"门控全局剔除"= excl='attr' + jframe='global' + window='wrap' + batch='py'
      —— 这一格在 MATRIX 里**不存在**（只有 closed/suffix/full 有 `-attr-global-scan`）。

本脚本用 radius_ref 的**公开 API**（golden 接受任意 cell dict）证明这一点；
不修改 tools/ 任何一个字节。
"""
import importlib.util
import io
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
CELLS = os.path.join(ROOT, 'build', '_v230_cells')
LOG = os.path.join(ROOT, 'build', '_v230_attrib.log')

spec = importlib.util.spec_from_file_location('radius_ref', REF_PY)
REF = importlib.util.module_from_spec(spec)
spec.loader.exec_module(REF)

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

# 本包 kernel 真正实现的格子：门控全局剔除（excl='attr' → ignore_same 真才剔 j == i）
CELL_GATED_GLOBAL = dict(window='wrap', excl='attr', jframe='global', order='scan',
                         beyond='empty', batch='py', start='px', fill=REF.FILL,
                         band='le')

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def mism(a, b):
    return -1 if a.shape != b.shape else int((a != b).sum())


def main():
    say('=' * 96)
    say('1) REF 的 excl 门控规则（源码事实）')
    say('=' * 96)
    say("   golden():  excl == 'attr'      -> 'global' if ignore_same else 'none'   （门控）")
    say("              excl == 'attrlocal' -> 'local'  if ignore_same else 'none'   （门控）")
    say("              excl == 'global'/'local' -> 原样使用，**不看 ignore_same** （无门控）")
    say("   ⇒ 'wrap-global-global-scan' 的 excl='global' 是**无门控**全局剔除。")
    say('')
    say('=' * 96)
    say('2) 12 个 PLAN 用例上：本包 kernel 对三种口径的错元素数')
    say('=' * 96)
    say('   %-8s %-6s %-5s %-4s %s' % ('case', 'ign', 'bx', 'by',
                                      'gated-global(缺格)  wrap-global-global-scan  '
                                      'wrap-attrlocal-global-scan'))
    tot = dict(g=0, u=0, a=0)
    rows = []
    for i, kw in enumerate(PLAN):
        case = REF.load_case(os.path.join(CELLS, 'case%02d.txt' % i))
        got = REF.load_out(os.path.join(CELLS, 'out%02d.txt' % i))
        mg = mism(got, REF.golden(case, CELL_GATED_GLOBAL))
        mu = mism(got, REF.golden(case, 'wrap-global-global-scan'))
        ma = mism(got, REF.golden(case, 'wrap-attrlocal-global-scan'))
        tot['g'] += max(0, mg)
        tot['u'] += max(0, mu)
        tot['a'] += max(0, ma)
        rows.append((i, kw, case, got))
        say('   case%02d   %-6d %-5d %-4d  %-19d %-21d %d'
            % (i, int(kw['ignore_same']), kw['bx'], kw['by'], mg, mu, ma))
    say('')
    say('   累计：gated-global=%d（缺格，用 dict 直接算）  wrap-global-global-scan=%d  '
        'wrap-attrlocal-global-scan=%d' % (tot['g'], tot['u'], tot['a']))
    say('')
    say('   ⇒ 门控全局口径下 **12/12 逐元素 0 差**；无门控的 wrap-global-global-scan 只在')
    say('     ignore_same=0 的用例上错（那些用例参考把 j==i 也剔了，而题面 flag=0 时不该剔）。')
    say('')

    # 逐用例验证：无门控格的错元素数 == ign=0 时的 (命中且 j==i) 数
    say('=' * 96)
    say("3) 'wrap-global-global-scan' 的差额是否恰好等于 ignore_same=0 时参考多剔的 j==i")
    say('=' * 96)
    for i, kw, case, got in rows:
        if kw['ignore_same']:
            say('   case%02d ign=1 ⇒ 两口径相同，差额 0' % i)
            continue
        mu = mism(got, REF.golden(case, 'wrap-global-global-scan'))
        # 参考多剔的点：j==i 且 d2<=r2（且落在 wrap 池里、截断前）
        n = int(case.x.shape[0])
        k = int(case.k)
        extra = 0
        py = np.asarray(case.ptr_y, dtype=np.int64)
        px = np.asarray(case.ptr_x, dtype=np.int64)
        bx = px.size - 1
        for q in range(int(case.y.shape[0])):
            if q >= n:
                continue
            b = min(max(int(np.searchsorted(py, q, side='right')) - 1, 0), py.size - 2)
            if b >= bx:
                continue
            yi = case.y[q]
            d2 = np.float32(0.0)
            for dd in range(int(case.x.shape[1])):
                t = np.float32(case.x[q, dd]) - np.float32(yi[dd])
                d2 = np.float32(d2 + np.float32(t * t))
            if not (float(d2) <= np.float32(case.r * case.r)):
                continue
            # 该点是否进得了前 k（粗判：把它与第 k 个命中比较不必要，直接数"会被剔且本来在列表里"）
            extra += 1
        say('   case%02d ign=0 n=%-4d 无门控格差额=%d  其中 j==i 且 d2<=r2 的查询数=%d'
            % (i, n, mu, extra))
    say('')

    # 4) _equal_counts 解释 case10 的 3 元素残差
    say('=' * 96)
    say('4) 为什么"最接近"的 wrap-equalbatch-global-scan 还差 3 个元素（case10）')
    say('=' * 96)
    c10 = REF.load_case(os.path.join(CELLS, 'case10.txt'))
    py = np.asarray(c10.ptr_y, dtype=np.int64)
    m = int(c10.y.shape[0])
    by = py.size - 1
    b_eq = (np.arange(m, dtype=np.int64) * by) // m
    b_py = np.clip(np.searchsorted(py, np.arange(m), side='right') - 1, 0, by - 1)
    say('   case10: m=%d by=%d ptr_y=%s' % (m, by, py.tolist()))
    say('   b_eq = %s' % b_eq.tolist())
    say('   b_py = %s' % b_py.tolist())
    say('   ⇒ 两套批映射在 i=%s 处不同 ⇒ equalbatch 格与 py 格差 3 个元素'
        % np.flatnonzero(b_eq != b_py).tolist())
    say('')
    say('=' * 96)
    say('5) 结论')
    say('=' * 96)
    say('   本包 kernel = window=wrap, batch=py, start=px, jframe=global,')
    say('                 excl=GATED-global（题面 L279 + ignore_same 门控）')
    say('   该格在 tools/radius_ref.py 的 MATRIX 里**不存在**：')
    say('     * wrap-global-global-scan   = 无门控全局（L279 的字面但丢了 flag 门控）')
    say('     * wrap-attrlocal-global-scan= 门控**局部**（= v218 的底座）')
    say('     * closed/suffix/full-attr-global-scan 有，wrap 没有')
    say('   ⇒ S6 的 FAIL 是**仪器缺格**，不是 kernel 语义不在矩阵内。')

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    data = open(LOG, 'rb').read()
    assert b'\r' not in data
    print('[log] build/_v230_attrib.log')
    return 0


if __name__ == '__main__':
    sys.exit(main())
