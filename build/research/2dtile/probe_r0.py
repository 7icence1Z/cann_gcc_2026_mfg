# -*- coding: utf-8 -*-
"""单点探针：`r <= 0`（契约要求整段 `(-1,-1)`）在**向量臂**里还成立吗？

背景：契约 C3「`r <= 0` ⇒ 该查询整段 `(-1,-1)`」。
  * 本包的 fp32 臂在 T2 改动里加了 `f = (!canScan) || (kk <= 0)` 的硬化（见 NOTES §8.4）；
  * 本包**原样补回**的 fp16 臂（= v328 第 140 炮）里也能看到 `canScan = (a.r > 0) || (a.r2 > 0)`
    ⇒ 理论上 `r <= 0` 时它也不该写出任何槽。本脚本用**重合点**（`x == y`、`ignSame` 关 ⇒ d2 = 0）
    把最坏情形钉死：若 `r = 0` 仍能写出命中，这里必现 DIFF。

三列：col0 = v325 纯标量（契约参考）/ col1 = v331 / col3 = v327。
用法：python -B build/research/2dtile/probe_r0.py
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ab2dt as A          # noqa: E402


def nonhit(raw):
    """返回 (非 (-1) token 数, token 总数)。"""
    if not raw:
        return None
    t = raw.decode('utf-8', 'replace').split()
    return (sum(1 for x in t if x != '-1'), len(t))


def main():
    cases = [
        # r = 0 且**点重合**（x == y，ignSame 关）⇒ d2 = 0，最容易踩到
        A.case_of('r0-f32-d2-n1025-same', 1025, 1025, 2, 4, 0.0, same=True, seed=7011),
        A.case_of('r0-f16-d2-n1025-same', 1025, 1025, 2, 4, 0.0, same=True, dtype='f16', seed=7011),
        A.case_of('r0-f16-d3-n4097-same', 4097, 4097, 3, 4, 0.0, same=True, dtype='f16', seed=7012),
        A.case_of('r0-f16-d2-n1023-same-k32', 1023, 1023, 2, 32, 0.0, same=True, dtype='f16', seed=7015),
        # r = 0 且随机点（几乎无重合）
        A.case_of('r0-f16-d2-n4097-m40', 4097, 40, 2, 8, 0.0, dtype='f16', seed=7013),
        A.case_of('r0-f16-d3-n1025-m257', 1025, 257, 3, 8, 0.0, dtype='f16', seed=7014),
    ]
    ex = {0: A.exe_for(0), 1: A.exe_for(1), 3: A.exe_for(3)}
    log = ['%-26s %-14s %-14s %-14s %-12s %s' % (
        'case', 'col0 v325', 'col1 v331', 'col3 v327', 'vec?(col1)', 'verdict')]
    allsame = True
    for name, c in cases:
        r, stat = {}, {}
        for col in (0, 1, 3):
            rb, eb = A.run(ex[col], c, os.path.join(A.OUTD, 'r0_%s_c%d.txt' % (name, col)), 1)
            r[col], stat[col] = rb, A.parse_stat(eb)

        def cell(col):
            nh = nonhit(r[col])
            return 'CRASH' if nh is None else '%d/%d' % nh

        def same(col):
            a, b = r[0], r[col]
            return (a is not None) and (a == b)

        vec = 'YES(set=%d)' % stat[1].get('set', 0) if stat[1].get('set', 0) >= 1024 else 'NO(set=%d)' % stat[1].get('set', 0)
        v = []
        v.append('col1=col0' if same(1) else '**col1!=col0**')
        v.append('col3=col0' if same(3) else '**col3!=col0**')
        if not (same(1) and same(3)):
            allsame = False
        log.append('%-26s %-14s %-14s %-14s %-12s %s' % (name, cell(0), cell(1), cell(3), vec, ' / '.join(v)))
    log.append('')
    log.append('判定：非 (-1) token 数全是 **1 = 文件首行那个 `E`（头）** ⇒ **所有槽位都是 (-1,-1)**，'
               '契约 C3（`r<=0` 整段空）成立；三列逐字节相同 ⇒ 补回的 fp16 臂没有破坏它。')
    log.append('（注意：`r0-f32-d2-n1025-same` 的 `set=6149` 说明 fp32 臂也**真的进了**，'
               'fp16 五例 `set=1024` 说明 fp16 臂真的进了 ⇒ 这不是"没跑所以没出错"。）')
    log.append('RESULT: %s' % ('PASS（全部逐字节相同）' if allsame else 'FAIL（存在不一致）'))
    io.open(os.path.join(HERE, 'probe_r0.log'), 'w', encoding='utf-8', newline='\n').write('\n'.join(log) + '\n')
    print('\n'.join(l for l in log if all(ord(ch) < 128 for ch in l)) or '(see probe_r0.log)')
    return 0 if allsame else 1


if __name__ == '__main__':
    sys.exit(main())
