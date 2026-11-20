# -*- coding: utf-8 -*-
"""从 v328-vecgate-fp16 复制出 v333-secgate，并输出 8 文件 md5 对照表。

只读源包、只写目标包（ops/radius/v333-secgate/）。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16')
DST = os.path.join(ROOT, 'ops', 'radius', 'v333-secgate')

FILES = [
    'CMakeLists.txt', 'README.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]
# 本包**允许**改的两个文件（其余 6 个必须与 v328 逐字节相同）
MUTABLE = {'op_kernel/radius.cpp', 'NOTES.md'}


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest().upper()


def main():
    if not os.path.isdir(SRC):
        print('ERR 源包不存在: %s' % SRC)
        return 1
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    os.makedirs(DST)
    # 只复制 8 上传文件 + NOTES.md（不复制源包的其它研究产物）
    for rel in FILES + ['NOTES.md']:
        s = os.path.join(SRC, rel.replace('/', os.sep))
        d = os.path.join(DST, rel.replace('/', os.sep))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if os.path.isfile(s):
            shutil.copyfile(s, d)
        else:
            print('WARN 源包缺 %s' % rel)
    print('== 复制完成: %s' % DST)
    print('')
    print('| 文件 | 字节 | v328 md5 | v333 md5 | 相同 |')
    print('|---|---|---|---|---|')
    bad = 0
    for rel in FILES:
        s = os.path.join(SRC, rel.replace('/', os.sep))
        d = os.path.join(DST, rel.replace('/', os.sep))
        ms, md = md5(s), md5(d)
        same = (ms == md)
        if not same and rel not in MUTABLE:
            bad += 1
        print('| `%s` | %d | %s | %s | %s |'
              % (rel, os.path.getsize(d), ms, md, 'YES' if same else '**NO(改)**'))
    print('')
    total = sum(os.path.getsize(os.path.join(DST, f.replace('/', os.sep))) for f in FILES)
    print('8 文件合计 %d B (= %.1f KB)' % (total, total / 1024.0))
    print('不允许改却改了的文件数: %d' % bad)
    return 0 if bad == 0 else 2


if __name__ == '__main__':
    sys.exit(main())
