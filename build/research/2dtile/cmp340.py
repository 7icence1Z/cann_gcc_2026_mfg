# -*- coding: utf-8 -*-
"""把 v347 继承的 fp32 `RadiusGridScan` 与 g5 已修好的 `v340` 同名函数做逐行比对。
目的：证明**第 147 炮要编的那份代码**与**我包里的这份**在 dtype 面上是同形（⇒ 147 的编译结果可迁移）。"""
import io
import re

A = 'ops/radius/v347-densefp16/op_kernel/radius.cpp'
B = 'ops/radius/v340-gridgm/op_kernel/radius.cpp'
ANCHOR = '__aicore__ inline bool RadiusGridScan('
TAIL = '\n    return true;\n}\n'


def body(p):
    s = io.open(p, encoding='utf-8').read()
    i = s.index(ANCHOR)
    j = s.index(TAIL, i) + len(TAIL)
    return s[i:j]


def norm(t):
    out = []
    for ln in t.split('\n'):
        ln = ln.split('//')[0].strip()
        if not ln:
            continue
        out.append(re.sub(r'\s+', ' ', ln))
    return out


a = norm(body(A))
b = norm(body(B))
print('v347 继承副本 %d 行 / v340 修复版 %d 行' % (len(a), len(b)))
import difflib
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
same = sum(k.size for k in sm.get_matching_blocks())
print('逐行相同 %d 行（%.1f%%）' % (same, 100.0 * same / max(len(a), len(b))))
print('--- 差异块（只印前 12 块）：')
n = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    n += 1
    if n > 12:
        print('  ... 共 %d 块' % sum(1 for t, *_ in sm.get_opcodes() if t != 'equal'))
        break
    print('  [%s] v347:' % tag)
    for ln in a[i1:i2][:4]:
        print('      - %s' % ln[:110])
    print('        v340:')
    for ln in b[j1:j2][:4]:
        print('      + %s' % ln[:110])
print('--- 关键行对照：')
KEY = ('CreateVecIndex(', 'GatherMask(', 'CompareScalar(', 'Gather(', 'LocalTensor<int32_t>',
       'LocalTensor<uint32_t>  ix', 'oIX', 'sel ')
for k in KEY:
    ha = [l for l in a if l.startswith(k) or k in l]
    hb = [l for l in b if l.startswith(k) or k in l]
    eq = (ha == hb)
    print('  %-24s v347 %d 条 / v340 %d 条  逐字相同=%s' % (k, len(ha), len(hb), eq))
    if not eq:
        for l in ha[:3]:
            print('      v347: %s' % l[:110])
        for l in hb[:3]:
            print('      v340: %s' % l[:110])
