# -*- coding: utf-8 -*-
"""v2028-csr-plana: 上传面自检（4 文件字节/md5/LF、禁 `(float)(无符号)`、UB 峰值、SyncAll 计数）。"""
import hashlib
import io
import os
import re
import sys

PKG = 'v2028-csr-plana'
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PD = os.path.join(ROOT, 'ops', 'radius', PKG)
FILES = [
    'op_kernel/radius.cpp',
    'op_host/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]
LIMIT = 388000

tot = 0
for rel in FILES:
    p = os.path.join(PD, rel)
    b = open(p, 'rb').read()
    tot += len(b)
    crlf = b.count(b'\r\n')
    bare_cr = b.count(b'\r') - crlf
    md5 = hashlib.md5(b).hexdigest()
    print('%-30s %8d B  CRLF=%d  bareCR=%d  md5=%s' % (rel, len(b), crlf, bare_cr, md5))
print('%-30s %8d B  (limit %d, headroom %d)' % ('TOTAL', tot, LIMIT, LIMIT - tot))

k = io.open(os.path.join(PD, 'op_kernel/radius.cpp'), 'r', encoding='utf-8', newline='').read()

# 1) AICore 禁 unsigned<->浮点 强转
bad = []
for m in re.finditer(r'\(float\)\s*\(', k):
    tail = k[m.start():m.start() + 90]
    bad.append(tail.replace('\n', ' '))
print('\n(float)(... casts: %d' % len(bad))
for t in bad:
    print('   ', t)

# 2) SyncAll / 屏障统计（只统计 RadiusGlobalCSR 体内）
i0 = k.index('bool RadiusGlobalCSR(')
i1 = k.index('template bool RadiusGlobalCSR<2, false')
body = k[i0:i1]
print('\nCSR body lines: %d' % body.count('\n'))
print('  syncAll()          : %d' % body.count('syncAll();'))
print('  PipeBarrier<PIPE_ALL>: %d' % body.count('PipeBarrier<PIPE_ALL>()'))
print('  PipeBarrier<PIPE_V>  : %d' % body.count('PipeBarrier<PIPE_V>()'))
print('  SetFlag<..V_MTE3>   : %d' % body.count('SetFlag<HardEvent::V_MTE3>'))
print('  WaitFlag<..V_MTE3>  : %d' % body.count('WaitFlag<HardEvent::V_MTE3>'))
print('  SetFlag<..MTE3_V>   : %d' % body.count('SetFlag<HardEvent::MTE3_V>'))
print('  WaitFlag<..MTE3_V>  : %d' % body.count('WaitFlag<HardEvent::MTE3_V>'))

# 3) 违规 API
for pat in ['Muls<', 'CreateVecIndex', 'Duplicate<int64_t>', 'ArithProgression',
            'Select(', 'PRINTF', 'getenv']:
    n = k.count(pat)
    if n:
        print('  !! %s x%d' % (pat, n))

# 4) 合规 8：2400 必须清零
for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp'):
    t = io.open(os.path.join(PD, rel), 'r', encoding='utf-8', newline='').read()
    print('%s: "2400" x%d  "tp1_sig" x%d' % (rel, t.count('2400'), t.count('tp1_sig')))

# 5) UB 峰值
m = re.search(r'ring64\s*\{\s*TPosition::VECCALC,\s*(\d+),\s*(\d+)\s*\}', k)
print('\nring64 off=%s len=%s => peak=%d B' % (m.group(1), m.group(2),
      int(m.group(1)) + int(m.group(2)) * 8))
