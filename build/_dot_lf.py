# -*- coding: utf-8 -*-
"""把两个 dot 包里的文本文件统一成 LF（core.autocrlf=true 会让 git apply 写 CRLF）。"""
import os

REPO = r'D:\cann_gcc_2026_mfg'
EXTS = ('.cpp', '.h', '.txt', '.md', '.py', '.sh', '.json')
NAMES = ('CMakeLists.txt',)
for pkg in ('v386-dotprefix', 'v387-dotguard'):
    root = os.path.join(REPO, 'ops', 'radius', pkg)
    n = 0
    for dp, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(dp, f)
            if not (f.endswith(EXTS) or f in NAMES):
                continue
            b = open(p, 'rb').read()
            lf = b.replace(b'\r\n', b'\n')
            if lf != b:
                open(p, 'wb').write(lf)
                n += 1
    print('%s: 规整 %d 个文件为 LF' % (pkg, n))
    k = os.path.join(root, 'op_kernel', 'radius.cpp')
    import hashlib
    b = open(k, 'rb').read()
    print('   kernel bytes=%d crlf=%d md5=%s' % (len(b), b.count(b'\r\n'),
                                                 hashlib.md5(b).hexdigest().upper()))
