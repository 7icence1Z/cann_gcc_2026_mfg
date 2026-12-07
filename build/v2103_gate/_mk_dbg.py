# -*- coding: utf-8 -*-
"""临时诊断：把 `RadiusGlobalCSR` 每个 `return false` 前插一条 printf（只打 bid==0），
再生成一份把 KERNEL 指向 _dbg_kernel.cpp、OUTD 指向 _out_dbg 的驱动，
用来定位 c6 (n>=1024, k>=5) 到底被哪一道闸挡回去。"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v2103-c6-csr-k8plus'
SRC = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
DBG = os.path.join(HERE, '_dbg_kernel.cpp')
DRV_IN = os.path.join(HERE, '_run_child.py')
DRV_OUT = os.path.join(HERE, '_run_dbg.py')
OUTD = os.path.join(HERE, '_out_dbg')
os.makedirs(OUTD, exist_ok=True)

PR = 'if (a.bid == 0) { std::printf("BAIL L%d\\n"); std::fflush(stdout); }'

L = io.open(SRC, encoding='utf-8').read().split('\n')
out = []
hits = 0
for i, ln in enumerate(L):
    n1 = i + 1
    s = ln.strip()
    ind = ln[:len(ln) - len(ln.lstrip())]
    if 3708 <= n1 <= 3916 and 'return false;' in s:
        hits += 1
        if '{ return false; }' in s:                      # 单行式：插到花括号里
            head = s[:s.index('{ return false; }')].rstrip()
            out.append('%s%s { %s return false; }' % (ind, head, (PR % n1)))
            continue
        out.append('%s%s' % (ind, PR % n1))               # 独立 return：同缩进前插
    out.append(ln)
io.open(DBG, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))

t = io.open(DRV_IN, encoding='utf-8').read()
a1 = "KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')"
a2 = "OUTD = %r" % os.path.join(HERE, '_out_child')
assert a1 in t and a2 in t, (a1 in t, a2 in t)
t = t.replace(a1, "KERNEL = %r" % DBG, 1).replace(a2, "OUTD = %r" % OUTD, 1)
io.open(DRV_OUT, 'w', encoding='utf-8', newline='\n').write(t)
print('debug kernel: %s  (注入 %d 处)' % (DBG, hits))
print('debug driver: %s' % DRV_OUT)
for nm in ('_A.exe', '_B.exe'):
    p = os.path.join(OUTD, nm)
    if os.path.exists(p):
        os.remove(p)
