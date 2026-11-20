# -*- coding: utf-8 -*-
"""[v228] 从 ops/radius/v218-wrapscan 逐字节复制**上传集 8 个文件**到 ops/radius/v228-ycand。

    * 只新建 ops/radius/v228-ycand/；不改任何已有包（复制 = 只读源 + 新建目标）；
    * NOTES.md 不复制（新写，见 build/_v228_08_notes.py）；
    * 复制后逐文件断言 md5 / 字节数相同，并把 md5 表写进 build/_v228_01_copy.log。

    用法：python build/_v228_01_copy.py
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v228-ycand')
LOG = os.path.join(ROOT, 'build', '_v228_01_copy.log')

# pre_submit.py 的 UPLOAD_8（上传集 = 8 个文件；NOTES.md 不在上传集里，另写）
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
        return hashlib.md5(fh.read()).hexdigest()


def main():
    assert not os.path.exists(DST), '目标目录已存在，拒绝覆盖: %s' % DST
    rows = []
    for rel in FILES:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        assert os.path.isfile(s), s
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
        ms, md = md5(s), md5(d)
        ns, nd = os.path.getsize(s), os.path.getsize(d)
        assert ms == md and ns == nd, rel
        rows.append((rel, ms, ns, md, nd))
    lines = ['rel\tmd5_v218\tbytes_v218\tmd5_v228\tbytes_v228\tsame']
    for rel, ms, ns, md, nd in rows:
        lines.append('%s\t%s\t%d\t%s\t%d\t%s' % (rel, ms, ns, md, nd, ms == md))
    text = '\n'.join(lines) + '\n'
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    print(text, end='')
    print('WROTE', LOG)


if __name__ == '__main__':
    main()
