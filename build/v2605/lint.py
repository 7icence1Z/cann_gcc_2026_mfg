# -*- coding: utf-8 -*-
# [v2605] 静态红线体检（4 文件字节 / CRLF / BOM / PRINTF / getenv / Duplicate<int64_t> / unsigned<->float）
import io
import os
import re

PKG = 'ops/radius/v2605-us4-break5'
F = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
     'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
PATS = [
    (r'\bPRINTF\s*\(', 'PRINTF'),
    (r'\bgetenv\b', 'getenv'),
    (r'getenv_s', 'getenv_s'),
    (r'Duplicate\s*<\s*int64_t', 'Duplicate<int64_t>'),
    (r'\(\s*float\s*\)\s*\(\s*uint', '(float)(uint...)'),
    (r'\(\s*float\s*\)\s*\(\s*unsigned', '(float)(unsigned...)'),
    (r'\(\s*uint(?:8|16|32|64)_t\s*\)\s*\(\s*[a-zA-Z_][\w\.\[\]]*\s*\)', 'uint cast (review)'),
]
bad = 0
tot = 0
for f in F:
    p = os.path.join(PKG, f)
    raw = open(p, 'rb').read()
    tot += len(raw)
    s = raw.decode('utf-8')
    print('%-30s %7d  CRLF=%d  CR=%d  BOM=%s' % (
        f, len(raw), raw.count(b'\r\n'), raw.count(b'\r'),
        raw[:3] == b'\xef\xbb\xbf'))
    for pat, desc in PATS:
        for m in re.finditer(pat, s):
            ln = s[:m.start()].count('\n') + 1
            print('   LINT ' + desc + '  ' + f + ':' + str(ln))
            bad += 1
print('TOTAL=%d   (<386000: %s)   lint hits=%d' % (tot, tot < 386000, bad))

h = io.open(os.path.join(PKG, 'op_host', 'radius.cpp'), encoding='utf-8').read()
for i, l in enumerate(h.split('\n')):
    if 'currentWorkspace' in l or 'GetWorkspaceSizes' in l:
        print('  host L%d: %s' % (i + 1, l.strip()))
k = io.open(os.path.join(PKG, 'op_kernel', 'radius.cpp'), encoding='utf-8').read()
for l in k.split('\n'):
    if 'static_assert(sizeof(RadiusTilingData)' in l:
        print('  kernel: ' + l.strip())
