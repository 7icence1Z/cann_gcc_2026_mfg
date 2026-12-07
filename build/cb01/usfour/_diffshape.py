# -*- coding: utf-8 -*-
# usfour: 只读统计「各候选包 vs v940」的补丁形态（insert/replace/delete 的行区间）
# 不写任何 ops/ 下的文件；只打印。
import sys, os, difflib

BASE = os.path.join('ops', 'radius', 'v940-c2vec', 'op_kernel', 'radius.cpp')
PKS = sys.argv[1:] or ['v1370-us4qt', 'v1460-gmask', 'v1400-qyplane', 'v1231-idrow',
                       'v1480-stack1', 'v1482-stack1-idrow-hoist', 'v1450-rowseg',
                       'v1440-lchain', 'v1445-hoist', 'v1491-pipe1']


def rd(p):
    with open(p, 'rb') as f:
        b = f.read()
    assert b.count(b'\r\n') == 0, (p, b.count(b'\r\n'))
    return b.decode('utf-8').split('\n')


base = rd(BASE)
print('BASE %s  lines=%d  bytes=%d' % (BASE, len(base), os.path.getsize(BASE)))
for pk in PKS:
    p = os.path.join('ops', 'radius', pk, 'op_kernel', 'radius.cpp')
    if not os.path.exists(p):
        print('\n== %s : MISSING' % pk)
        continue
    cur = rd(p)
    sm = difflib.SequenceMatcher(None, base, cur, autojunk=False)
    ins = rep = dele = 0
    hunks = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        n = max(i2 - i1, j2 - j1)
        if i1 == i2:
            ins += n
        elif j1 == j2:
            dele += n
        else:
            rep += n
        hunks.append((tag, i1 + 1, i2, j1 + 1, j2, j2 - j1 - (i2 - i1)))
    print('\n== %s  lines=%d bytes=%d  ins=%d rep=%d del=%d hunks=%d'
          % (pk, len(cur), os.path.getsize(p), ins, rep, dele, len(hunks)))
    for tag, a1, a2, b1, b2, dl in hunks:
        print('   %-7s base L%d-%d -> new L%d-%d  (dl=%+d)' % (tag, a1, a2, b1, b2, dl))
