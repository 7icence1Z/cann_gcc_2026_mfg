# -*- coding: utf-8 -*-
"""v2271 定稿体检：4 文件字节数 + 总预算 + md5 + CRLF + 禁词 + 结构位置。"""
import hashlib
import io
import os
import re

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2271-c3-rawscan')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2265-c5-postS-ign')
FILES = ['NOTES.md', 'op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

FORBID = ['printf', 'fprintf', 'stdio', 'stderr', 'getenv', 'cerr', 'cstdio', 'puts(']

tot = 0
print('== v2271-c3-rawscan ==')
for f in FILES:
    p = os.path.join(PKG, f.replace('/', os.sep))
    d = io.open(p, 'rb').read()
    md5 = hashlib.md5(d).hexdigest()
    txt = d.decode('utf-8')
    crlf = d.count(b'\r\n')
    bad = [t for t in FORBID if t in txt]
    print('  %-28s %7d B  crlf=%d  md5 %s%s' % (f, len(d), crlf,
                                                md5, ('  禁词!' + ','.join(bad)) if bad else ''))
    if not f.endswith('NOTES.md'):
        tot += len(d)
print('  上传 4 文件合计 %d B（红线 < 389000，余量 %d）' % (tot, 389000 - tot))

k = io.open(os.path.join(PKG, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read()
L = k.split('\n')
def line_of(pat, name):
    hits = [i + 1 for i, l in enumerate(L) if pat in l]
    print('  %-26s %s' % (name, hits[:6]))
    return hits
print('== 结构 ==')
b = line_of('======== [CORE-BEGIN] ========', 'CORE-BEGIN')
e = line_of('======== [CORE-END] ========', 'CORE-END')
a = line_of('bool RadiusC3RawScan(const RadiusCoreArgs &a) {', 'arm 定义')
h = line_of('if (RadiusC3RawScan<2, true>(args_))', 'dispatch 钩子')
s = line_of('if (RadiusGlobalCSR<2, true>(args_, DevSyncAll{})) { return; }', '基线 CSR 派发')
print('  顺序检查: 定义 %d < 钩子 %d < 基线派发 %d ; 臂在 CORE 内(%d..%d): %s'
      % (a[0], h[0], s[0], b[0], e[0], b[0] < a[0] < e[0] and b[0] < h[0] < e[0]))

print('== 与基线逐文件比对 ==')
for f in FILES[1:]:
    p1 = os.path.join(PKG, f.replace('/', os.sep))
    p0 = os.path.join(BASE, f.replace('/', os.sep))
    d1 = io.open(p1, 'rb').read()
    d0 = io.open(p0, 'rb').read()
    print('  %-28s %s' % (f, 'IDENTICAL' if d1 == d0 else 'CHANGED (+%d B)' % (len(d1) - len(d0))))

print('== 禁方向自检 ==')
for pat in ['Muls<int32_t>', 'Duplicate<int64_t>', 'ArithProgression']:
    print('  %-22s %d 处' % (pat, k.count(pat)))
uf = re.findall(r'\(float\)\([A-Za-z_][A-Za-z0-9_]*\s*\*', k)
print('  (float)(x * ...) 疑似无符号转浮点: %d 处 %s' % (len(uf), uf[:4]))
