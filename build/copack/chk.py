# -*- coding: utf-8 -*-
"""v2587-copack 文本体检：字节/行数/md5/CRLF/裸CR/U+FFFD/控制字符/花括号平衡。
用法: python -X utf8 -B build/copack/chk.py [pkg]
"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2587-copack'
FILES = [
    'op_kernel/radius.cpp',
    'op_host/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]


def check(path):
    with open(path, 'rb') as f:
        raw = f.read()
    text = raw.decode('utf-8', errors='replace')
    crlf = raw.count(b'\r\n')
    cr = raw.count(b'\r') - crlf
    bad = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
    fffd = text.count('\ufffd')
    lines = text.count('\n') + (1 if text and not text.endswith('\n') else 0)
    brace = text.count('{') - text.count('}')
    return {
        'bytes': len(raw), 'lines': lines,
        'md5': hashlib.md5(raw).hexdigest(),
        'crlf': crlf, 'cr': cr, 'fffd': fffd,
        'ctrl': len(bad), 'brace': brace,
    }


def main():
    tot = 0
    ok = True
    for rel in FILES:
        p = os.path.join(ROOT, 'ops', 'radius', PKG, rel)
        r = check(p)
        tot += r['bytes']
        flag = 'OK' if (r['crlf'] == 0 and r['cr'] == 0 and r['fffd'] == 0
                        and r['ctrl'] == 0 and r['brace'] == 0) else 'BAD'
        if flag != 'OK':
            ok = False
        print('%-34s %8d B %6d L  md5=%s  CRLF=%d CR=%d FFFD=%d CTRL=%d {}%+d  %s' % (
            rel, r['bytes'], r['lines'], r['md5'], r['crlf'], r['cr'], r['fffd'],
            r['ctrl'], r['brace'], flag))
    print('TOTAL %d B  (limit 399360, headroom %d)  %s' % (
        tot, 399360 - tot, 'ALL OK' if ok else 'HAS BAD'))
    par = os.path.join(ROOT, 'ops', 'radius', 'v2571-yub')
    ptot = 0
    for rel in FILES:
        ptot += os.path.getsize(os.path.join(par, rel))
    print('PARENT TOTAL %d B  delta %+d B' % (ptot, tot - ptot))


if __name__ == '__main__':
    main()
