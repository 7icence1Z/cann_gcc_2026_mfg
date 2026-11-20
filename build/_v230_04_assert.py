# -*- coding: utf-8 -*-
"""[v230] 体检：包内文件 + 本轮生成的 build/_v230_* 一律 LF-only、无控制符。"""
import glob
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v230-wrapexcl')
BAD = []
OK = []


def check(path, allow_crlf=False):
    d = open(path, 'rb').read()
    rel = os.path.relpath(path, ROOT)
    crlf = d.count(b'\r\n')
    cr = d.count(b'\r') - crlf
    ctrl = sorted({c for c in d if c < 0x20 and c not in (0x0a, 0x09)})
    if allow_crlf and crlf and ctrl == [0x0d]:
        ctrl = []          # 底座自带的 CRLF（op_host/CMakeLists.txt），不改
    hi = d.count(b'\x00')
    bad = []
    if not allow_crlf and crlf:
        bad.append('CRLF=%d' % crlf)
    if cr:
        bad.append('bare_CR=%d' % cr)
    if ctrl:
        bad.append('ctrl=%s' % [hex(c) for c in ctrl])
    if hi:
        bad.append('NUL=%d' % hi)
    try:
        d.decode('utf-8')
    except UnicodeDecodeError as e:
        bad.append('not-utf8(%s)' % e)
    md5 = hashlib.md5(d).hexdigest().upper()
    if bad:
        BAD.append('%s: %s' % (rel, ', '.join(bad)))
    else:
        OK.append((rel, len(d), md5))
    return rel, len(d), md5, bad


def main():
    files = sorted(glob.glob(os.path.join(PKG, '**', '*'), recursive=True))
    files = [f for f in files if os.path.isfile(f)]
    print('=' * 94)
    print('包内文件 %d 个' % len(files))
    print('=' * 94)
    for f in files:
        rel, n, md5, bad = check(f, allow_crlf=f.endswith('op_host/CMakeLists.txt')
                                 or rel_is_host_cmake(f))
        print('%-46s %7d  %s  %s' % (rel, n, md5, 'OK' if not bad else '!! ' + ','.join(bad)))
    print('')
    print('=' * 94)
    print('本轮生成的 build/_v230_* 与日志')
    print('=' * 94)
    gen = sorted(glob.glob(os.path.join(ROOT, 'build', '_v230_*')))
    gen = [g for g in gen if os.path.isfile(g)]
    for g in gen:
        rel, n, md5, bad = check(g)
        print('%-46s %7d  %s  %s' % (rel, n, md5, 'OK' if not bad else '!! ' + ','.join(bad)))
    print('')
    print('!' * 94)
    if BAD:
        print('不干净的文件 %d 个:' % len(BAD))
        for b in BAD:
            print('  ' + b)
    else:
        print('全部干净：无 CRLF / 无裸 CR / 无 0x00-0x1F 其它控制符 / 均合法 UTF-8')
    print('!' * 94)
    return 0 if not BAD else 1


def rel_is_host_cmake(p):
    return p.replace('\\', '/').endswith('v230-wrapexcl/op_host/CMakeLists.txt')


if __name__ == '__main__':
    sys.exit(main())
