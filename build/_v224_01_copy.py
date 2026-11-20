# -*- coding: utf-8 -*-
"""[v224] 从 ops/radius/v218-wrapscan 复制 8 个文件到 ops/radius/v224-wrapequal，逐字节。

只新建 ops/radius/v224-wrapequal/（+ 本脚本与日志），不改任何已有包。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v224-wrapequal')

FILES = [
    'CMakeLists.txt',
    'README.md',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]


def md5(path):
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


def main():
    assert not os.path.exists(DST), '目标目录已存在，拒绝覆盖：%s' % DST
    rows = []
    for rel in FILES:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        assert os.path.isfile(s), s
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
        ms, md = md5(s), md5(d)
        nsrc, ndst = os.path.getsize(s), os.path.getsize(d)
        assert ms == md and nsrc == ndst, rel
        rows.append((rel, ms, nsrc, md, ndst))
    lines = ['rel\tmd5_v218\tbytes_v218\tmd5_v224\tbytes_v224\tsame']
    for rel, ms, n, md, nd in rows:
        lines.append('%s\t%s\t%d\t%s\t%d\t%s' % (rel, ms, n, md, nd, ms == md))
    text = '\n'.join(lines) + '\n'
    log = os.path.join(ROOT, 'build', '_v224_01_copy.log')
    with io.open(log, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    print(text, end='')
    print('WROTE', log)


if __name__ == '__main__':
    main()
