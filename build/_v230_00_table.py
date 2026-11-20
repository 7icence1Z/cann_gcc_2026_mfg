# -*- coding: utf-8 -*-
"""[v230] 汇总：8 文件 md5/字节/行数/CR 数 + 与 v218 的逐字节对照 + 最小 diff + numstat。"""
import hashlib
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = 'ops/radius/v218-wrapscan'
B = 'ops/radius/v230-wrapexcl'
FILES = ['CMakeLists.txt', 'NOTES.md', 'README.md',
         'op_host/CMakeLists.txt', 'op_host/radius.cpp',
         'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
LOG = os.path.join(ROOT, 'build', '_v230_table.log')
OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def info(p):
    d = open(p, 'rb').read()
    return (hashlib.md5(d).hexdigest().upper(), len(d), d.count(b'\n'),
            d.count(b'\r'), d.count(b'\r\n'))


def main():
    say('=' * 108)
    say('v230-wrapexcl 8 文件清单（v218 → v230）')
    say('=' * 108)
    say('%-32s %-34s %-34s %s' % ('file', 'v218 md5 / B / L', 'v230 md5 / B / L', 'same'))
    same_cnt = 0
    for f in FILES:
        a = info(os.path.join(ROOT, A, f))
        b = info(os.path.join(ROOT, B, f))
        same = (a[0] == b[0] and a[1] == b[1])
        same_cnt += 1 if same else 0
        say('%-32s %-34s %-34s %s' % (
            f, '%s %d %d' % (a[0][:8] + '…', a[1], a[2]),
            '%s %d %d' % (b[0][:8] + '…', b[1], b[2]),
            'YES' if same else 'NO(改动)'))
        say('%-32s   CR=%d  CRLF=%d      CR=%d  CRLF=%d'
            % ('', a[3], a[4], b[3], b[4]))
    say('')
    say('逐字节相同 = %d / %d' % (same_cnt, len(FILES)))
    kb = os.path.join(ROOT, B, 'op_kernel/radius.cpp')
    md5, size, lines, cr, crlf = info(kb)
    say('kernel: md5=%s  %d B  %d 行  CR=%d  CRLF=%d' % (md5, size, lines, cr, crlf))
    say('')

    say('=' * 108)
    say('最小 diff（git --no-pager diff --no-index --unified=0  v218/op_kernel/radius.cpp  v230/op_kernel/radius.cpp）')
    say('=' * 108)
    fa = os.path.join(A, 'op_kernel/radius.cpp')
    fb = os.path.join(B, 'op_kernel/radius.cpp')
    p = subprocess.run(['git', '--no-pager', 'diff', '--no-index', '--unified=0',
                        fa, fb], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    txt = (p.stdout or '')
    with io.open(os.path.join(ROOT, 'build/_v230_diff_u0.txt'), 'w',
                 encoding='utf-8', newline='\n') as fh:
        fh.write(txt)
    say(txt.strip())
    say('')
    p2 = subprocess.run(['git', '--no-pager', 'diff', '--no-index', '--numstat',
                         fa, fb], cwd=ROOT, capture_output=True, text=True,
                        encoding='utf-8', errors='replace')
    say('--numstat:')
    say((p2.stdout or '').strip())
    add = sum(1 for ln in txt.split('\n') if ln.startswith('+') and not ln.startswith('+++'))
    rem = sum(1 for ln in txt.split('\n') if ln.startswith('-') and not ln.startswith('---'))
    say('合计: +%d / -%d' % (add, rem))
    say('')
    say('=' * 108)
    say('ref 仪器版本')
    say('=' * 108)
    ref = info('tools/radius_ref.py')
    say('tools/radius_ref.py md5=%s  %d B  %d 行' % (ref[0], ref[1], ref[2]))
    say('tools/ref_api.py      md5=%s' % info('tools/ref_api.py')[0])
    host = info('tools/radius_hostsim.py')
    say('tools/radius_hostsim.py md5=%s' % host[0])

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    data = open(LOG, 'rb').read()
    assert b'\r' not in data
    print('[log] build/_v230_table.log')
    return 0


if __name__ == '__main__':
    sys.exit(main())
