# -*- coding: utf-8 -*-
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
p = os.path.join(HERE, 'test_csr40.py')
s = io.open(p, encoding='utf-8', newline='').read()
pats = ['PROBE_STUB = r', 'SORT_STUB += PROBE_STUB', "'%d' % same, '%d' % hot]",
        '5 * nsrt', 'PROBE %s', 'mus = re.search', 'define RADIUS_PROBE',
        'c4scale-r08-d2', 'c4scale-r10-d2', 'c4scale-r10-d2-ign']
for pat in pats:
    print('%-34s %d' % (pat, s.count(pat)))
compile(s, p, 'exec')
print('python syntax OK')
print('CRLF', open(p, 'rb').read().count(b'\r\n'))
