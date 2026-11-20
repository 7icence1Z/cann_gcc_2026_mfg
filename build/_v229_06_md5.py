# -*- coding: utf-8 -*-
"""[v229] 字节体检：8 文件 md5 表（v218 vs v229）+ 行数 + CRLF/控制字符 + 包内 diff 汇总。

用法：python build/_v229_06_md5.py     （写 build/_v229_06_md5.log，LF-only）
"""
import hashlib
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'build', '_v229_06_md5.log')
A = 'ops/radius/v218-wrapscan'
B = 'ops/radius/v229-pystart'
FILES = [
    'CMakeLists.txt',
    'README.md',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
    'NOTES.md',
]

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(p):
    with open(p, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


def body(p):
    with open(p, 'rb') as fh:
        return fh.read()


def main():
    say('# v229-pystart 字节体检（8 上传文件 + NOTES.md）')
    say('ref  tools/radius_ref.py md5 = %s' % md5(os.path.join(ROOT, 'tools/radius_ref.py')).lower())
    say('')
    say('%-34s %8s  %-32s %8s  %-32s %s'
        % ('file', 'bytes', 'v218 md5', 'bytes', 'v229 md5', 'same'))
    say('-' * 118)
    all_ok = True
    for f in FILES:
        pa, pb = os.path.join(ROOT, A, f), os.path.join(ROOT, B, f)
        ba, bb = body(pa), body(pb)
        same = 'IDENTICAL' if ba == bb else 'differs'
        say('%-34s %8d  %-32s %8d  %-32s %s'
            % (f, len(ba), md5(pa), len(bb), md5(pb), same))
        if f != 'NOTES.md' and f != 'op_kernel/radius.cpp' and ba != bb:
            all_ok = False
    say('')
    say('7 个非 kernel 上传文件逐字节相同 = %s' % all_ok)
    kb = body(os.path.join(ROOT, B, 'op_kernel/radius.cpp'))
    say('v229 kernel: %d B, %d 行, LF=%d, CR=%d'
        % (len(kb), kb.count(b'\n'), kb.count(b'\n'), kb.count(b'\r')))
    ctrl = [c for c in kb if c < 0x20 and c not in (0x0a, 0x09)]
    say('v229 kernel 控制字符（除 \\n \\t）= %r' % (ctrl[:8],))
    nb = body(os.path.join(ROOT, B, 'NOTES.md'))
    say('v229 NOTES.md: %d B, %d 行, CR=%d' % (len(nb), nb.count(b'\n'), nb.count(b'\r')))
    say('')
    say('== 包内 diff --numstat（v218 -> v229，整目录）==')
    p = subprocess.run(['git', '--no-pager', 'diff', '--no-index', '--numstat', A, B],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                       errors='replace')
    for ln in (p.stdout or '').splitlines():
        say('  ' + ln)
    say('')
    say('== kernel diff --stat ==')
    p = subprocess.run(['git', '--no-pager', 'diff', '--no-index', '--stat',
                        os.path.join(A, 'op_kernel/radius.cpp'),
                        os.path.join(B, 'op_kernel/radius.cpp')],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                       errors='replace')
    for ln in (p.stdout or '').splitlines():
        say('  ' + ln)
    say('')
    ok = all_ok and b'\r' not in kb and not ctrl
    say('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    data = open(LOG, 'rb').read()
    assert b'\r' not in data
    print('WROTE', LOG)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
