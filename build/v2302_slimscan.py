# -*- coding: utf-8 -*-
"""[v2302] 注释瘦身探针：量出可删的注释字节数（不写文件）。"""
import io

P = 'ops/radius/v2302-flat-idx-dynnb/op_kernel/radius.cpp'
raw = io.open(P, 'rb').read()
lines = raw.replace(b'\r\n', b'\n').split(b'\n')
print('total', len(raw), 'lines', len(lines))

A0, A1 = 5630, 6112          # RadiusFlatIdx2 主体


def scan(a, b, tag):
    full = trail = 0
    nfull = ntrail = 0
    strs = 0
    for i in range(a, min(b, len(lines))):
        L = lines[i]
        s = L.strip()
        if s.startswith(b'//'):
            full += len(L) + 1
            nfull += 1
            continue
        if s == b'':
            continue
        if b'"' in L:
            strs += 1
        j = L.find(b'//')
        if j >= 0:
            trail += len(L) - j
            ntrail += 1
    print('%-14s full=%6d (%3d) trail=%6d (%3d) strlines=%d'
          % (tag, full, nfull, trail, ntrail, strs))
    return full, trail


f1, t1 = scan(A0, A1, 'arm')
f2, t2 = scan(0, len(lines), 'whole')
print('---')
print('若 arm 全部注释删净:  %d' % (len(raw) - f1 - t1))
print('若全文件全行注释删净: %d' % (len(raw) - f2))
