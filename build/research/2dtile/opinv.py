# -*- coding: utf-8 -*-
"""把两个新函数的**全部**调用名 + 出现次数打出来（只读），用于核对 §11 那张表有没有漏项。"""
import io
import re

CASES = [
    ('ops/radius/v347-densefp16/op_kernel/radius.cpp', 'RadiusDenseScanHalf', 1),
    ('ops/radius/v347-densefp16/op_kernel/radius.cpp', 'RadiusGridScan', 1),     # 继承的 fp32 副本
    ('ops/radius/v346-gridfp16/op_kernel/radius.cpp', 'RadiusGridScanHalf', 1),
]
SKIP = {'if', 'for', 'while', 'switch', 'return', 'sizeof', 'static_cast', 'reinterpret_cast',
        'const_cast', 'static_assert', 'inline', 'template', 'typename'}


def grab(src, name):
    anchor = '__aicore__ inline bool %s(' % name
    i = src.index(anchor)
    j = src.index('\n    return true;\n}\n', i)
    return src[i:j]


for path, fn, _ in CASES:
    s = io.open(path, encoding='utf-8').read()
    body = grab(s, fn)
    calls = {}
    for m in re.finditer(r'\b([A-Z][A-Za-z0-9_]*)\s*\(', body):
        calls[m.group(1)] = calls.get(m.group(1), 0) + 1
    print('== %s :: %s  (%d 行)' % (path.split('/')[-3], fn, body.count('\n')))
    for k in sorted(calls):
        if k in SKIP:
            continue
        print('   %-22s x%d' % (k, calls[k]))
    for pat in ('uint16_t', 'uint32_t', 'int32_t', 'unsigned', 'ReinterpretCast',
                'CMPMODE::GT', 'SetAtomic'):
        print('   [%s] %d' % (pat, body.count(pat)))
