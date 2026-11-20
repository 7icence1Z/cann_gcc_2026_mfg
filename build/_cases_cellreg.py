# -*- coding: utf-8 -*-
"""One-off helper: transcode UTF-16LE captures, build the local case table,
and (optionally) diff two simulator runs byte-wise."""
import re
import sys


def u8(src, dst):
    d = open(src, 'rb').read()
    t = d.decode('utf-16-le') if d[:2] == b'\xff\xfe' else d.decode('utf-8', 'replace')
    open(dst, 'w', encoding='utf-8', newline='\n').write(t)
    return t


def table(path):
    t = open(path, encoding='utf-8').read()
    rows = []
    for ln in t.splitlines():
        m = re.match(r'CASE (\S+) D=(\d+) K=(\d+) r=(\S+) ign=(\d) fp16=(\d) N=(\d+) M=(\d+) B=(\d+)', ln)
        if m:
            rows.append(dict(tag=m.group(1), D=int(m.group(2)), K=int(m.group(3)),
                             r=m.group(4), ign=int(m.group(5)), fp16=int(m.group(6)),
                             N=int(m.group(7)), M=int(m.group(8)), B=int(m.group(9))))
    return rows


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'u8':
        for a in sys.argv[2:]:
            u8(a, a.replace('.txt', '.u8.txt'))
    elif mode == 'table':
        rows = table(sys.argv[2])
        print('cases: %d' % len(rows))
        from collections import Counter
        print('B(=by in G_SEG=0) histogram:', dict(sorted(Counter(r['B'] for r in rows).items())))
        print('multi cases with B>1: %d' % sum(1 for r in rows if r['B'] > 1))
        print('multi cases with B==1: %d' % sum(1 for r in rows if r['tag'] == 'multi' and r['B'] == 1))
        print()
        print('%-14s %3s %3s %3s %5s %3s %4s %4s %4s' % ('tag', 'D', 'K', 'B', 'r', 'ign', 'N', 'M', 'B'))
        for r in rows:
            print('%-14s %3d %3d %3d %5s %3d %4d %4d %4d' % (r['tag'], r['D'], r['K'], r['B'], r['r'], r['ign'], r['N'], r['M'], r['B']))
    elif mode == 'cmp':
        a = open(sys.argv[2], encoding='utf-8').read().splitlines()
        b = open(sys.argv[3], encoding='utf-8').read().splitlines()
        print('lines A=%d B=%d identical=%s' % (len(a), len(b), a == b))
        if a != b:
            for i in range(max(len(a), len(b))):
                x = a[i] if i < len(a) else '<none>'
                y = b[i] if i < len(b) else '<none>'
                if x != y:
                    print('first diff line %d:\n  A: %s\n  B: %s' % (i + 1, x, y))
                    break
