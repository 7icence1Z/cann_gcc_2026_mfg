# -*- coding: utf-8 -*-
import io, re
for tag in ('M1_table_seed', 'M2_deint_mask'):
    p = r'build\dd2tab\mut_%s_gate2.log' % tag
    t = io.open(p, encoding='utf-8', newline='').read().split('\n')
    rows = [l for l in t if re.search(r'\s+b40 (PASS|FAIL)', l)]
    m20d2 = [l for l in rows if '-m20-d2' in l]
    fails = [l for l in rows if ' FAIL ' in l]
    print('%s: rows=%d FAIL=%d  m20&d2 rows=%d  (of which FAIL=%d)' % (
        tag, len(rows), len(fails), len(m20d2), len([l for l in m20d2 if ' FAIL ' in l])))
    for l in m20d2:
        print('   ' + l.strip()[:96])
