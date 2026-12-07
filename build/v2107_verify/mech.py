# -*- coding: utf-8 -*-
import hashlib, io, os, re, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2107-us4-d3mask-tb8')
tot = 0
files = []
for base, _, fn in os.walk(PKG):
    for f in sorted(fn):
        p = os.path.join(base, f)
        rel = os.path.relpath(p, PKG).replace('\\', '/')
        d = io.open(p, 'rb').read()
        tot += len(d)
        files.append((rel, len(d), d.count(b'\r'), hashlib.md5(d).hexdigest().upper()))
print('文件明细（CR 必须是 0）：')
for rel, n, cr, md in files:
    print('  %-28s %7d B  CR=%d  md5 %s' % (rel, n, cr, md))
print('TOTAL = %d B（上限 399360 B，余 %d）' % (tot, 399360 - tot))
# 违禁构造
k = io.open(os.path.join(PKG, 'op_kernel', 'radius.cpp'), encoding='utf-8').read()
h = io.open(os.path.join(PKG, 'op_host', 'radius.cpp'), encoding='utf-8').read()
checks = [
    ('(float)( 无符号强转', len(re.findall(r'\(float\)\(\s*[a-zA-Z_][a-zA-Z0-9_.]*\s*\*', k))),
    ('Muls<int32_t>', k.count('Muls<int32_t>')),
    ('Duplicate<int64_t>', k.count('Duplicate<int64_t>')),
    ('PRINTF(', k.count('PRINTF(')),
    ('getenv', k.count('getenv')),
]
print('内核违禁构造检查：')
for name, n in checks:
    print('  %-22s %d  %s' % (name, n, 'OK' if n == 0 else '<<< 命中'))
print('本包改动标记行号：')
for tag, txt in (('kernel', k), ('host', h)):
    for i, ln in enumerate(txt.split(chr(10)), 1):
        if 'v2107' in ln:
            print('  %-6s L%-5d %s' % (tag, i, ln.strip()[:96]))
