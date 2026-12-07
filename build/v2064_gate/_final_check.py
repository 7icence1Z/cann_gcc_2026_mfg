# -*- coding: utf-8 -*-
"""[v2064] 交付自检：4 文件体积/CRLF/md5 + 三条红线（workspace=0 / 无 (float)(无符号) / 无 Muls<int32>）。"""
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = 'v2064-us4-bd8-cap2k'
BASE = os.path.join(ROOT, 'ops', 'radius', PKG)
FILES = [
    ('op_kernel/radius.cpp', BASE),
    ('op_kernel/radius_tiling.h', BASE),
    ('op_kernel/tiling_key_radius.h', BASE),
    ('op_host/radius.cpp', BASE),
]
LIMIT = 390 * 1024 - 1024              # 398 336? 用任务给的 399360
LIMIT = 399360
tot = 0
print('== 4 文件体积 / 行尾 / md5 ==')
for rel, base in FILES:
    p = os.path.join(base, rel)
    raw = open(p, 'rb').read()
    tot += len(raw)
    crlf = raw.count(b'\r\n')
    lf = raw.count(b'\n')
    print('  %-28s %8d B  LF=%6d CRLF=%d  md5=%s'
          % (rel, len(raw), lf, crlf, hashlib.md5(raw).hexdigest()))
print('  合计 %d B / 上限 %d B（余 %d B）' % (tot, LIMIT, LIMIT - tot))
print('  体积: %s   行尾: %s' % ('OK' if tot < LIMIT else 'OVER',
                                'OK(LF only)' if all(open(os.path.join(b, r), 'rb').read().count(b'\r\n') == 0
                                                     for r, b in FILES) else 'HAS CRLF'))

kn = io.open(os.path.join(BASE, 'op_kernel', 'radius.cpp'), encoding='utf-8').read()
ho = io.open(os.path.join(BASE, 'op_host', 'radius.cpp'), encoding='utf-8').read()

print('')
print('== 红线三条 ==')
#   ① workspace 必须严格 = 0
ws = re.findall(r'[^\n]*Workspace[^\n]*', ho) + re.findall(r'[^\n]*workspace[^\n]*', ho)
hit = [l.strip() for l in ws if '= 0' in l or '0;' in l]
print('  workspace 赋值行: %s' % (hit if hit else '未找到（← 需要人工确认）'))
print('  host L220 附近:')
for i, ln in enumerate(ho.split('\n'), 1):
    if 'currentWorkspace' in ln:
        print('    L%d: %s' % (i, ln.strip()))

#   ② 禁 `(float)(<无符号表达式>)`
bad_float = []
for i, ln in enumerate(kn.split('\n'), 1):
    for m in re.finditer(r'\(float\)\s*\(([^()]*)\)', ln):
        inner = m.group(1)
        if re.search(r'\b\w*u\b|unsigned|uint\d+_t', inner):
            bad_float.append((i, ln.strip()))
print('  (float)(无符号 ...) : %s' % ('无' if not bad_float else bad_float))

#   ③ 禁 `Muls<int32>`
muls = [(i, ln.strip()) for i, ln in enumerate(kn.split('\n'), 1)
        if re.search(r'Muls\s*<\s*int32', ln)]
print('  Muls<int32...>      : %s' % ('无' if not muls else muls))

#   ④ `wide_axis` 的 cap 常量（唯一变量）
print('')
print('== 唯一变量（host cap）==')
for i, ln in enumerate(ho.split('\n'), 1):
    if 'int32_t cap' in ln:
        print('  host L%d: %s' % (i, ln.strip()))

#   ⑤ UB 预算断言
print('')
print('== 内核容量闸 / 预算断言 ==')
for i, ln in enumerate(kn.split('\n'), 1):
    if ('nq > 64' in ln or 'tot8 > 2048' in ln or '188u * 1024u' in ln
            or 'maxNq * kpad0 > 2048LL' in ln or 'nq <= 16' in ln):
        print('  L%-5d %s' % (i, ln.strip()))
