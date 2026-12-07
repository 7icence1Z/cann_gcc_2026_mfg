# -*- coding: utf-8 -*-
"""Call-site probe for v470-uball: prove whether RadiusUballScan is reached in the suite.

Modes:  python -B build\\_uball_probe.py strip | callsite
"""
import io
import sys

P = r'D:\cann_gcc_2026_mfg\ops\radius\v470-uball\op_kernel\radius.cpp'
FN_PROBE = (
    '\n    { std::fprintf(stderr, "[UBALL] TAKEOVER n=%lld kk=%lld ubEnd=%u\\n",'
    ' (long long)n, (long long)kk, (unsigned)ubEnd); }'
)
C32 = '            if (RadiusUballScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
C16 = '            if (RadiusUballScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
P32 = ('            { std::fprintf(stderr, "[CALL32] n=%lld m=%lld k=%lld seg=%d bx=%lld d=%d\\n",'
       ' (long long)a.n, (long long)a.m, (long long)a.k, (int)a.seg, (long long)a.bx, (int)DD); }')
P16 = ('            { std::fprintf(stderr, "[CALL16] n=%lld m=%lld k=%lld seg=%d bx=%lld d=%d\\n",'
       ' (long long)a.n, (long long)a.m, (long long)a.k, (int)a.seg, (long long)a.bx, (int)DD); }')

s = io.open(P, encoding='utf-8', newline='').read()
mode = sys.argv[1] if len(sys.argv) > 1 else 'strip'

if mode == 'strip':
    s = s.replace(FN_PROBE, '').replace(P32 + '\n', '').replace(P16 + '\n', '')
    io.open(P, 'w', encoding='utf-8', newline='').write(s)
    print('stripped: fn=%d calls=%d' % (s.count('[UBALL]'), s.count('[CALL')))
    raise SystemExit(0)

if mode == 'callsite':
    if s.count(C32) != 1 or s.count(C16) != 1:
        raise SystemExit('call anchors not unique')
    if '#include <cstdio>' not in s:
        s = '#include <cstdio>\n' + s
    s = s.replace(C32, P32 + '\n' + C32, 1)
    s = s.replace(C16, P16 + '\n' + C16, 1)
    io.open(P, 'w', encoding='utf-8', newline='').write(s)
    print('callsite probe injected')
    raise SystemExit(0)

raise SystemExit('unknown mode %r' % mode)
