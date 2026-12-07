# -*- coding: utf-8 -*-
"""v2149 · 判定「题面 golden 到底是 radius_ref 的哪一格」。

为什么要这一步：`tools/radius_ref.py` 里有 20+ 个 MATRIX 格（window / excl / jframe / order / beyond 的组合），
`check_statement_example` 用的是 `closed-none-global-scan`。但 v2149 门禁回读发现**内核三列自相一致、
而该格与内核大量不符**（例：C8c 查询 9 的命中 id=246，`d2=3.25 ≤ r²=36` 铁定在半径内，`closed` 格却给 -1）
⇒ 要么格子选错了，要么内核与题面不符。判法：拿**已经在判题机上 8/8 Pass 过的那三列**（标量链 A / 父包薄 B0 /
本包薄 B）当"证人"，看哪一格能让三者同时逐字节成立 —— 平台 golden 若真按某一格实现，那三列不可能同时偏离它。

输出：每条用例逐格的不符数（`o0`段+`o1`段），以及每格在全部用例上的总分。
"""
import importlib.util
import io
import os
import sys
import types

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

spec = importlib.util.spec_from_file_location('v2149', os.path.join(HERE, 'v2149_verify.py'))
V = types.ModuleType('v2149')
V.__file__ = os.path.join(HERE, 'v2149_verify.py')
spec.loader.exec_module(V)


def main():
    cell_arg = None
    for a in sys.argv[1:]:
        if a.startswith('--cell='):
            cell_arg = a.split('=', 1)[1]
    cells = [cell_arg] if cell_arg else list(V.ab.REF.MATRIX_NAMES)
    if not cell_arg:
        #   再加两个"由读数推出来"的合成格：`beyond='full'`（c8 的唯一自洽解，见 v2149_verify.py 的注释）
        #   ×  `window` closed / wrap（后者 = `segA` 三区发布序：先窗内、再尾、再绕回头部）
        for w in ('closed', 'wrap'):
            cells.append(dict(V.ab.REF.DEFAULT_CELL, window=w, excl='attr',
                              jframe='global', order='scan', beyond='full'))
    tags = ['A', 'B0', 'B']
    tot = {}                                    # str(cell) -> [总不符槽, 全对条数]
    print('用例 × 格：不符槽数（o0+o1）。`0` 表示该列与这一格逐字节一致。')
    for row in V.CASES:
        name = row[0]
        m, k = row[2], row[4]
        e = m * k
        flats = {}
        for t in tags:
            p = os.path.join(V.OUTD, '%s.bn20.%s.txt' % (name, t))
            if not os.path.isfile(p):
                flats[t] = None
                continue
            raw = io.open(p, encoding='utf-8').read()
            flats[t] = V.flat_of(raw)
        if any(flats[t] is None for t in tags):
            print('  %-26s 缺读数（先跑 --bn=20）' % name)
            continue
        line = []
        for cell in cells:
            g = V.golden_flat_cell(row, cell)
            bad_n = [sum(1 for i in range(2 * e) if flats[t][i] != g[i]) for t in tags]
            tot[str(cell)] = tot.get(str(cell), [0, 0])
            tot[str(cell)][0] += max(bad_n)
            if max(bad_n) == 0:
                tot[str(cell)][1] += 1
            if isinstance(cell, dict):
                tag2 = 'SYN-%s-beyondfull' % cell['window']
            else:
                part = cell.split('-')
                tag2 = '%s/%s' % (part[0][:6], part[2][:1] if len(part) > 2 else '?')
            line.append('%s: %s' % (tag2, '/'.join(str(x) for x in bad_n)))
        print('  %-26s %s' % (name, '  '.join(line)))
    print('\n---- 汇总（越小越好：`总不符槽` / `全对用例数`）----')
    for key in sorted(tot, key=lambda c: (tot[c][0], -tot[c][1])):
        print('  %-44s %6d 槽   %2d/%d 条全对' % (key[:44], tot[key][0], tot[key][1], len(V.CASES)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
