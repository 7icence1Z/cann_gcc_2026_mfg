# -*- coding: utf-8 -*-
"""证据：v221-wrapsorted 相对 v218-wrapscan，除 op_kernel/radius.cpp 外 7 个文件逐字节相同。

用法: python build/_v221_bytecheck.py
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
B = os.path.join(ROOT, 'ops', 'radius', 'v221-wrapsorted')
SEVEN = [
    'CMakeLists.txt',
    'README.md',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]
KERNEL = 'op_kernel/radius.cpp'


def blob(p):
    return open(p, 'rb').read()


def main():
    bad = 0
    print('%-36s %-34s %-34s %s' % ('file', 'v218 md5', 'v221 md5', 'byte-identical'))
    for rel in SEVEN:
        a, b = blob(os.path.join(A, rel)), blob(os.path.join(B, rel))
        ha, hb = hashlib.md5(a).hexdigest(), hashlib.md5(b).hexdigest()
        same = (a == b)
        bad += 0 if same else 1
        print('%-36s %-34s %-34s %s  (%d B)' % (rel, ha, hb, 'SAME' if same else 'DIFF', len(a)))
    a, b = blob(os.path.join(A, KERNEL)), blob(os.path.join(B, KERNEL))
    print('%-36s %-34s %-34s %s  (%d B -> %d B)'
          % (KERNEL, hashlib.md5(a).hexdigest(), hashlib.md5(b).hexdigest(),
             'SAME' if a == b else 'DIFF (预期)', len(a), len(b)))
    print('\n7 文件逐字节相同: %d/7' % (7 - bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
