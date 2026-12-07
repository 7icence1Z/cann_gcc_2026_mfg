# -*- coding: utf-8 -*-
"""v2024-c2direct-clean 交付自检（只读）：
  ① 4 个提交文件清单 + 尺寸 + md5；② LF/CR 计数；③ (float)(<无符号>) 计数；
  ④ `RadiusUbDirect` 是否 == v2014 原文；⑤ 除 `RadiusUbDirect` 与头部 13 行注释外，
     是否与 v2022-c2direct 逐行相同（差分只允许落在"函数体换回 + 头部说明"两处）；
  ⑥ workspace 行；⑦ static_assert / uEnd 常量。
"""
import hashlib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = 'v2024-c2direct-clean'
P = os.path.join(ROOT, 'ops', 'radius', PKG)
PAR = os.path.join(ROOT, 'ops', 'radius', 'v2022-c2direct')
REF = os.path.join(ROOT, 'ops', 'radius', 'v2014-c3q40-il8', 'op_kernel', 'radius.cpp')
SIG = '__aicore__ inline bool RadiusUbDirect('

SUBFILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def L(p):
    return io.open(p, encoding='utf-8', newline='').read().split('\n')


def find_sig(ls):
    for i, l in enumerate(ls):
        if l.startswith(SIG):
            return i
    raise SystemExit('no sig')


def match_end(ls, s):
    d = 0
    st = False
    i = s
    while i < len(ls):
        for ch in ls[i]:
            if ch == '{':
                d += 1
                st = True
            elif ch == '}':
                d -= 1
        if st and d == 0:
            return i
        i += 1
    raise SystemExit('unbalanced')


def md5(t):
    return hashlib.md5(t.encode('utf-8')).hexdigest()


print('=== ① 提交文件（4 个） ===')
tot = 0
for rel in SUBFILES:
    p = os.path.join(P, rel)
    b = io.open(p, 'rb').read()
    tot += len(b)
    print('  %-28s %8d B  %s' % (rel, len(b),
                                 'OK <390KB' if len(b) < 390 * 1024 else 'TOO BIG'))
print('  合计 %d B' % tot)
extra = [f for f in os.listdir(P)]
print('  包内条目：%r' % sorted(extra))

print('\n=== ② 编码 ===')
raw = io.open(os.path.join(P, 'op_kernel/radius.cpp'), 'rb').read()
print('  CRLF=%d  CR=%d  bytes=%d  md5=%s'
      % (raw.count(b'\r\n'), raw.count(b'\r'), len(raw),
         hashlib.md5(raw).hexdigest()))
ctrl = [hex(ord(c)) for c in raw.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('  控制字符：%r' % ctrl)

print('\n=== ③ (float)(<无符号>) 扫描 ===')
src = raw.decode('utf-8').split('\n')
pat = re.compile(r'\(float\)\s*\(\s*(?:\(\s*)?(?:unsigned|uint\d+_t|\w*size_t)')
hits = [(i + 1, l.strip()[:120]) for i, l in enumerate(src) if pat.search(l)]
print('  hits = %d' % len(hits))
for i, l in hits:
    print('   ', i, l)
bad = re.findall(r'\(float\)\s*\(([^()]*(?:\([^()]*\))?[^()]*)\)', raw.decode('utf-8'))
print('  全部 (float)(...) 形态：%r' % sorted(set(x.strip() for x in bad)))

print('\n=== ④ RadiusUbDirect 一致性 ===')
a = src
ai = find_sig(a)
aj = match_end(a, ai)
mine = '\n'.join(a[ai:aj + 1])
r = L(REF)
ri = find_sig(r)
rj = match_end(r, ri)
ref = '\n'.join(r[ri:rj + 1])
print('  v2024 UbDirect 行数=%d md5=%s' % (aj - ai + 1, md5(mine)))
print('  v2014 UbDirect 行数=%d md5=%s' % (rj - ri + 1, md5(ref)))
print('  与 v2014 逐字节相同：%s' % (mine == ref))
par = L(os.path.join(PAR, 'op_kernel/radius.cpp'))
pi = find_sig(par)
pj = match_end(par, pi)
print('  与 v2022 UbDirect 不同：%s' % (mine != '\n'.join(par[pi:pj + 1])))

print('\n=== ⑤ 除该函数外是否与 v2022 相同 ===')
# 把两边函数体都替换成占位，再整体比
def without(ls, s, e):
    return ls[:s] + ['<<UBDIRECT>>'] + ls[e + 1:]
x = without(a, ai, aj)
y = without(par, pi, pj)
import difflib
d = [l for l in difflib.unified_diff(y, x, 'v2022', 'v2024', n=0, lineterm='')
     if l.startswith(('+', '-')) and not l.startswith(('+++', '---'))]
print('  除函数体外的差异行数：%d' % len(d))
for l in d:
    print('   ', l[:150])

print('\n=== ⑥ workspace / UB ===')
for i, l in enumerate(src, 1):
    if 'GetWorkspaceSizes' in l or 'workspace' in l.lower() and 'size' in l.lower():
        print('   L%d: %s' % (i, l.strip()[:140]))
h = L(os.path.join(P, 'op_host/radius.cpp'))
for i, l in enumerate(h, 1):
    if 'Workspace' in l:
        print('   host L%d: %s' % (i, l.strip()[:140]))
for i, l in enumerate(src, 1):
    if 'uEnd' in l and ('constexpr' in l or 'static_assert' in l):
        print('   L%d: %s' % (i, l.strip()[:140]))
