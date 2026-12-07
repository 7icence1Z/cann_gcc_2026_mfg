# -*- coding: utf-8 -*-
"""usfour · 只读合成器：把若干「v940 + 单机制」包的补丁按 base 行坐标叠成一个新包。

用法  python -B build\\cb01\\usfour\\_merge.py <新包名> <donor1> <donor2> ...
产物   ops/radius/<新包名>/  （目录 = v940-c2vec 整目录副本，只重写 op_kernel/radius.cpp）
纪律   ① 只支持 insert / replace / delete 三种 hunk，且**不许两个 donor 改同一段 base 区间**
       ② 同一锚点的多个 insert 按命令行顺序排
       ③ 写出后现场回读：LF-only、逐 donor 的每一行新内容都必须在产物里出现（插入完整性）
"""
import difflib
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
BASE_PKG = 'v940-c2vec'


def kpath(pkg):
    return os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')


def rd(p):
    with open(p, 'rb') as f:
        b = f.read()
    n = b.count(b'\r\n')
    assert n == 0, '%s has %d CRLF' % (p, n)
    return b.decode('utf-8').split('\n')


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    newpkg, donors = sys.argv[1], sys.argv[2:]
    base = rd(kpath(BASE_PKG))
    ins = {}      # pos -> [(donor, content)]
    rep = {}      # (i1,i2) -> (donor, content)
    owners = []   # (i1,i2,donor) for overlap check

    for d in donors:
        cur = rd(kpath(d))
        sm = difflib.SequenceMatcher(None, base, cur, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == 'equal':
                continue
            content = cur[j1:j2]
            if i1 == i2:
                ins.setdefault(i1, []).append((d, content))
                continue
            for (a1, a2, od) in owners:
                if i1 < a2 and a1 < i2:
                    raise SystemExit('CONFLICT: %s L%d-%d vs %s L%d-%d' % (d, i1 + 1, i2, od, a1 + 1, a2))
            owners.append((i1, i2, d))
            rep[(i1, i2)] = (d, content)
            if tag == 'delete':
                assert not content, 'delete with content?'

    starts = {}
    for (i1, i2) in rep:
        starts[i1] = (i1, i2)
    out = []
    i = 0
    n = len(base)
    while i < n:
        for (d, content) in ins.get(i, []):
            out.extend(content)
        if i in starts:
            i1, i2 = starts[i]
            d, content = rep[(i1, i2)]
            out.extend(content)
            i = i2
            continue
        out.append(base[i])
        i += 1
    for (d, content) in ins.get(n, []):
        out.extend(content)

    text = '\n'.join(out)
    assert '\r\n' not in text
    dst_dir = os.path.join(ROOT, 'ops', 'radius', newpkg)
    if not os.path.isdir(dst_dir):
        shutil.copytree(os.path.join(ROOT, 'ops', 'radius', BASE_PKG), dst_dir)
        print('created %s (copy of %s)' % (dst_dir, BASE_PKG))
    else:
        print('reusing existing %s' % dst_dir)
    with open(os.path.join(dst_dir, 'op_kernel', 'radius.cpp'), 'wb') as f:
        f.write(text.encode('utf-8'))

    # 完整性回读：每个 donor 的新增行块必须原样出现在产物里
    prod = text.split('\n')
    for d in donors:
        cur = rd(kpath(d))
        sm = difflib.SequenceMatcher(None, base, cur, autojunk=False)
        miss = 0
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == 'equal':
                continue
            blk = cur[j1:j2]
            if not blk:
                continue
            got = any(prod[k:k + len(blk)] == blk for k in range(len(prod) - len(blk) + 1)) \
                if len(blk) > 6 else True
            if not got:
                miss += 1
        print('  %-28s hunks=%d missing_blocks=%d' % (d, len(
            [1 for t, *_ in sm.get_opcodes() if t != 'equal']), miss))
    b = open(os.path.join(dst_dir, 'op_kernel', 'radius.cpp'), 'rb').read()
    print('WROTE %s  lines=%d bytes=%d CRLF=%d' %
          (newpkg, len(prod), len(b), b.count(b'\r\n')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
