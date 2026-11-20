#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""拟合扫描：真机 5 个 precision 读数（v12 .4125 / v15 .49375 / v21 .525 /
v22 .56875 / v23 .5）能否被某个 golden 语义 + 某种 batch 划分同时解释？

核心待检验轴：golden 的 "批号" 到底取哪边？
  y 批号（i 落在 y 的哪个 batch，再拿同号 x 批窗口）——v21/v22/v23 的取法；
  x 批号（全局序号 i 落在 x 的哪个 batch）——numpy 里 searchsorted(ptr_x, i) 的自然写法。
真机上 ptr_x / ptr_y 的批大小可以不同，且 desc 允许 Bx != By，两法会分叉。
hostsim 的 ref_run 假设 Bx==By，测不到这一层。

对每个 (N, Bx, By) 组合：用 impl_xbatch 标定 r 使填充 = 1095，然后算 5 个 kernel 的
逐元素 precision，与真机读数比 L1。输出 build/fit_sweep.json。
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from golden_radius import VARIANTS  # noqa: E402
from gen_multi_batch import gen_case, tune_radius, fill_count, OBSERVED_PRECISION  # noqa: E402
from run_matrix import KERNELS, metrics  # noqa: E402

OBS = ['v12', 'v15', 'v21', 'v22', 'v23']
OBS_V = np.array([OBSERVED_PRECISION[k] for k in OBS])


def run_config(name, golden, N, Bx, By, seed):
    case = gen_case(75, 32, max(Bx, By), 'cloud', 3, seed=seed, N=N, Bx=Bx, By=By)
    K = case['K']
    r, f = tune_radius(case, VARIANTS[golden], 1095)
    if abs(f - 1095) > 12:
        return None
    g = VARIANTS[golden](case['x'], case['y'], case['ptr_x'], case['ptr_y'],
                         r, K, case['ign'])
    row = {'name': name, 'golden': golden, 'N': N, 'Bx': Bx, 'By': By,
           'seed': seed, 'r': float(r), 'gfill': int(f),
           'fills': {}, 'prec': {}}
    for k in list(OBS) + ['v22_xbatch', 'xbatch_global']:
        out = KERNELS[k](case['x'], case['y'], case['ptr_x'], case['ptr_y'],
                         r, K, case['ign'])
        row['fills'][k] = fill_count(out)
        row['prec'][k] = metrics(g, out)['elem']
    pv = np.array([row['prec'][k] for k in OBS])
    row['l1'] = float(np.abs(pv - OBS_V).sum())
    return row


def main():
    rows = []
    seed = 100
    for nmul in (2, 4, 8, 16):
        for (bx, by) in [(4, 4), (6, 6), (8, 8), (3, 6), (6, 3),
                         (2, 8), (8, 2), (4, 8), (8, 4)]:
            seed += 1
            for golden in ('impl_xbatch', 'impl'):
                z = run_config('N%dx_Bx%d_By%d_%s' % (nmul, bx, by, golden),
                               golden, nmul * 75, bx, by, seed)
                if z is not None:
                    rows.append(z)
    rows.sort(key=lambda z: z['l1'])
    print('%-34s %-12s %6s %6s %6s  %s  L1' %
          ('config', 'golden', 'r', 'gfill', 'v22fill', 'prec[v12 v15 v21 v22 v23]'))
    for z in rows[:15]:
        pv = [z['prec'][k] for k in OBS]
        print('%-34s %-12s %6.3f %6d %6d  %s  %.3f' %
              (z['name'], z['golden'], z['r'], z['gfill'], z['fills']['v22'],
               ' '.join('%.3f' % v for v in pv), z['l1']))
    print('\n真机读数: %s' % ' '.join('%.5f' % v for v in OBS_V))
    out = os.path.join(HERE, 'fit_sweep.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'observed': dict(zip(OBS, OBS_V.tolist())), 'rows': rows},
                  f, ensure_ascii=False, indent=1)
    print('[wrote]', out)


if __name__ == '__main__':
    main()
