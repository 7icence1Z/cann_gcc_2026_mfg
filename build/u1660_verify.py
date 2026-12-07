# -*- coding: utf-8 -*-
"""u1660_verify.py -- v1660-union 的交付物体检（4 文件 / 体积 / 换行 / 禁术 / 与上游逐字节关系）。"""
import hashlib
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1660-union')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec')
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h']
bad = 0


def rd(p):
    with open(p, 'rb') as f:
        return f.read()


print('== v1660-union 交付物体检 ==')
tot = 0
for rel in FILES:
    p = os.path.join(PKG, rel.replace('/', os.sep))
    b = rd(p)
    tot += len(b)
    print('  %-28s %7d B  md5 %s  CRLF=%d' % (rel, len(b), hashlib.md5(b).hexdigest().upper(), b.count(b'\r\n')))
    if b.count(b'\r\n'):
        print('  !! CRLF'); bad += 1
    if rel != 'op_kernel/radius.cpp':
        same = b == rd(os.path.join(BASE, rel.replace('/', os.sep)))
        print('       vs v940 逐字节相同: %s' % same)
        if not same:
            bad += 1
print('  源码合计 %d B（< 390 KB: %s）' % (tot, tot < 390 * 1024))
if tot >= 390 * 1024:
    bad += 1

# 目录里只准有这 4 个文件 + NOTES.md
have = []
for r, _d, fs in os.walk(PKG):
    for fn in fs:
        have.append(os.path.relpath(os.path.join(r, fn), PKG).replace('\\', '/'))
extra = sorted(set(have) - set(FILES) - {'NOTES.md'})
print('  包内文件: %s' % sorted(have))
if extra:
    print('  !! 多余文件 %s' % extra); bad += 1

k = rd(os.path.join(PKG, 'op_kernel', 'radius.cpp')).decode('utf-8', 'replace')
for pat, why in (('(float)(', 'AICore 禁 unsigned↔float 强转'),
                 ('PRINTF', '禁用 PRINTF'), ('getenv', '禁用 getenv'),
                 ('subp', 'v1640 残留'), ('qcut', 'v1640 残留'),
                 ('RadiusCellExactSplit', 'v1640 残留'), ('RCELL_INSTR', 'v1640 残留')):
    n = k.count(pat)
    tag = 'ok' if n == 0 else '!!'
    print('  %-2s %-28s %d 处（%s）' % (tag, pat, n, why))
    if n:
        bad += 1
# 三个机制的锚点必须在
for pat, who in (('QREG_MAX', 'v1620'), ('mw == 0xFFFFFFFFu', 'v1630'), ('(DD == 2) ? 3008', 'v1650')):
    n = k.count(pat)
    print('  %-2s 锚点 %-24s %d 处（%s 已在）' % ('ok' if n >= 1 else '!!', pat, n, who))
    if n < 1:
        bad += 1
print('')
print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
sys.exit(0 if bad == 0 else 1)
