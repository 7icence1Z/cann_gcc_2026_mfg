# -*- coding: utf-8 -*-
"""cloud24_diff842 —— 打印两条 unified diff 的原始行（只读，不改任何文件）

  ① v810-rowdma2-nof2 → v842-chunkfill       （唯一变量的全部改动）
  ② v842-chunkfill    → v842b-sabotage       （反证包唯一的那一行）

为什么单独写脚本：PowerShell 双引号里含反引号/引号会被静默吃掉（AGENTS §7 坑 1c），
grep/diff 的中文输出也容易在 GBK 控制台上乱码。这里全部在 Python 里做，写 UTF-8 + LF。

用法：python -X utf8 -B build/cloud24_diff842.py [--ctx N]
"""
import difflib
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))


def load(pkg):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    b = io.open(p, 'rb').read()
    return b.decode('utf-8').split('\n'), len(b), hashlib.md5(b).hexdigest().upper()


def show(a_pkg, b_pkg, ctx):
    a, an, am = load(a_pkg)
    b, bn, bm = load(b_pkg)
    print('=' * 100)
    print('%s  %d B  md5 %s' % (a_pkg, an, am))
    print('%s  %d B  md5 %s  (%+d B)' % (b_pkg, bn, bm, bn - an))
    print('=' * 100)
    d = list(difflib.unified_diff(a, b, fromfile=a_pkg, tofile=b_pkg, n=ctx, lineterm=''))
    for ln in d:
        print(ln)
    add = sum(1 for l in d if l.startswith('+') and not l.startswith('+++'))
    rem = sum(1 for l in d if l.startswith('-') and not l.startswith('---'))
    print('-' * 100)
    print('统计：+%d 行 / -%d 行（hunk %d 个）' % (add, rem, sum(1 for l in d if l.startswith('@@'))))
    print('')


def main():
    ctx = 2
    if '--ctx' in sys.argv:
        ctx = int(sys.argv[sys.argv.index('--ctx') + 1])
    show('v810-rowdma2-nof2', 'v842-chunkfill', ctx)
    show('v842-chunkfill', 'v842b-sabotage', ctx)
    return 0


if __name__ == '__main__':
    sys.exit(main())
