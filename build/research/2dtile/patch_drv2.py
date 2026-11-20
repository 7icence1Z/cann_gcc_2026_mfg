# -*- coding: utf-8 -*-
"""drv.cpp：加 wrmCalls（真正的 WholeReduceMax 调用次数）到 ST2 行。"""
import io
import sys

sys.stdout.reconfigure(errors='replace')
P = 'build/research/2dtile/drv.cpp'
s = io.open(P, encoding='utf-8').read()

o1 = '    AscendC::g_wrm_calls[0] = AscendC::g_wrm_calls[1] = 0;'
n1 = o1 + '\n    AscendC::g_wrm_inv[0] = AscendC::g_wrm_inv[1] = 0;'

o2 = ('    fprintf(stderr, "ST2 gath=%lld dcCalls=%lld sf=%lld wait=%lld bar=%lld getGM=%lld\\n",\n'
      '            AscendC::g_n_bar, AscendC::g_n_get_gm);')
n2 = ('    fprintf(stderr, "ST2 gath=%lld dcCalls=%lld sf=%lld wait=%lld bar=%lld getGM=%lld '
      'wrmCalls=%ld\\n",\n'
      '            AscendC::g_n_bar, AscendC::g_n_get_gm,\n'
      '            AscendC::g_wrm_inv[0] + AscendC::g_wrm_inv[1]);')

for o, n in ((o1, n1), (o2, n2)):
    c = s.count(o)
    if c != 1:
        raise RuntimeError('命中 %d 次: %r' % (c, o[:60]))
    s = s.replace(o, n, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('drv ok  crlf=%d' % io.open(P, 'rb').read().count(b'\r\n'))
