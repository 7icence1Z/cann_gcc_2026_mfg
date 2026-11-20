# -*- coding: utf-8 -*-
"""v225-wraplt 第 1 步：从 v218-wrapscan **逐字节**复制 8 个上传文件，记录 md5。

不做任何改写（包括 op_host/CMakeLists.txt 里既有的 24 处 CRLF —— 必须与 v218 逐字节相同）。
产出：build/_v225_01_copy.log（LF-only）。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v225-wraplt')
LOG = os.path.join(ROOT, 'build', '_v225_01_copy.log')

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
OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def main():
    say('== v225-wraplt / 01 copy（v218-wrapscan -> v225-wraplt，8 文件逐字节）==')
    say('src = %s' % os.path.relpath(SRC, ROOT))
    say('dst = %s' % os.path.relpath(DST, ROOT))
    say('')
    say('%-34s %-12s %8s  %s' % ('file', 'md5(v218)', 'bytes', 'md5(v225)'))
    rows = []
    for rel in FILES:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
        ms, md = md5(s), md5(d)
        sz = os.path.getsize(d)
        rows.append((rel, ms, sz, md))
        say('%-34s %-12s %8d  %s%s'
            % (rel, ms.upper(), sz, md.upper(), '' if ms == md else '  !! 不一致'))
        assert ms == md, rel
    say('')
    # 逐字节复核（不是只信 md5）
    for rel, ms, sz, md in rows:
        a = open(os.path.join(SRC, rel), 'rb').read()
        b = open(os.path.join(DST, rel), 'rb').read()
        assert a == b, rel
    say('逐字节复核：8/8 相同（binary compare）')
    say('缺失检查：%s' % (sorted(os.listdir(DST))))
    say('')
    say('RESULT: COPY OK')
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(OUT) + '\n')
    print('\n[log] %s' % os.path.relpath(LOG, ROOT))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
