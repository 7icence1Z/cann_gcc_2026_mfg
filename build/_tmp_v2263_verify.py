# -*- coding: utf-8 -*-
# [v2263] 终检：包体不变量 + 生成锚点行号（写进 NOTES 之前必须复核一遍）
import hashlib
import io
import os

PKG = os.path.join('ops', 'radius', 'v2263-us4-d3gm')
BASE = os.path.join('ops', 'radius', 'v2221-s4pack-c4dma')
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def rd(p):
    with open(p, 'rb') as f:
        return f.read()


tot = 0
for rel in FILES:
    b = rd(os.path.join(PKG, rel))
    tot += len(b)
    crlf = b.count(b'\r\n')
    bare_cr = b.count(b'\r') - crlf
    same = 'verbatim' if b == rd(os.path.join(BASE, rel)) else '**改过**'
    print('%-32s %7d B  md5 %s  CRLF=%d 裸CR=%d  %s'
          % (rel, len(b), hashlib.md5(b).hexdigest(), crlf, bare_cr, same))
print('四文件合计 %d B (%.1f KB)  余量 %d B' % (tot, tot / 1024.0, 390 * 1024 - tot))

k = rd(os.path.join(PKG, 'op_kernel/radius.cpp')).decode('utf-8')
print('brace %d/%d ; Gather( %d ; GatherMask( %d ; SetValue %d ; PRINTF %d ; getenv %d'
      % (k.count('{'), k.count('}'), k.count('Gather('), k.count('GatherMask('),
         k.count('SetValue'), k.count('PRINTF'), k.count('getenv')))
lines = k.split('\n')
print('行数 %d' % len(lines))
for i, ln in enumerate(lines, 1):
    s = ln.strip()
    if ('mk3' in s or 'MWUS' in s or 'nacnt' in s or 'rawI' in s or 'rsv' in s) and \
            ('LocalTensor' in s or 'constexpr' in s or 'SetValue' in s or 'Adds(mk3' in s
             or 'GatherMask(' in s or 'for (uint32_t' in s or 'GetValue' in s
             or 'nacnt' in s or 'uint64_t rsv' in s or 'LocalTensor<int32_t> rawI' in s):
        print('%5d| %s' % (i, s[:120]))
