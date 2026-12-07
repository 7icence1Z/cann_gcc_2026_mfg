# -*- coding: utf-8 -*-
"""v2202-c5-cidfold: 从 v2192-ms-tail3del 复制，再把 v2136->v2174 的 cidfold 改动
三方合并进来（base=v2136, ours=v2192, theirs=v2174）。

只新建 ops/radius/v2202-c5-cidfold/**；不写任何既有包；不碰 git。
"""
import difflib
import hashlib
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
KD = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v2136-c2-thin-unlock'
OURS = 'v2192-ms-tail3del'
THEIRS = 'v2174-add-i32-cid'
NEW = 'v2202-c5-cidfold'
KERN = 'op_kernel/radius.cpp'
FILES4 = ['op_host/radius.cpp', KERN, 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h']


def rdb(p):
    with open(p, 'rb') as f:
        return f.read()


def md5b(b):
    return hashlib.md5(b).hexdigest()


def lines(p):
    b = rdb(p)
    assert b'\r' not in b, p + ' 含 CR'
    return b.decode('utf-8').split('\n')


def ops(base, other):
    sm = difflib.SequenceMatcher(None, base, other, autojunk=False)
    return [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in sm.get_opcodes()
            if t != 'equal']


def merge3(base, ours, theirs, tag):
    ev = []
    for t, i1, i2, j1, j2 in ops(base, ours):
        ev.append((i1, i2, ours[j1:j2], 'ours', t))
    for t, i1, i2, j1, j2 in ops(base, theirs):
        ev.append((i1, i2, theirs[j1:j2], 'theirs', t))
    ev.sort(key=lambda e: (e[0], e[1]))
    out, pos = [], 0
    for i1, i2, newl, src, t in ev:
        if i1 < pos:
            raise SystemExit('%s: 变更区间重叠 @base L%d (pos=%d, %s)' % (tag, i1 + 1, pos, src))
        out.extend(base[pos:i1])
        out.extend(newl)
        pos = i2
    out.extend(base[pos:])
    return out


kp = lambda pkg: os.path.join(KD, pkg, KERN)
B = lines(kp(BASE))
O = lines(kp(OURS))
T = lines(kp(THEIRS))
M = merge3(B, O, T, 'kernel')

# ---- 断言 1：与 v2192 的 diff 恰好 14 块，且每块的 new 行 == v2174 对应块 ----
h_om = ops(O, M)
h_bt = ops(B, T)
assert len(h_om) == len(h_bt) == 14, (len(h_om), len(h_bt))
for k, ((t1, b1, b2, t1a, t1b), (t2, o1, o2, m1, m2)) in enumerate(zip(h_bt, h_om)):
    if M[m1:m2] != T[t1a:t1b]:
        raise SystemExit('块 %d new 行与 v2174 不同' % k)
    if O[o1:o2] != B[b1:b2]:
        raise SystemExit('块 %d 的旧行在 v2192 里被改过（不正交）' % k)

# ---- 断言 2：与 v2174 的 diff 恰好 6 块 == v2192 自己的 6 块 ----
h_tm = ops(T, M)
h_bo = ops(B, O)
assert len(h_tm) == len(h_bo) == 6, (len(h_tm), len(h_bo))
for k, ((t1, b1, b2, o1, o2), (t2, t1a, t1b, m1, m2)) in enumerate(zip(h_bo, h_tm)):
    if M[m1:m2] != O[o1:o2]:
        raise SystemExit('v2192 块 %d 在合并结果里变形' % k)
    if T[t1a:t1b] != B[b1:b2]:
        raise SystemExit('v2192 块 %d 的旧行在 v2174 里被改过（不正交）' % k)

# ---- 断言 3：v2202 的 kernel 行数 = |v2192| + (|v2174|-|v2136|) ----
delta = len(T) - len(B)
assert len(M) == len(O) + delta, (len(M), len(O), delta)

dst = os.path.join(KD, NEW)
if os.path.exists(dst):
    raise SystemExit('目标已存在，拒绝覆盖：' + dst)
shutil.copytree(os.path.join(KD, OURS), dst)

txt = '\n'.join(M)
with io.open(os.path.join(dst, KERN), 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)

print('== 新建 %s（从 %s 整目录复制）==' % (NEW, OURS))
print('  v2136 kernel %d B / v2174 %d B / v2192 %d B / v2202 %d B'
      % (len(rdb(kp(BASE))), len(rdb(kp(THEIRS))), len(rdb(kp(OURS))),
         len(rdb(os.path.join(dst, KERN)))))
print('  行数：%d -> %d（delta %+d）' % (len(O), len(M), delta))
print('  hunk：v2192->v2202 = %d 块（与 v2136->v2174 逐块 new 行相同）' % len(h_om))
print('        v2174->v2202 = %d 块（与 v2136->v2192 逐块 new 行相同）' % len(h_tm))
tot = 0
for rel in FILES4:
    b = rdb(os.path.join(dst, rel))
    tot += len(b)
    print('  %-32s %8d B  md5=%s  %s' % (rel, len(b), md5b(b),
          'IDENTICAL(v2192)' if b == rdb(os.path.join(KD, OURS, rel)) else 'DIFF'))
print('  合计 %d B / 390000（余 %d）' % (tot, 390000 - tot))
print('  新增行（vs v2192）:')
for t, i1, i2, j1, j2 in h_om:
    print('    base-L%d..%d  -%d/+%d  -> new L%d..%d'
          % (i1 + 1, i2, i2 - i1, j2 - j1, j1 + 1, j2))
