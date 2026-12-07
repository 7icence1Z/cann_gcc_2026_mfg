# -*- coding: utf-8 -*-
"""v2285-c3-c6-combo 交付前体检（只读）：字节 / 行数 / md5 / CRLF / BOM / 禁词 / 4 文件合计 / host 继承性。"""
import hashlib
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2285-c3-c6-combo'
UP = ['op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
REF = {'v2278-c6-rowdirect': ('1f7dc1a88d490dcbb7f4cbbad4a6c066', 345247),
       'v2281-c3-runsort': ('870a8d346782a6a4d1d1835df361cdb6', 347445),
       'v2265-c5-postS-ign': ('94fe62d95b3e52ebaf3d16cc72872adb', 343185)}
BAD = [b'getenv', b'PRINTF', b'printf(', b'aclnn']


def info(path):
    raw = open(path, 'rb').read()
    md5 = hashlib.md5(raw).hexdigest()
    crlf = raw.count(b'\r\n')
    bom = raw.startswith(b'\xef\xbb\xbf')
    nl = raw.count(b'\n')
    hits = {w.decode(): raw.count(w) for w in BAD}
    return raw, md5, crlf, bom, nl, hits


def main():
    print('%-34s %9s %6s %6s %5s  %s' % ('file', 'bytes', 'lines', 'CRLF', 'BOM', 'md5'))
    tot, bad = 0, 0
    for rel in UP:
        p = os.path.join(ROOT, 'ops', 'radius', PKG, rel)
        raw, md5, crlf, bom, nl, hits = info(p)
        tot += len(raw)
        nz = {k: v for k, v in hits.items() if v}
        flag = ('CRLF!' if crlf else '') + (' BOM!' if bom else '') + (' 禁词!%s' % nz if nz else '')
        bad += 1 if flag else 0
        print('%-34s %9d %6d %6d %5d  %s  %s' % (rel, len(raw), nl, crlf, int(bom), md5, flag))
    print('-' * 100)
    print('4 文件合计 = %d B  (上限 389000, 余量 %d)   %s' % (tot, 389000 - tot, 'OK' if tot < 389000 else 'OVER!'))

    print('\n继承性核对（同名文件在三个血统包里逐字节相同？）')
    for rel in UP:
        mine = open(os.path.join(ROOT, 'ops', 'radius', PKG, rel), 'rb').read()
        res = []
        for other in REF:
            q = os.path.join(ROOT, 'ops', 'radius', other, rel)
            if not os.path.exists(q):
                res.append('%s:缺' % other)
                continue
            res.append('%s:%s' % (other.split('-')[0], '同' if open(q, 'rb').read() == mine else '异'))
        print('  %-30s %s' % (rel, '  '.join(res)))

    print('\n血统 kernel md5 复核')
    for other, (md5, size) in REF.items():
        p = os.path.join(ROOT, 'ops', 'radius', other, 'op_kernel', 'radius.cpp')
        got = hashlib.md5(open(p, 'rb').read()).hexdigest()
        print('  %-22s %s %s (%d B)' % (other, got, 'OK' if got == md5 else 'MISMATCH!', size))

    nt = os.path.join(ROOT, 'ops', 'radius', PKG, 'NOTES.md')
    raw = open(nt, 'rb').read()
    print('\nNOTES.md %d B / %d 行 / CRLF %d / BOM %d / 禁词 %s' % (
        len(raw), raw.count(b'\n'), raw.count(b'\r\n'), int(raw.startswith(b'\xef\xbb\xbf')),
        {w.decode(): raw.count(w) for w in BAD}))
    print('\nRESULT: %s' % ('OK' if (bad == 0 and tot < 389000) else 'PROBLEM'))


if __name__ == '__main__':
    main()
