# -*- coding: utf-8 -*-
"""v2192 建包前的只读分析：核 md5/行数/diff 形状/v2177 五 hunk 在 v2188 上的映射。"""
import hashlib
import io
import os
import sys
import difflib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
UPL = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
       'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def md5(path):
    return hashlib.md5(io.open(path, 'rb').read()).hexdigest()


def load(pkg, rel):
    raw = io.open(os.path.join(OPS, pkg, rel), 'rb').read()
    return raw


def lines_of(raw):
    return raw.decode('utf-8').split('\n')


for pkg in ['v2136-c2-thin-unlock', 'v2177-s5-tail3del', 'v2188-c3-bulkarm']:
    print('==', pkg)
    tot = 0
    for rel in UPL:
        b = load(pkg, rel)
        tot += len(b)
        print('   %-30s %8d B  crlf=%d  barecr=%d  md5=%s  lines=%d' % (
            rel, len(b), b.count(b'\r\n'), b.count(b'\r'),
            hashlib.md5(b).hexdigest(), b.count(b'\n')))
    print('   TOTAL %d B' % tot)

bp = 'v2136-c2-thin-unlock'
kp = load(bp, UPL[0]).decode('utf-8').split('\n')
k77 = load('v2177-s5-tail3del', UPL[0]).decode('utf-8').split('\n')
k88 = load('v2188-c3-bulkarm', UPL[0]).decode('utf-8').split('\n')

print('\n== diff v2136 -> v2177 (kernel) ==')
sm = difflib.SequenceMatcher(a=kp, b=k77, autojunk=False)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    print('  %-8s base[%d:%d] new[%d:%d]  -%d/+%d' % (tag, i1 + 1, i2 + 1, j1 + 1, j2 + 1, i2 - i1, j2 - j1))
    for l in kp[i1:i2]:
        print('     - %s' % l)
    for l in k77[j1:j2]:
        print('     + %s' % l)

print('\n== diff v2136 -> v2188 (kernel) ==')
sm2 = difflib.SequenceMatcher(a=kp, b=k88, autojunk=False)
for tag, i1, i2, j1, j2 in sm2.get_opcodes():
    if tag == 'equal':
        continue
    print('  %-8s base[%d:%d] new[%d:%d]  -%d/+%d' % (tag, i1 + 1, i2 + 1, j1 + 1, j2 + 1, i2 - i1, j2 - j1))
    for l in kp[i1:i2]:
        print('     - %s' % l)
    for l in k88[j1:j2]:
        print('     + %s' % l)

# 三文件是否逐字节相同
print('\n== 3 non-kernel files v2188 vs v2136 ==')
for rel in UPL[1:]:
    a = load(bp, rel)
    b = load('v2188-c3-bulkarm', rel)
    print('  %-30s %s' % (rel, 'IDENTICAL' if a == b else 'DIFF'))

# v2177 hunk 在 v2188 的映射：用 hunk 的旧文本在两边找
print('\n== hunk 文本在 v2188 中的定位 ==')
sm3 = difflib.SequenceMatcher(a=kp, b=k77, autojunk=False)
for tag, i1, i2, j1, j2 in sm3.get_opcodes():
    if tag == 'equal':
        continue
    oldfirst = kp[i1] if i2 > i1 else ''
    print('  hunk base L%d-%d  old_first=%r' % (i1 + 1, i2, oldfirst[:80]))
    if oldfirst:
        hits = [i + 1 for i, l in enumerate(k88) if l == oldfirst]
        print('     v2188 同文本行号: %r' % hits)
