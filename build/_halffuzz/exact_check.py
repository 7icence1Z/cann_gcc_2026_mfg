#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build/_halffuzz/exact_check.py —— 独立于 numpy 的"数学正确性"验证。

为什么需要这个：cmp_half.py 只证明"我们的解码 == numpy 的解码"。万一 numpy 自己也有
同一类位变换 bug（它内部 indeed 也是位变换实现），两者会一起错。这里用**精确有理数**
独立算一遍真值，再与我们的 f32 位型比：

  每个 fp16 的真值（IEEE-754 binary16）
      e == 0, m == 0  -> ±0
      e == 0, m != 0  -> (-1)^s * m      * 2^(-24)        (次正规)
      1 <= e <= 30    -> (-1)^s * (1024+m) * 2^(e-25)     (正规)
      e == 31, m == 0 -> ±Inf
      e == 31, m != 0 -> NaN（payload 属实现自由度，只查"是 NaN"）

binary16 的每一个有限值都能被 binary32 **精确表示**（尾数 11 位 < 24 位，指数范围远小于
binary32）⇒ 正确的 fp16→fp32 是**无损且唯一**的，不存在舍入自由度。于是判据是：
  ours(bits) 必须逐位等于 Fraction(真值) 在 float32 下的位型。

复算：python build/_halffuzz/exact_check.py
"""
import io
import json
import os
import sys
from fractions import Fraction

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'half_out.txt')
LOG = os.path.join(HERE, 'exact_out.txt')
_lines = []


def p(s=''):
    print(s)
    _lines.append(s)


def true_bits(h):
    """返回 (kind, f32_bits)；kind ∈ {'zero','sub','norm','inf','nan'}。"""
    s = (h >> 15) & 1
    e = (h >> 10) & 0x1F
    m = h & 0x3FF
    sign = -1 if s else 1
    if e == 31:
        if m == 0:
            return 'inf', np.float32(sign * np.inf).view(np.uint32)
        return 'nan', None
    if e == 0:
        if m == 0:
            return 'zero', np.float32(-0.0 if s else 0.0).view(np.uint32)
        val = Fraction(sign * m, 1 << 24)
        return 'sub', np.float32(float(val)).view(np.uint32)
    val = Fraction(sign * (1024 + m)) * Fraction(2) ** (e - 25)
    return 'norm', np.float32(float(val)).view(np.uint32)


def main():
    with io.open(OUT, 'r', encoding='ascii', newline='') as f:
        rows = [ln.rstrip('\n') for ln in f if ln.strip()]
    assert len(rows) == 65536
    ours = np.array([int(r[5:13], 16) for r in rows], dtype=np.uint32)

    p('=' * 78)
    p('build/_halffuzz/exact_check.py —— 用精确有理数验证 fp16->fp32 是否"数学上正确"')
    p('  （与 numpy 无关的独立判据：binary16 的每个有限值在 binary32 里都精确可表示）')
    p('=' * 78)
    p('')
    bad = []
    nan_ok = 0
    kinds = {'zero': 0, 'sub': 0, 'norm': 0, 'inf': 0, 'nan': 0}
    for h in range(65536):
        kind, want = true_bits(h)
        kinds[kind] += 1
        if kind == 'nan':
            if bool(np.isnan(ours[h].view(np.float32)[()])):
                nan_ok += 1
            else:
                bad.append((h, 'wanted NaN, got 0x%08x' % int(ours[h])))
            continue
        if int(ours[h]) != int(want):
            bad.append((h, 'want 0x%08x, got 0x%08x' % (int(want), int(ours[h]))))
    p('-- 分类计数 -----------------------------------------------------------')
    for k in ('zero', 'sub', 'norm', 'inf', 'nan'):
        p('  %-5s %6d' % (k, kinds[k]))
    p('  NaN：%d/%d 个位型在结果上确实是 NaN（payload 不比对，属实现自由度）'
      % (nan_ok, kinds['nan']))
    p('')
    p('-- 判据 ---------------------------------------------------------------')
    if not bad:
        p('  65536 / 65536 全部通过：每个有限 f16 都被映射到它在 binary32 里**唯一精确**的那个值，')
        p('  ±0 保号、次正规全部精确、±Inf 正确、NaN 全部仍是 NaN。')
        p('  ⇒ 这个手写解码不是"跟 numpy 一样"，是**数学上正确**（不存在可错的位型）。')
    else:
        p('  **失败 %d 个位型**：' % len(bad))
        for h, msg in bad[:50]:
            p('    0x%04x  %s' % (h, msg))
    p('')
    p('（本页同时写入 exact_out.txt）')
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(_lines) + '\n')
    with io.open(os.path.join(HERE, 'exact_summary.json'), 'w', encoding='ascii',
                 newline='\n') as f:
        f.write(json.dumps({'bad': len(bad), 'kinds': kinds, 'nan_ok': nan_ok},
                           indent=2) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
