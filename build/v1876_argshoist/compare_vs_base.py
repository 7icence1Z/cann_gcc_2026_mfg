# -*- coding: utf-8 -*-
"""build/v1876_argshoist/compare_vs_base.py

用途：把 `v1876-c4-argshoist` 与基线 `v1791-small-direct-gm` 在四套门禁里落盘的输出
      逐文件做**逐字节**比较（旧 vs 新，不是同包 A/B），补齐 `_suite_vec/cells/seg/v1032_pc`
      不内建 `--ref` 的缺口（`v1720_sparse_gate.py --ref` 已覆盖 5 个判题密度用例）。

前置：两个包都各自跑过对应门禁（输出落在 build/research/2dtile/_suite*）。
用法：python -X utf8 -B build\\v1876_argshoist\\compare_vs_base.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SUITE = os.path.join(ROOT, 'build', 'research', '2dtile')
PKG_NEW = 'v1876-c4-argshoist'
PKG_BASE = 'v1791-small-direct-gm'
DIRS = ['_suite', '_suite_cells', '_suite_seg', '_suite_pc']


def key_of(fn, pkg):
    assert fn.startswith(pkg + '.'), fn
    return fn[len(pkg) + 1:]


def main():
    total = bad = 0
    for d in DIRS:
        path = os.path.join(SUITE, d)
        if not os.path.isdir(path):
            print('  [skip] %s 不存在' % d)
            continue
        news = [f for f in os.listdir(path) if f.startswith(PKG_NEW + '.')]
        bases = set(f for f in os.listdir(path) if f.startswith(PKG_BASE + '.'))
        n_here = 0
        for fn in sorted(news):
            k = key_of(fn, PKG_NEW)
            bfn = PKG_BASE + '.' + k
            if bfn not in bases:
                print('  [miss] %s / %s 缺少基线输出' % (d, k))
                bad += 1
                continue
            a = open(os.path.join(path, fn), 'rb').read()
            b = open(os.path.join(path, bfn), 'rb').read()
            total += 1
            n_here += 1
            if a != b:
                bad += 1
                lim = min(len(a), len(b))
                p = next((i for i in range(lim) if a[i] != b[i]), lim)
                print('  [DIFF] %s / %s  首个差异 @ %d  (%d vs %d B)'
                      % (d, k, p, len(a), len(b)))
        print('  %-14s 比较 %2d 个文件' % (d, n_here))
    print('')
    print('RESULT: %s   (旧 vs 新 逐字节相同 %d/%d)'
          % ('PASS' if bad == 0 else 'FAIL', total - bad, total))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
