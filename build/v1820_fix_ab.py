# -*- coding: utf-8 -*-
"""对 build/v1820_c6bin_ab.py 做定点修补（幂等）。"""
import io
import sys

P = r'build\v1820_c6bin_ab.py'
REP = [
    ("                  'int g_ab_ok[64];          // 每核\"是否真的进了新臂\"\\n'",
     "                  'int g_ab_ok[64];          // 每核\"是否真的进了新臂\"\\n'\n"
     "                  'int g_ab_gate[64];        // 判负闸代号\\n'"),
    ("        '    for (int64_t b2 = 0; b2 < bn; ++b2) {\\n'\n"
     "                  '        fprintf(stderr, \"CORE %lld %d\\\\n\", (long long)b2, g_ab_ok[b2]);\\n'",
     "        '    for (int64_t b2 = 0; b2 < bn; ++b2) {\\n'\n"
     "                  '        fprintf(stderr, \"CORE %lld %d %d\\\\n\", (long long)b2, g_ab_ok[b2], g_ab_gate[b2]);\\n'"),
]


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    if 'g_ab_gate' in s:
        print('already fixed')
        return 0
    for a, b in REP:
        n = s.count(a)
        if n != 1:
            print('anchor count %d for %r' % (n, a[:70]))
            return 1
        s = s.replace(a, b, 1)
    io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
    print('fixed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
