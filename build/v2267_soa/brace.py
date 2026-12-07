# -*- coding: utf-8 -*-
"""粗粒度花括号配平器：逐行扫（去 // 注释、去字符串/字符字面量），报出每行相对深度。

用法：python -B build\\v2267_soa\\brace.py <file> [起行] [止行]
"""
import io
import sys


def strip(line):
    out = []
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c == '/' and i + 1 < n and line[i + 1] == '/':
            break
        if c in '"\'':
            q = c
            i += 1
            while i < n:
                if line[i] == '\\':
                    i += 2
                    continue
                if line[i] == q:
                    i += 1
                    break
                i += 1
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def main():
    path = sys.argv[1]
    lo = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    hi = int(sys.argv[3]) if len(sys.argv) > 3 else 10 ** 9
    lines = io.open(path, encoding='utf-8', newline='').read().split('\n')
    d = 0
    for i, l in enumerate(lines, 1):
        s = strip(l)
        before = d
        d += s.count('{') - s.count('}')
        if lo <= i <= hi:
            print('%6d %3d->%3d %s' % (i, before, d, l[:110]))
    print('TOTAL depth at EOF =', d)


if __name__ == '__main__':
    main()
