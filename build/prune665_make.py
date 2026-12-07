# -*- coding: utf-8 -*-
"""prune665: 造 v665-vbar1 —— 删掉 RadiusGridScan 里**被后一道屏障完全覆盖**的
`PipeBarrier<PIPE_V>()`（v648 L1281，紧跟在 CompareScalar 之后）。

用法: python -B build\prune665_make.py
"""
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v648-finegate')
DST = os.path.join(ROOT, 'ops', 'radius', 'v665-vbar1')

MARK = 'int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);'


def main():
    src = os.path.join(BASE, 'op_kernel', 'radius.cpp')
    text = open(src, 'rb').read().decode('utf-8')
    if '\r\n' in text:
        sys.exit('baseline has CRLF?!')
    lines = text.split('\n')

    # 定位：MARK 的前 2 行必须是 CompareScalar，前 1 行必须是 PipeBarrier<PIPE_V>()
    hits = [i for i, l in enumerate(lines) if l.strip() == MARK]
    if len(hits) != 1:
        sys.exit('MARK occurrences = %d (expect 1)' % len(hits))
    k = hits[0]
    if lines[k - 1].strip() != 'PipeBarrier<PIPE_V>();':
        sys.exit('line before MARK is not the barrier: %r' % lines[k - 1])
    if 'CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);' not in lines[k - 2]:
        sys.exit('2 lines before MARK is not CompareScalar: %r' % lines[k - 2])
    print('deleting L%d: %r' % (k, lines[k - 1]))

    new = lines[:k - 1] + lines[k:]
    out = '\n'.join(new)
    open(os.path.join(ROOT, 'build', '_v665_new.cpp'), 'wb').write(out.encode('utf-8'))

    print('bytes %d -> %d (delta %d)' % (len(text.encode()), len(out.encode()),
                                         len(out.encode()) - len(text.encode())))
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(BASE, DST)
    with open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'wb') as f:
        f.write(out.encode('utf-8'))
    os.remove(os.path.join(DST, 'NOTES.md'))
    print('wrote', os.path.join(DST, 'op_kernel', 'radius.cpp'))


main()
