# -*- coding: utf-8 -*-
"""v1961 出包前体检：编码 / 换行 / 违禁强转 / 体积 / 文件清单 / 与父包逐字节对比。

父包 = `ops/radius/v1942-cells-novs`（本包**只改** `op_kernel/radius.cpp`，其余 3 个上传文件必须逐字节相同）。
"""
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1961-c4-novs')
PAR = os.path.join(ROOT, 'ops', 'radius', 'v1942-cells-novs')

bad = 0
files = []
for dp, _dn, fn in os.walk(PKG):
    for f in fn:
        files.append(os.path.join(dp, f))
files.sort()

print('== 1. 文件清单与体积 ==')
tot = 0
for p in files:
    rel = os.path.relpath(p, PKG).replace('\\', '/')
    sz = os.path.getsize(p)
    tot += sz
    print('   %-28s %8d B' % (rel, sz))
print('   合计 %d B（%s 390 KB 硬门）' % (tot, '低于' if tot < 390 * 1024 else '**超过**'))
src = os.path.getsize(os.path.join(PKG, 'op_kernel', 'radius.cpp'))
print('   op_kernel/radius.cpp = %d B  %s'
      % (src, 'OK（< 390 KB）' if src < 390 * 1024 else 'FAIL'))
if src >= 390 * 1024:
    bad += 1

print('== 2. 编码 / 换行 ==')
for p in files:
    if not p.endswith(('.cpp', '.h', '.md')):
        continue
    b = io.open(p, 'rb').read()
    rel = os.path.relpath(p, PKG).replace('\\', '/')
    try:
        b.decode('utf-8')
        u = 'utf8-OK'
    except UnicodeDecodeError as e:
        u = 'utf8-FAIL(%s)' % e
        bad += 1
    crlf = b.count(b'\r\n')
    lone = b.count(b'\r') - crlf
    flag = 'OK' if (crlf == 0 and lone == 0) else 'FAIL'
    if flag == 'FAIL':
        bad += 1
    print('   %-28s %-22s CRLF=%d 裸CR=%d  %s' % (rel, u, crlf, lone, flag))

print('== 3. AICore 禁 unsigned<->浮点 强转 ==')
pat = re.compile(r'\(float\)\s*\(\s*(?:uint|unsigned|size_t|std::size_t|\w*[uU]\d*_t)')
srcs = [p for p in files if p.endswith(('.cpp', '.h'))]
hit = 0
for p in srcs:
    t = io.open(p, encoding='utf-8').read()
    for i, ln in enumerate(t.split('\n'), 1):
        if pat.search(ln) and 'SetValue' not in ln:
            print('   [注意] %s:%d %s' % (os.path.basename(p), i, ln.strip()[:110]))
            hit += 1
print('   可疑行 = %d（0 才干净；`(float)(int32_t)` 中转不算）' % hit)
if hit:
    bad += 1

print('== 4. 与父包的文件差异 ==')
for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp'):
    a = io.open(os.path.join(PAR, rel), 'rb').read()
    b = io.open(os.path.join(PKG, rel), 'rb').read()
    ha = hashlib.md5(a).hexdigest().upper()
    hb = hashlib.md5(b).hexdigest().upper()
    print('   %-28s 父 %s  本 %s  %s'
          % (rel, ha[:12], hb[:12], '相同(冻结)' if a == b else '**已改**'))
    del ha, hb
for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    if io.open(os.path.join(PAR, rel), 'rb').read() != io.open(os.path.join(PKG, rel), 'rb').read():
        print('   FAIL %s 与父包不同（本包不许动它）' % rel)
        bad += 1

print('== 5. 违禁 API ==')
for p in srcs:
    t = io.open(p, encoding='utf-8').read()
    for api in ('PRINTF(', 'getenv', 'printf(', 'TODO', 'FIXME'):
        c = t.count(api)
        if c:
            print('   %s: %s × %d' % (os.path.basename(p), api, c))
            bad += 1

print('== 6. 唯一变量：只许 `op_kernel/radius.cpp` 与父包不同 ==')
for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    a = io.open(os.path.join(PAR, rel), 'rb').read()
    b = io.open(os.path.join(PKG, rel), 'rb').read()
    print('   %-28s %s' % (rel, '逐字节相同' if a == b else '**不同 ⇒ FAIL**'))

print('')
print('HYGIENE: %s' % ('PASS' if bad == 0 else 'FAIL (%d 处)' % bad))
sys.exit(0 if bad == 0 else 1)
