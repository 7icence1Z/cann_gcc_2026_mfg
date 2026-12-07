# -*- coding: utf-8 -*-
"""v2276-us4-d3gm-c2rev 构建

血统：v2266-c2-revert (= v2265-c5-postS-ign + `segA = false;` 一行)
      + v2263-us4-d3gm 的唯一变量（D=3 解交错 3xGather -> 3x三周期 GatherMask，删 ix/ixs）
host 三文件与 v2265/v2266 逐字节相同；B=19 已由 host 的 v2098 `bstar` 逻辑提供，不改。

做法：v2265 行表按 v2263<->v2265 的 opcode 边界切一刀（前缀取 v2265、D3GM 区取 v2263、
后缀取 v2265），得到 v2265+D3GM；再叠加 v2265->v2266 的那一个 revert hunk。
不搬任何 v2265 独有特性（v2252 wcap / v2249+v2265 POSTSORT-INS / ignSame 加固）。
"""
import difflib, hashlib, io, os, shutil, sys

R = r'D:\cann_gcc_2026_mfg\ops\radius'
SRC = os.path.join(R, 'v2266-c2-revert')
DST = os.path.join(R, 'v2276-us4-d3gm-c2rev')


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')


K = lambda p: rd(os.path.join(R, p, 'op_kernel', 'radius.cpp'))
a, b, c = K('v2263-us4-d3gm'), K('v2265-c5-postS-ign'), K('v2266-c2-revert')

ops = [o for o in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if o[0] != 'equal']
d3 = [o for o in ops if o[1] < 2700]
drift = [o for o in ops if o[1] >= 2700]
print('hunks: total %d | D3GM %d | v2265-drift(不搬) %d' % (len(ops), len(d3), len(drift)))
for t, i1, i2, j1, j2 in drift:
    print('   keep v2265  %-8s v2263[%d:%d] v2265[%d:%d]' % (t, i1 + 1, i2, j1 + 1, j2))
assert len(d3) == 9

iF, iL = min(o[1] for o in d3), max(o[2] for o in d3)
jF, jL = min(o[3] for o in d3), max(o[4] for o in d3)
print('splice: v2263[%d:%d]  replaces  v2265[%d:%d]' % (iF + 1, iL, jF + 1, jL))

mid = b[:jF] + a[iF:iL] + b[jL:]

# --- v2265 -> v2266 的那一个 revert hunk ---
rev = [o for o in difflib.SequenceMatcher(None, b, c, autojunk=False).get_opcodes() if o[0] != 'equal']
assert len(rev) == 1, len(rev)
t, i1, i2, j1, j2 = rev[0]
old, new = b[i1:i2], c[j1:j2]
print('revert hunk: v2265[%d:%d] (-%d) -> v2266[%d:%d] (+%d)' % (i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1))
for ln in new:
    print('   + %s' % ln)
hits = [k for k in range(len(mid) - len(old) + 1) if mid[k:k + len(old)] == old]
assert len(hits) == 1, hits
mid[hits[0]:hits[0] + len(old)] = new

text = '\n'.join(mid)
if '\r\n' in text:
    sys.exit('FAIL: CRLF in kernel')
if not os.path.isdir(DST):
    os.makedirs(DST)
for rel in ('op_kernel', 'op_host'):
    d = os.path.join(DST, rel)
    if not os.path.isdir(d):
        os.makedirs(d)
with io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)
for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    shutil.copy2(os.path.join(SRC, rel), os.path.join(DST, rel))

print()
tot = 0
for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    with io.open(os.path.join(DST, rel), 'rb') as f:
        raw = f.read()
    tot += len(raw)
    print('  %-34s %8d B  md5 %s  CRLF %d' % (rel, len(raw), hashlib.md5(raw).hexdigest()[:12], raw.count(b'\r\n')))
print('  4-file total %d B  (limit 389000, margin %d)' % (tot, 389000 - tot))

# --- 自校验 ---
def hunks(x, y):
    return [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in
            difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes() if t != 'equal']

v = rd(os.path.join(DST, 'op_kernel', 'radius.cpp'))
h_c = hunks(v, c)
h_a = hunks(v, a)
print('\nself-check: v2276 vs v2266 -> %d hunk(s) (expect 9 = D3GM)' % len(h_c))
print('self-check: v2276 vs v2263 -> %d hunk(s) (expect 10 = v2265 drift)' % len(h_a))
for t, i1, i2, j1, j2 in h_c:
    print('   vs v2266 %-8s v2276[%d:%d] (-%d +%d)' % (t, i1 + 1, i2, i2 - i1, j2 - j1))
print('   vs v2263: %d hunks = 10 个 v2265 独有特性 + 1 个 c2 revert' % len(h_a))
for t, i1, i2, j1, j2 in h_a:
    print('      %-8s v2276[%d:%d] (-%d +%d)' % (t, i1 + 1, i2, i2 - i1, j2 - j1))
# 9 个 D3GM + 11 个（10 drift + 1 revert）
assert len(h_c) == 9 and len(h_a) == 11
assert all('segA' in v[k] or 'gate322' in v[k] for k in range(2308, 2310)), 'revert lines missing'
print('OK')
