# -*- coding: utf-8 -*-
"""seg 路「代码同一性」核对：这些包到底有没有动过 seg 分支？

`_suite_seg.py` 全 PASS 有两种解释：
  ① 这些包的 seg 分支**逐字节没动**（PASS 由构造保证，结论是"没踩到"）；
  ② seg 分支被改了但输出恰好一样（这才危险）。
本脚本把 ①/② 分开：按函数抽源码切片算 md5，逐包与 v870 比。

切片（都用 `column-0 的 }` 切，内核里所有函数都是顶层）：
  A `RadiusScanQuery`        —— 逐查询标量扫描本体（c4/c6 的窗口/环绕/钳末批都在这里）
  B `RadiusRunRange`         —— 进臂路由（`(!seg || bx==1) && n>=256` 那道门）
只读，不写任何文件。

用法： python -B build\\suite_seg\\_segdiff.py
"""
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
BASE = 'v870-slim-mech'
PKGS = [BASE, 'v875-lay3072', 'v876-cap2kpair', 'v877-c6cell', 'v879-vecpartial',
        'v881-nb4k', 'v884-blk8', 'v885-fillq']


def slice_fn(lines, head_re):
    """从含 head_re 的行往前找到 `template <` 起始，往后找到第一个 column-0 `}`。"""
    st = None
    for i, l in enumerate(lines):
        if re.search(head_re, l):
            st = i
            break
    if st is None:
        return None, None
    b = st
    while b > 0 and not lines[b].startswith('template <'):
        b -= 1
    e = st
    while e < len(lines) and lines[e] != '}':
        e += 1
    return '\n'.join(lines[b:e + 1]), (b + 1, e + 1)


def main():
    tabs = {}
    for p in PKGS:
        f = os.path.join(ROOT, 'ops', 'radius', p, 'op_kernel', 'radius.cpp')
        if not os.path.isfile(f):
            print('  %-18s MISSING' % p)
            continue
        with io.open(f, encoding='utf-8') as fh:
            lines = fh.read().split('\n')
        row = {}
        for tag, head in (('A', r'RadiusScanQuery\(int64_t i'), ('B', r'RadiusRunRange\(\s*const RadiusCoreArgs')):
            src, rng = slice_fn(lines, head)
            row[tag] = (hashlib.md5(src.encode('utf-8')).hexdigest()[:10] if src else '-', rng,
                        len(src.split('\n')) if src else 0)
        tabs[p] = row
    a0, b0 = tabs[BASE]['A'], tabs[BASE]['B']
    print('基准 %s:  A=RadiusScanQuery %s (L%d-%d, %d 行)   B=RadiusRunRange %s (L%d-%d, %d 行)'
          % (BASE, a0[0], a0[1][0], a0[1][1], a0[2], b0[0], b0[1][0], b0[1][1], b0[2]))
    print('')
    print('%-18s %-12s %-12s %-14s %-14s' % ('包', 'A md5', 'B md5', 'A 与基准', 'B 与基准'))
    for p in PKGS:
        if p not in tabs:
            continue
        a, b = tabs[p]['A'], tabs[p]['B']
        print('%-18s %-12s %-12s %-14s %-14s'
              % (p, a[0], b[0], 'SAME' if a[0] == a0[0] else 'DIFF',
                 'SAME' if b[0] == b0[0] else 'DIFF'))
    print('')
    nA = sum(1 for p in tabs if p != BASE and tabs[p]['A'][0] == a0[0])
    nB = sum(1 for p in tabs if p != BASE and tabs[p]['B'][0] == b0[0])
    print('结论：seg 标量扫描体 %d/%d 与基准逐字节相同；进臂路由 %d/%d 相同。'
          % (nA, len(PKGS) - 1, nB, len(PKGS) - 1))
    return 0


sys.exit(main())
