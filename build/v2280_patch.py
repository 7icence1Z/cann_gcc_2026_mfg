# -*- coding: utf-8 -*-
"""v2280-us4-c3-combo：v2276 整目录复制 + 只改 `postS` 一行（仅对 c3 关）。"""
import hashlib
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2276-us4-d3gm-c2rev')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2280-us4-c3-combo')
KER = os.path.join(DST, 'op_kernel', 'radius.cpp')

NEW = ('const bool postS = spOK && (!useHalo) && '
       '(((DD) == 3 && qn <= 16u) || ((DD) == 2 && (!FP16) && qn <= 8u));')


def main():
    if os.path.isdir(DST):
        print('目标已存在，退出'); return 1
    shutil.copytree(SRC, DST)
    raw = open(KER, 'rb').read()
    assert b'\r\n' not in raw
    lines = raw.decode('utf-8').split('\n')
    idx = [i for i, l in enumerate(lines) if 'const bool postS' in l]
    print('postS 行号', [i + 1 for i in idx])
    assert len(idx) == 1, idx
    i = idx[0]
    print('原文 |%s|' % lines[i])
    indent = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
    lines[i] = indent + '// [v2280] 仅对 c3（DD==2 && FP16）关掉 `postS`：c5 保留（qn<=16）、c4 保留（qn<=8）\n' \
                + indent + NEW
    out = '\n'.join(lines).encode('utf-8')
    assert b'\r\n' not in out
    open(KER, 'wb').write(out)
    print('新文 |%s|' % lines[i + 1])
    print('字节 %d  md5 %s  行 %d' % (len(out), hashlib.md5(out).hexdigest(), out.count(b'\n')))
    tot = 0
    for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
                'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        b = open(os.path.join(DST, rel.replace('/', os.sep)), 'rb').read()
        tot += len(b)
        print('  %-32s %8d B CRLF=%d md5=%s' % (rel, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest()))
    print('4 文件合计 %d B / 389000 (余量 %d)' % (tot, 389000 - tot))
    print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
