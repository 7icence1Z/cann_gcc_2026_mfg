# -*- coding: utf-8 -*-
# v847-gridpair 生成器：v810 整目录复制 + 只把 RadiusGridScan 的函数体换成 v784 的那一份
#   （v784 与 v810 的 RadiusGridScan 全函数唯一差异 = qrow/qi 外提 + 成对取出，见 build/c6_deep/DIFF_gridscan.txt）
# 只写新包；v810 只读。
import hashlib, shutil, sys
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v810-rowdma2-nof2'
REF = ROOT / 'ops/radius/v784-utable32'
DST = ROOT / 'ops/radius/v847-gridpair'
ST = '__aicore__ inline bool RadiusGridScan'

if DST.exists():
    sys.exit('DST already exists: %s' % DST)

def read(p):
    return p.read_bytes().decode('utf-8')

def grab(t, start):
    i = t.index(start)
    j = t.index('{', i)
    d = 0
    for k in range(j, len(t)):
        if t[k] == '{':
            d += 1
        elif t[k] == '}':
            d -= 1
            if d == 0:
                return i, k + 2
    raise SystemExit('unbalanced braces')

# ---- 1. 整目录复制 ----
shutil.copytree(SRC, DST)
src_md5 = hashlib.md5(read(SRC / 'op_kernel/radius.cpp').encode()).hexdigest()
print('v810 kernel md5 =', src_md5)

# ---- 2. 换函数 ----
kp = DST / 'op_kernel/radius.cpp'
t810 = read(SRC / 'op_kernel/radius.cpp')
t784 = read(REF / 'op_kernel/radius.cpp')
a0, a1 = grab(t810, ST)
b0, b1 = grab(t784, ST)
fn810 = t810[a0:a1]
fn784 = t784[b0:b1]
print('grid fn len  v810=%d v784=%d' % (len(fn810), len(fn784)))

new = t810[:a0] + fn784 + t810[a1:]
# 断言：函数外逐字节未动
assert new[:a0] == t810[:a0] and new[a0 + len(fn784):] == t810[a1:], 'outside-function bytes changed'
# 断言：函数内就是 v784 那一份
assert new[a0:a0 + len(fn784)] == fn784
# 断言：单一插入点 —— qrow/pairread 计数
assert new.count('qrow') == fn784.count('qrow') and new.count('qrow') > 0
assert new.count('int64_t pr') == 2, new.count('int64_t pr')
assert new.count('sel2.GetValue') == 2, new.count('sel2.GetValue')
assert b'\r\n' not in new.encode('utf-8'), 'CRLF leaked'
kp.write_bytes(new.encode('utf-8'))
t_new = read(kp)
print('v847 kernel bytes =', len(t_new.encode('utf-8')))
print('v847 kernel md5   =', hashlib.md5(t_new.encode('utf-8')).hexdigest())
print('qrow =', t_new.count('qrow'), ' paired-read sites =', t_new.count('int64_t pr'))
# 语义等价点自检：sel2 视图 + 8 B 对齐前提（oTT 每个桶 64 元素对齐）
for pat in ['auto sel2 = sel.ReinterpretCast<int64_t>();',
            'if (g != qi) { RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq; }',
            'RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);']:
    print(('OK   ' if pat in t_new else 'MISS '), pat[:60])
# 其余三个文件必须与 v810 逐字节相同
for rel in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    p = DST / rel
    same = p.read_bytes() == (SRC / rel).read_bytes()
    print(('SAME ' if same else 'DIFF '), rel, p.stat().st_size)
print('DONE', DST)
