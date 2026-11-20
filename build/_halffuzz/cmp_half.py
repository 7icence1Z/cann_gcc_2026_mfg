#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build/_halffuzz/cmp_half.py —— 逐位对拍 half_out.txt vs numpy float16->float32。

输入：build/_halffuzz/half_out.txt（run_half.py 产出，65536 行 `<bits4> <fbits8>`）
参考：numpy.array([...], dtype=np.uint16).view(np.float16).astype(np.float32).view(np.uint32)

分类（每条 16 位模式归一类）：
  EXACT   fp32 位型完全相同
  ULP1    位型不同，但按"有序整数键"算距离 <= 1 ulp
  BIG     距离 > 1 ulp
  NANBOTH 两边都是 NaN 但不是同一 payload —— 按任务约定**只标记、不算错**
  NANMIX  一边 NaN 一边不是 —— 这算错（会落进 BIG 判据，单独标出来更醒目）

另外三个"必须逐位相同"的类别单独点名（任务第 3 条）：Inf / -0 / 次正规数。

复算：python build/_halffuzz/cmp_half.py      （退出码 0 = 没有 BIG / NANMIX）
"""
import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'half_out.txt')
LOG = os.path.join(HERE, 'cmp_out.txt')
DIFF_BIG = os.path.join(HERE, 'diffs_big.txt')
DIFF_ULP1 = os.path.join(HERE, 'diffs_ulp1.txt')

_lines = []


def p(s=''):
    print(s)
    _lines.append(s)


def main():
    # ---------------- 1. 读我们自己的输出 ----------------
    with io.open(OUT, 'r', encoding='ascii', newline='') as f:
        rows = [ln.rstrip('\n') for ln in f if ln.strip()]
    assert len(rows) == 65536, 'expected 65536 rows, got %d' % len(rows)
    bits = np.array([int(r[:4], 16) for r in rows], dtype=np.uint32)
    ours = np.array([int(r[5:13], 16) for r in rows], dtype=np.uint32)
    assert list(bits) == list(range(65536))

    # ---------------- 2. numpy 参考 ----------------
    ref = bits.astype(np.uint16).view(np.float16).astype(np.float32).view(np.uint32)

    # 位 → 有序整数键（-0 与 +0 键相同，指数/尾数正常单调）
    def key(a):
        i = a.astype(np.int64)
        sign = (i >> 31) & 1
        mag = i & 0x7FFFFFFF
        return np.where(sign == 1, -mag, mag)

    ours_f = ours.view(np.float32)
    ref_f = ref.view(np.float32)

    e = (bits >> 10) & 0x1F
    m = bits & 0x3FF
    s = (bits >> 15) & 1
    is_nan_o = np.isnan(ours_f)
    is_nan_r = np.isnan(ref_f)
    is_inf_o = np.isinf(ours_f)
    is_inf_r = np.isinf(ref_f)

    exact = ours == ref
    nan_both = (~exact) & is_nan_o & is_nan_r
    nan_mix = (~exact) & (is_nan_o != is_nan_r)
    ulp = np.abs(key(ours) - key(ref))
    ulp1 = (~exact) & (~nan_both) & (~nan_mix) & (ulp <= 1)
    big = (~exact) & (~nan_both) & (~nan_mix) & (ulp > 1)

    p('=' * 78)
    p('build/_halffuzz/cmp_half.py  ——  RadiusHalf2Float vs numpy half->float32')
    p('  ours = build/_halffuzz/half_out.txt (g++ -O2, x86_64 SSE)')
    p('  ref  = np.uint16.view(np.float16).astype(np.float32).view(np.uint32)')
    p('  numpy %s / python %s' % (np.__version__, sys.version.split()[0]))
    p('=' * 78)
    p('')
    p('-- 1) 总账（65536 个位型） ----------------------------------------------')
    p('  EXACT   位型完全相同      : %6d' % int(exact.sum()))
    p('  ULP1    不同但 <= 1 ulp   : %6d' % int(ulp1.sum()))
    p('  BIG     > 1 ulp           : %6d' % int(big.sum()))
    p('  NANBOTH 都是 NaN,payload 异 : %6d   （任务约定：允许，只标记）' % int(nan_both.sum()))
    p('  NANMIX  一边 NaN 一边不是  : %6d   （算错）' % int(nan_mix.sum()))
    p('  合计                      : %6d' % (int(exact.sum()) + int(ulp1.sum()) + int(big.sum())
                                                + int(nan_both.sum()) + int(nan_mix.sum())))
    p('  => 严格逐位相同 = %d / 65536 = %.6f%%' % (int(exact.sum()), 100.0 * exact.sum() / 65536))
    p('  => 忽略 NaN 语义后的"数值不一致" = BIG + NANMIX = %d'
      % (int(big.sum()) + int(nan_mix.sum())))
    p('')

    # ---------------- 3. 任务点名的三类：Inf / -0 / 次正规 ----------------
    p('-- 2) 任务点名"必须逐位相同"的三类 -------------------------------------')
    inf_mask = (e == 31) & (m == 0)
    negzero_mask = (bits == 0x8000)
    sub_mask = (e == 0) & (m != 0)
    zero_mask = (bits == 0x0000)
    norm_mask = (e >= 1) & (e <= 30)
    for name, mask in (('Inf  (e=31,m=0,两符号)', inf_mask),
                       ('-0   (bits=0x8000)', negzero_mask),
                       ('+0   (bits=0x0000)', zero_mask),
                       ('次正规 (e=0,m!=0,含负)', sub_mask),
                       ('正规数 (1<=e<=30)', norm_mask)):
        n = int(mask.sum())
        ne = int((~exact & mask).sum())
        p('  %-24s 共 %6d 个, 不一致 %6d  %s' % (name, n, ne, 'OK' if ne == 0 else '**FAIL**'))
    p('')
    p('   抽样（后者为 numpy）：')
    for b in (0x0000, 0x8000, 0x3C00, 0xBC00, 0x0001, 0x8001, 0x03FF, 0x0400, 0x7BFF,
              0x7C00, 0xFC00, 0x7E00, 0x7C01, 0x0401):
        i = int(b)
        p('    0x%04x -> ours 0x%08x (%-14.9g)  numpy 0x%08x (%-14.9g)  %s'
          % (b, int(ours[i]), float(ours_f[i]), int(ref[i]), float(ref_f[i]),
             'same' if ours[i] == ref[i] else 'DIFF'))
    p('')

    # ---------------- 4. 列出 BIG / NANMIX / ULP1 ----------------
    def dump(mask, path, title):
        idx = np.flatnonzero(mask)
        with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('# %s  (%d 条)\n' % (title, idx.size))
            f.write('# bits   ours_fp32_bits  ours_value            numpy_fp32_bits  numpy_value\n')
            for i in idx:
                f.write('0x%04x 0x%08x  %-20.9g 0x%08x  %-20.9g\n'
                        % (i, int(ours[i]), float(ours_f[i]), int(ref[i]), float(ref_f[i])))
        return idx

    idx_big = dump(big, DIFF_BIG, 'BIG: >1 ulp')
    idx_ulp1 = dump(ulp1, DIFF_ULP1, 'ULP1: <=1 ulp')
    idx_mix = dump(nan_mix, os.path.join(HERE, 'diffs_nanmix.txt'), 'NANMIX')
    p('-- 3) BIG 清单（> 1 ulp 的全部位型）------------------------------------')
    if idx_big.size == 0:
        p('  （空：一条都没有）')
    else:
        for i in idx_big:
            p('  0x%04x  ours=0x%08x (%.9g)  numpy=0x%08x (%.9g)  ulp=%d'
              % (i, int(ours[i]), float(ours_f[i]), int(ref[i]), float(ref_f[i]),
                 int(ulp[i])))
    p('')
    p('-- 4) ULP1 清单（<= 1 ulp 的全部位型）---------------------------------')
    if idx_ulp1.size == 0:
        p('  （空：一条都没有）')
    else:
        for i in idx_ulp1[:40]:
            p('  0x%04x  ours=0x%08x (%.9g)  numpy=0x%08x (%.9g)  ulp=%d'
              % (i, int(ours[i]), float(ours_f[i]), int(ref[i]), float(ref_f[i]),
                 int(ulp[i])))
        if idx_ulp1.size > 40:
            p('  ... 共 %d 条，全量见 diffs_ulp1.txt' % idx_ulp1.size)
    p('')
    p('-- 5) NAN 段 -----------------------------------------------------------')
    p('  NaN 位型总数 %d；其中 payload 逐位相同 %d、仅 NaN-vs-NaN payload 异 %d、'
      % (int(is_nan_o.sum()), int((exact & is_nan_o).sum()), int(nan_both.sum())))
    p('  NaN-vs-非NaN %d' % int(nan_mix.sum()))
    p('  注：fp16 sNaN(如 0x7C01) 转 fp32 时是否置 quiet 位属实现自由度，不计错。')
    p('')

    # ---------------- 5. 数据落盘 ----------------
    summary = {
        'exact': int(exact.sum()),
        'ulp1': int(ulp1.sum()),
        'big': int(big.sum()),
        'nan_both': int(nan_both.sum()),
        'nan_mix': int(nan_mix.sum()),
        'big_bits': [int(x) for x in idx_big],
        'ulp1_bits': [int(x) for x in idx_ulp1],
        'inf_bad': int((~exact & inf_mask).sum()),
        'negzero_bad': int((~exact & negzero_mask).sum()),
        'subnormal_bad': int((~exact & sub_mask).sum()),
    }
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(_lines) + '\n')
    import json
    with io.open(os.path.join(HERE, 'cmp_summary.json'), 'w', encoding='ascii', newline='\n') as f:
        f.write(json.dumps(summary, indent=2) + '\n')
    p('（本页同时写入 cmp_out.txt，摘要写入 cmp_summary.json）')
    bad = summary['big'] + summary['nan_mix']
    print('\nEXIT: %s  (BIG=%d NANMIX=%d)' % ('0/OK' if bad == 0 else '1/DIFF', bad,
                                              summary['nan_mix']))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
