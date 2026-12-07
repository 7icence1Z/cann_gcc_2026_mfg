# -*- coding: utf-8 -*-
"""一次性审计：v543-segvec 的 4 个上传文件 vs 判题通过的 v511-f2cast。"""
import hashlib
import io
import os
import re

FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
BASE = 'v511-f2cast'
CUR = 'v543-segvec'


def md5(p):
    with io.open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


for f in FILES:
    a = md5(os.path.join('ops/radius', BASE, f))
    b = md5(os.path.join('ops/radius', CUR, f))
    print('%-30s v511=%s v543=%s  %s' % (f, a, b,
                                         'SAME(已证)' if a == b else 'DIFF'))

print('')
for pkg in (BASE, CUR):
    p = os.path.join('ops/radius', pkg, 'op_kernel/radius.cpp')
    s = io.open(p, encoding='utf-8', newline='').read()
    inc = sorted(set(re.findall(r'#\s*include\s*[<"]([^>"]+)[>"]', s)))
    print('%s includes:' % pkg)
    for i in inc:
        print('   ', i)

# 内核里 a.<成员> 使用 vs RadiusCoreArgs 成员
p = os.path.join('ops/radius', CUR, 'op_kernel/radius.cpp')
s = io.open(p, encoding='utf-8', newline='').read()
s = re.sub(r'//[^\n]*', '', s)
s = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
m = re.search(r'struct\s+RadiusCoreArgs\s*\{(.*?)\n\};', s, re.S)
body = m.group(1)
mem = set()
for decl in body.split(';'):
    d = decl.strip()
    if d:
        mm = re.search(r'([A-Za-z_]\w*)\s*(?:=\s*[^,]*)?$', d)
        if mm:
            mem.add(mm.group(1))
used = set(re.findall(r'\ba\s*\.\s*([A-Za-z_]\w*)', s)) | set(
    re.findall(r'\ba\.\s*([A-Za-z_]\w*)', s))
print('')
print('RadiusCoreArgs 成员 (%d): %s' % (len(mem), ' '.join(sorted(mem))))
print('内核用到但结构体没有: %s' % (' '.join(sorted(used - mem)) or '（无）'))
