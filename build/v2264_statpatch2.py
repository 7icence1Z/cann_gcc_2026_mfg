# -*- coding: utf-8 -*-
import io

P = r'build\v2264_stream.py'
t = io.open(P, encoding='utf-8', newline='').read()

i = t.index('    _stats = ')
j = t.index('\n', i) + 1

only = ('#ifdef RADIUS_C3_STREAM_STATS\n'
        '    fprintf(stderr, "[v2264] bid=%d/%d poolN=%d trunc=%d nq=%d nqMax=%d\\n",\n'
        '           (int)a.bid, (int)bn, (int)poolN, (int)trunc, (int)nqTot, (int)nqMax);\n'
        '#endif\n')

t = t[:i] + '    _stats = ' + repr(only) + '\n' + t[j:]
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('ok', len(t.encode()))
