# -*- coding: utf-8 -*-
"""建 v2414-c6spgate：唯一变量 = 打开 spOK 的小池闸（L4980）。

语义主张：在本内核里「池小就不值得压实」是错的 —— 另一条路不是"不排序"，
而是逐命中标量插入排序 O(nhx*kk)（父包 L5245-L5349）。唯一的真约束是容量 al64 <= nmax。
依据：父包 L4993-4994 记录 c3 犯过同一个病，药方是「优先走整池排序 + 逐查询 bulk 压实」。
"""
import io, os, shutil, hashlib, sys

BASE = r'ops\radius\v2335-us4-fma'
CAND = r'ops\radius\v2414-c6spgate'
KREL = r'op_kernel\radius.cpp'

if os.path.isdir(CAND):
    print('ERROR: 目标已存在 ->', CAND); sys.exit(1)

shutil.copytree(BASE, CAND)
print('copied %s -> %s' % (BASE, CAND))

P = os.path.join(CAND, KREL)
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t, '父包含 CR'

OLD = ('            bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && '
       '(al64 <= (int32_t)RadiusCsrUB<DD>::nmax));')
NEW = ('            // [v2414] 唯一变量：删掉小池闸 (qn >= 2) && (real >= 64)。\n'
       '            //   父包 L4993-4994 已记录：c3 因同一个闸把 62% 查询退回逐命中标量插入排序\n'
       '            //   （O(nhx*kk)，父包 L5245-L5349），药方是「优先走整池排序 + 逐查询 bulk 压实」。\n'
       '            //   c6 直测 spOK 计数 = 2/1047 格（c4 = 1047 作对照）⇒ 它几乎全程跑标量臂。\n'
       '            //   语义主张：小池不走压实臂省下的是一次固定压实开销，代价是逐命中标量排序；\n'
       '            //   在本内核里后者恒贵 ⇒ 唯一的真约束是容量 al64 <= nmax。\n'
       '            bool spOK = useHalo ? true : ((real > 0) && '
       '(al64 <= (int32_t)RadiusCsrUB<DD>::nmax));')

n = t.count(OLD)
print('anchor count =', n)
assert n == 1, 'anchor must appear exactly once'

t2 = t.replace(OLD, NEW)
assert '\r' not in t2 and '\ufffd' not in t2
assert not [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']

b = t2.encode('utf-8')
io.open(P, 'w', encoding='utf-8', newline='\n').write(t2)
print('kernel: %d -> %d B (+%d)  lines %d -> %d' % (
    len(t.encode('utf-8')), len(b), len(b) - len(t.encode('utf-8')),
    t.count('\n') + 1, t2.count('\n') + 1))
print('CRLF count =', t2.count('\r\n'))

# 四文件 md5 + 字节
print()
print('=== 四文件 ===')
for rel in ['op_kernel/radius.cpp', 'op_host/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    p = os.path.join(CAND, rel.replace('/', os.sep))
    d = io.open(p, 'rb').read()
    print('%-34s %8d B  %s' % (rel, len(d), hashlib.md5(d).hexdigest()))
