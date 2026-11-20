# -*- coding: utf-8 -*-
"""采集 REPORT 需要的原始读数：逐文件 size/md5/mtime、git numstat、CRLF、workspace、上传集合计。

只读，不改任何文件。所有读法都显式 newline=''/二进制，避免 Windows 换行翻译。
"""
import hashlib
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v202-faithful')
NEW = os.path.join(ROOT, 'ops', 'radius', 'v202-localj')

FILES = [
    'CMakeLists.txt', 'README.md', 'NOTES.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]
UPLOAD_8 = [
    'CMakeLists.txt', 'README.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]


def md5(p):
    with open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def ctrl_bad(p):
    """任何 <0x20 且不是 \\n/\\t 的字节（含 ` 被吃掉后留下的 \\x0b/\\x08）"""
    data = open(p, 'rb').read()
    return sorted({b for b in data if b < 0x20 and b not in (0x0A, 0x09)})


def main():
    print('== 逐文件 size / md5 / mtime（base = v202-faithful，new = v202-localj）==')
    print('  %-32s %8s %8s %-34s %-34s %s' % ('file', 'base B', 'new B', 'base md5', 'new md5', 'same?'))
    same_all = True
    for f in FILES:
        bp, np_ = os.path.join(BASE, f), os.path.join(NEW, f)
        bs, ns = os.path.getsize(bp), os.path.getsize(np_)
        bm, nm = md5(bp), md5(np_)
        same = (bm == nm and bs == ns)
        if not same:
            same_all = False
        print('  %-32s %8d %8d %-34s %-34s %s' % (f, bs, ns, bm, nm, 'YES' if same else 'NO'))
    print('  全部 9 个文件逐字节相同: %s' % ('YES' if same_all else 'NO（仅 op_kernel/radius.cpp 应不同）'))
    print('  base meta: NOTES.md mtime = %s  size = %d'
          % (time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(os.path.join(BASE, 'NOTES.md')))),
             os.path.getsize(os.path.join(BASE, 'NOTES.md'))))
    print('  base meta: op_kernel/radius.cpp mtime = %s  size = %d  md5 = %s'
          % (time.strftime('%Y-%m-%d %H:%M:%S',
                           time.localtime(os.path.getmtime(os.path.join(BASE, 'op_kernel/radius.cpp')))),
             os.path.getsize(os.path.join(BASE, 'op_kernel/radius.cpp')),
             md5(os.path.join(BASE, 'op_kernel/radius.cpp'))))

    print('\n== CRLF / 控制字符 ==')
    for f in FILES:
        p = os.path.join(NEW, f)
        data = open(p, 'rb').read()
        print('  %-32s CRLF=%3d  LF=%4d  控制字符(非\\n\\t)=%s'
              % (f, data.count(b'\r\n'), data.count(b'\n'), ctrl_bad(p) or 'none'))

    print('\n== 上传 8 文件合计 ==')
    tot = sum(os.path.getsize(os.path.join(NEW, f)) for f in UPLOAD_8)
    print('  %d B' % tot)
    # 平台真正上传的 4 个逻辑文件
    quad = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    q4 = sum(os.path.getsize(os.path.join(NEW, f)) for f in quad)
    print('  其中 4 个逻辑上传文件: %d B' % q4)
    for f in quad:
        print('    %-32s %6d B  CRLF=%d' % (f, os.path.getsize(os.path.join(NEW, f)),
                                           open(os.path.join(NEW, f), 'rb').read().count(b'\r\n')))

    print('\n== workspace ==')
    for f in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/radius.cpp'):
        p = os.path.join(NEW, f)
        txt = open(p, encoding='utf-8', errors='replace').read()
        hits = [ln.strip() for ln in txt.split('\n') if 'Workspace' in ln or 'workspace' in ln]
        print('  %-32s %s' % (f, hits or '（无 workspace 相关行）'))

    print('\n== git diff --no-index --numstat (base -> new) ==')
    r = subprocess.run(['git', 'diff', '--no-index', '--numstat', BASE, NEW],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=ROOT)
    print(r.stdout.strip() or '(empty)')
    print('\n== git diff --no-index --stat ==')
    r2 = subprocess.run(['git', 'diff', '--no-index', '--stat', BASE, NEW],
                        capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=ROOT)
    print(r2.stdout.strip() or '(empty)')
    print('\n== git diff --no-index (unified, op_kernel/radius.cpp only) ==')
    r3 = subprocess.run(['git', 'diff', '--no-index', '--unified=2',
                         os.path.join(BASE, 'op_kernel/radius.cpp'),
                         os.path.join(NEW, 'op_kernel/radius.cpp')],
                        capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=ROOT)
    body = r3.stdout
    # 去掉绝对路径前缀，便于贴进报告
    body = body.replace(BASE.replace('\\', '/'), 'a').replace(NEW.replace('\\', '/'), 'b')
    body = body.replace(BASE, 'a').replace(NEW, 'b')
    print(body.strip())
    return 0


if __name__ == '__main__':
    sys.exit(main())
