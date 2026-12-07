import hashlib
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
PKGS = ['v2335-us4-fma', 'v2390-delA', 'v2391-delB', 'v2392-delC', 'v2393-delD', 'v2394-delE']
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h']
ref = {}
for pkg in PKGS:
    for f in FILES:
        p = os.path.join(ROOT, 'ops', 'radius', pkg, f.replace('/', os.sep))
        raw = io.open(p, 'rb').read()
        ref.setdefault(f, hashlib.md5(raw).hexdigest())
        same = '' if ref[f] == hashlib.md5(raw).hexdigest() else '  <== 与基线不同'
        if pkg == PKGS[0] or f == 'op_kernel/radius.cpp':
            print('%-14s %-32s %7d B  %s%s'
                  % (pkg, f, len(raw), hashlib.md5(raw).hexdigest(), same))
    n = os.path.join(ROOT, 'ops', 'radius', pkg, 'NOTES.md')
    if pkg != PKGS[0]:
        raw = io.open(n, 'rb').read()
        print('%-14s %-32s %7d B  %s  CRLF=%d BOM=%d'
              % (pkg, 'NOTES.md', len(raw), hashlib.md5(raw).hexdigest(),
                 raw.count(b'\r\n'), 1 if raw.startswith(b'\xef\xbb\xbf') else 0))
print('')
print('=== 五发的唯一改动段（逐行内容，供报告引用）===')
SPANS = {'v2390-delA': (5000, 5010), 'v2391-delB': (4974, 4988), 'v2392-delC': (5104, 5122),
         'v2393-delD': (5505, 5518), 'v2394-delE': (5089, 5106)}
for pkg, (a, b) in SPANS.items():
    t = io.open(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
                encoding='utf-8').read().split('\n')
    print('--- %s  (总行数 %d)' % (pkg, len(t)))
    for i in range(a - 1, min(b, len(t))):
        print('%5d| %s' % (i + 1, t[i][:104]))
