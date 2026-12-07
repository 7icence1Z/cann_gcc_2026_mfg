# -*- coding: utf-8 -*-
# c3w 审计 step-1：v1231-idrow 的实体清单 + 与 v940-c2vec 的 diff 形状
import io, os, hashlib, difflib

W = 'ops/radius/v1231-idrow'
P = 'ops/radius/v940-c2vec'

def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest().upper()

def walk(root):
    out = []
    for dp, dn, fn in os.walk(root):
        for f in sorted(fn):
            full = os.path.join(dp, f)
            out.append((os.path.relpath(full, root).replace('\\', '/'), os.path.getsize(full)))
    return sorted(out)

print('=== v1231-idrow 文件清单 ===')
for r, s in walk(W):
    print('%9d  %-46s %s' % (s, r, md5(os.path.join(W, r))))

print('\n=== 基线 v940-c2vec 同路径对照 ===')
base = dict(walk(P))
for r, s in walk(W):
    if r in base:
        print('%-46s v1231=%9d  v940=%9d  delta=%+d  same=%s' %
              (r, s, base[r], s - base[r], md5(os.path.join(W, r)) == md5(os.path.join(P, r))))
    else:
        print('%-46s v1231=%9d  [v940 无此文件]' % (r, s))

# ---- diff 形状 ----
a = io.open(os.path.join(P, 'op_kernel/radius.cpp'), encoding='utf-8').read().split('\n')
b = io.open(os.path.join(W, 'op_kernel/radius.cpp'), encoding='utf-8').read().split('\n')
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
ins = rep = dele = 0
ins_l = rep_l = dele_l = 0
hunks = []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    if tag == 'insert':
        ins += 1; ins_l += j2 - j1
    elif tag == 'delete':
        dele += 1; dele_l += i2 - i1
    else:
        rep += 1; rep_l += (i2 - i1)
    hunks.append((tag, i1 + 1, i2, j1 + 1, j2, i2 - i1, j2 - j1))
print('\n=== radius.cpp diff (v940 -> v1231) ===')
print('v940 行数 %d / v1231 行数 %d  (delta %+d)' % (len(a), len(b), len(b) - len(a)))
print('insert %d 处 / %d 行 ; replace %d 处 / %d 行(旧侧) ; delete %d 处 / %d 行' %
      (ins, ins_l, rep, rep_l, dele, dele_l))
print('净行变化 = %+d' % (ins_l + (sum(h[6] - h[5] for h in hunks if h[0] == 'replace')) - dele_l))
print('\n-- 每个 hunk（tag, v940 行区间, v1231 行区间, 旧行数, 新行数）--')
for h in hunks:
    print('%-8s v940 %5d-%-5d v1231 %5d-%-5d  old=%3d new=%3d' % h)

# ---- rowOK 关键行 ----
print('\n=== rowOK / 整行写 相关行 ===')
for name in ['v940-c2vec', 'v1231-idrow']:
    p = 'ops/radius/%s/op_kernel/radius.cpp' % name
    t = io.open(p, encoding='utf-8').read().split('\n')
    print('-- %s --' % name)
    for i, l in enumerate(t):
        if 'rowOK' in l:
            print('%5d| %s' % (i + 1, l.strip()[:150]))
