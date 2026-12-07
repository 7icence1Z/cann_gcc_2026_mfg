# -*- coding: utf-8 -*-
"""[v711 临时探针] 给 RadiusSpatialScan 插 #ifdef V711_DBG 的 fprintf 探针，或在 --revert 时摘掉。
   PowerShell 里拼 C 代码会被反引号/转义毁掉（AGENTS 7.1c）⇒ 一律走本脚本。"""
import sys

P = r'ops\radius\v711-c6space\op_kernel\radius.cpp'

MARKS = [
    ('    if (ubEnd > 188u * 1024u) { return false; }',
     '#ifdef V711_DBG\n'
     '    fprintf(stderr, "[dbg] enter n=%lld k=%lld r=%g ubEnd=%u\\n", (long long)n, (long long)kk, (double)a.r, ubEnd);\n'
     '#endif\n'),
    ('    if (!(s0x > 0.0f) || !(s1x > 0.0f)) { return false; }',
     '#ifdef V711_DBG\n'
     '    fprintf(stderr, "[dbg] bbox S=[%g,%g] lo=[%g,%g]\\n", (double)s0x, (double)s1x, (double)lo0, (double)lo1);\n'
     '#endif\n'),
    ('    for (int64_t c = 0; c < 64; ++c) { cntt.SetValue((uint32_t)c, 0); }',
     '#ifdef V711_DBG\n'
     '    fprintf(stderr, "[dbg] grid NS=%lldx%lld nc=%lld\\n", (long long)NS0, (long long)NS1, (long long)nc);\n'
     '#endif\n'),
    ('        if ((int64_t)acc != n) { return false; }',
     '#ifdef V711_DBG\n'
     '        fprintf(stderr, "[dbg] prefix acc=%d n=%lld\\n", acc, (long long)n);\n'
     '#endif\n'),
    ('    PipeBarrier<PIPE_ALL>();\n    return true;\n}',
     '    PipeBarrier<PIPE_ALL>();\n'
     '#ifdef V711_DBG\n'
     '    fprintf(stderr, "[dbg] done\\n");\n'
     '#endif\n'
     '    return true;\n}'),
]

def main():
    b = open(P, 'rb').read()
    if '--revert' in sys.argv:
        n = b.count(b'#ifdef V711_DBG')
        while b'#ifdef V711_DBG' in b:
            i = b.index(b'#ifdef V711_DBG')
            j = b.index(b'#endif\n', i) + len(b'#endif\n')
            b = b[:i] + b[j:]
        open(P, 'wb').write(b)
        print('reverted %d probes, bytes %d crlf %d' % (n, len(b), b.count(b'\r\n')))
        return 0
    for anchor, probe in MARKS:
        a = anchor.encode('utf-8')
        assert b.count(a) == 1, anchor[:60]
        pr = probe.encode('utf-8')
        b = b.replace(a, pr + a)
    open(P, 'wb').write(b)
    print('probes inserted %d, bytes %d crlf %d' % (len(MARKS), len(b), b.count(b'\r\n')))
    return 0

sys.exit(main())
