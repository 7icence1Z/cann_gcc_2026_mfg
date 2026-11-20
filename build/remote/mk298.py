# -*- coding: utf-8 -*-
"""建 v298-ptrxspace：从 v296-ptrxtail 复制，只改 probe 的值表达式与 pytrue 参数。"""
import io, os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
src = r'ops/radius/v296-ptrxtail'
dst = r'ops/radius/v298-ptrxspace'

if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(src, dst)

for root, dirs, files in os.walk(dst):
    for f in files:
        p = os.path.join(root, f)
        b = open(p, 'rb').read()
        nb = b.replace(b'\r\n', b'\n')
        if nb != b:
            open(p, 'wb').write(nb)
            print('CRLF fixed', p)


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


for f in ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_host/radius.cpp',
          'op_kernel/tiling_key_radius.h']:
    fp = os.path.join(dst, f)
    print(f, os.path.getsize(fp), md5(fp))
