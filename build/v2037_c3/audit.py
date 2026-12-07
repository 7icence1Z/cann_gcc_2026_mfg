# -*- coding: utf-8 -*-
"""v2037-c3-fast 交付前红线自检（只读，不改包）。"""
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = 'v2037-c3-fast'
PAR = 'v2032b-csr-sortpool-fix'
D = os.path.join(ROOT, 'ops', 'radius', PKG)
P = os.path.join(ROOT, 'ops', 'radius', PAR)

SRC = ('op_host/radius.cpp', 'op_kernel/radius.cpp',
       'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h')
files = [os.path.join(D, r.replace('/', os.sep)) for r in SRC]
tot = 0
print('== 平台四件套（上传面）==')
for f in files:
    b = open(f, 'rb').read()
    tot += len(b)
    rel = os.path.relpath(f, D).replace(os.sep, '/')
    print('  %-28s %8d B  crlf=%d  md5=%s'
          % (rel, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest()[:12]))
print('  TOTAL = %d B   ceiling 385000   headroom %d   %s'
      % (tot, 385000 - tot, 'OK' if tot < 385000 else 'RED'))
extra = sorted(set(os.path.relpath(os.path.join(dp, f), D).replace(os.sep, '/')
                   for dp, dn, fn in os.walk(D) for f in fn) - set(SRC))
print('  包内其它文件（不上传）: %s' % extra)

print('\n== 红线逐条 ==')
ker = io.open(os.path.join(D, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read()
host = io.open(os.path.join(D, 'op_host', 'radius.cpp'), encoding='utf-8', newline='').read()
tkh = io.open(os.path.join(D, 'op_kernel', 'tiling_key_radius.h'), encoding='utf-8', newline='').read()
til = io.open(os.path.join(D, 'op_kernel', 'radius_tiling.h'), encoding='utf-8', newline='').read()
all4 = ker + host + tkh + til
print('  CRLF 总数            = %d' % all4.count('\r\n'))
print('  workspace 赋值       = %s' % re.findall(r'GetWorkspaceSizes[^;]{0,80};', host))
print('  "workspace = 0" 字样 = %d' % host.count('workspace = 0'))
bad = [m for m in re.finditer(r'\(float\)\((\w+)', ker)
       if m.group(1) in ('uint32_t', 'unsigned', 'size_t', 'uint16_t', 'uint8_t', 'uint64_t')]
print('  (float)(无符号变量)  = %d' % len(bad))
# 更狠一层：所有 (float)( <表达式> )，人工过一遍
susp = re.findall(r'\(float\)\(([^()]{1,40})\)', ker)
uns = [s for s in susp if re.search(r'\bu\w*[0-9]\b|\bunsigned\b|\buint', s)]
print('  (float)(<expr>) 总数 = %d ；含 u/int 无符号感 = %s' % (len(susp), uns[:6]))
print('  PipeBarrier<PIPE_V>  = %d' % ker.count('PipeBarrier<PIPE_V>'))
print('  AIV_ONLY             = %d' % tkh.count('AIV_ONLY'))
print('  us_cap=20            = %s' % re.findall(r'us_cap\s*=\s*\d+', host))

print('\n== 与父包逐文件差分 ==')
for rel in SRC:
    a = io.open(os.path.join(P, rel), encoding='utf-8', newline='').read().split('\n')
    b = io.open(os.path.join(D, rel), encoding='utf-8', newline='').read().split('\n')
    import difflib
    d = [l for l in difflib.unified_diff(a, b, lineterm='', n=0)
         if l[:1] in '+-' and l[:3] not in ('+++', '---')]
    print('  %-28s 变更 %d 行' % (rel, len(d)))
    if len(d) and rel.endswith('radius.cpp') and 'kernel' in rel:
        for l in d[:40]:
            print('      ' + l)
