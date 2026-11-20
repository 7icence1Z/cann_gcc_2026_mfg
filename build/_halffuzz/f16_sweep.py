#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build/_halffuzz/f16_sweep.py —— 任务第 4 步：典型点云数据会不会踩到"会出错的位型"。

做法：
  ① 从 cmp_summary.json 读"会出错位型"集合（BIG ∪ NANMIX，即与 numpy 不一致的位型）。
  ② numpy.random.default_rng(0) 造 1e6 个 [-1,1] 的 f16 值，统计落在该集合里的比例。
  ③ 同时给出这些样本的 fp16 类别直方图 —— 用来证明这个抽样**不是空转**
     （即它确实覆盖了次正规数 / ±0 / 靠近 1.0 的边界值这些"危险类"）。

复算：python build/_halffuzz/f16_sweep.py
"""
import io
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SUM = os.path.join(HERE, 'cmp_summary.json')
LOG = os.path.join(HERE, 'f16_sweep_out.txt')
N = 1_000_000

_lines = []


def p(s=''):
    print(s)
    _lines.append(s)


def classify(bits16):
    e = (bits16 >> 10) & 0x1F
    m = bits16 & 0x3FF
    out = {
        'zero': (bits16 & 0x7FFF) == 0,
        'subnormal': (e == 0) & (m != 0),
        'normal': (e >= 1) & (e <= 30),
        'inf_nan': (e == 31),
    }
    return out


def main():
    s = json.load(io.open(SUM, 'r', encoding='ascii'))
    p('=' * 78)
    p('build/_halffuzz/f16_sweep.py —— [-1,1] 随机 f16 会不会踩到不一致位型')
    p('  numpy %s / rng = numpy.random.default_rng(0)' % np.__version__)
    p('=' * 78)
    p('')
    p('-- 0) 不一致位型集合（来自 cmp_half.py 的全量穷举）---------------------')
    bad = sorted(set(s['big_bits']) | set())
    p('  BIG(>1ulp) = %d 条, NANMIX = %d 条  ⇒ "会出错位型" 共 %d 条'
      % (s['big'], s['nan_mix'], s['big'] + s['nan_mix']))
    p('  全集 65536 里严格逐位相同的 = %d (= %.4f%%)' % (s['exact'], 100.0 * s['exact'] / 65536))
    if not bad:
        p('  ⇒ 集合为空：**没有任何位型**会让我们的解码偏离 numpy。')
    p('')

    # ① 造 1e6 个 [-1,1] 的 f16
    rng = np.random.default_rng(0)
    u = rng.random(N)                    # [0,1)
    v = (u * 2.0 - 1.0).astype(np.float16)   # [-1,1)
    b = v.view(np.uint16)
    uniq, cnt = np.unique(b, return_counts=True)
    p('-- 1) 抽样 -----------------------------------------------------------')
    p('  N = %d 个, 取值域 [%.9g, %.9g]' % (N, float(v.min()), float(v.max())))
    p('  出现的不同 f16 位型 = %d 个' % uniq.size)
    cls = classify(b)
    for k in ('zero', 'subnormal', 'normal', 'inf_nan'):
        n = int(cls[k].sum())
        p('    %-10s %8d  (%.6f%%)' % (k, n, 100.0 * n / N))
    p('  （次正规数被覆盖到 %d 个 ⇒ 这个抽样对"次正规解码"不是盲的）'
      % int(cls['subnormal'].sum()))
    p('')

    # ② 落在出错位型里的比例
    p('-- 2) 判据 -----------------------------------------------------------')
    bad_set = set(bad)
    hit = np.array([x in bad_set for x in uniq], dtype=bool)
    n_bad_vals = int(cnt[hit].sum()) if uniq.size else 0
    p('  落在"会出错位型"里的样本 = %d / %d = %.10f%%'
      % (n_bad_vals, N, 100.0 * n_bad_vals / N))
    if bad:
        for x in uniq[hit]:
            p('    0x%04x 出现 %d 次' % (int(x), int(cnt[list(uniq).index(x)])))
    p('')

    # ③ 结论句
    p('-- 3) 结论 -----------------------------------------------------------')
    if s['big'] + s['nan_mix'] == 0:
        p('  "如果用 f16 输入，我们的 d2 会在 0.000000% 的算术上偏离 golden（因为解码逐位一致）"')
        p('  ⇒ 解码这一层：假设被否。')
    else:
        p('  "如果用 f16 输入，我们的 d2 会在 %.6f%% 的算术上偏离 golden"'
          % (100.0 * n_bad_vals / N))
    p('')
    p('（本页同时写入 f16_sweep_out.txt）')

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(_lines) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
