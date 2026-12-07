# -*- coding: utf-8 -*-
"""[v2419] Step 0 只读对照：语义 = 去注释 / 去空行后的「代码行多重集」。
只读既有包，不写任何 ops/radius 里的文件。用法：
  python -X utf8 -B build/v2419_histdiff.py <pkgA> <pkgB> [file]
"""
import collections
import hashlib
import sys
from pathlib import Path

B = Path(__file__).resolve().parent.parent / 'ops' / 'radius'
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def text(p):
    return (B / p).read_text(encoding='utf-8', newline='')


def strip_code(p):
    out = []
    for ln in text(p).split('\n'):
        s, i, q = ln, 0, False
        while i < len(s):
            c = s[i]
            if q:
                if c == '\\':
                    i += 2
                    continue
                if c == '"':
                    q = False
            else:
                if c == '"':
                    q = True
                elif c == '/' and i + 1 < len(s) and s[i + 1] == '/':
                    s = s[:i]
                    break
            i += 1
        s = s.rstrip()
        if s.strip():
            out.append(s)
    return out


def main(a, b, only=None):
    print('=' * 78)
    print(f'A={a}   B={b}')
    for f in FILES:
        if only and only not in f:
            continue
        fa, fb = B / a / f, B / b / f
        if not fa.exists() or not fb.exists():
            print(f'  {f}: MISSING')
            continue
        ra, rb = fa.read_bytes(), fb.read_bytes()
        md5a, md5b = hashlib.md5(ra).hexdigest()[:12], hashlib.md5(rb).hexdigest()[:12]
        ca, cb = strip_code(a + '/' + f), strip_code(b + '/' + f)
        cnt = collections.Counter(ca) - collections.Counter(cb)
        rem = collections.Counter(cb) - collections.Counter(ca)
        print(f'  {f}: {len(ra)}->{len(rb)} B  md5 {md5a}->{md5b}  code {len(ca)}->{len(cb)} lines')
        if ra == rb:
            print('     IDENTICAL (bytes)')
            continue
        nrem, nadd = sum(cnt.values()), sum(rem.values())
        print(f'     code-line multiset: -{nrem} +{nadd}')
        for x, n in cnt.most_common(40):
            print(f'       -{n}x {x.strip()[:150]}')
        for x, n in rem.most_common(40):
            print(f'       +{n}x {x.strip()[:150]}')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
