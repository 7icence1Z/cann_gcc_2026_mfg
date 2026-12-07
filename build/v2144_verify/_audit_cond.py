# -*- coding: utf-8 -*-
"""[v2144] 离线复算 child 报告里 per-case 的 _cond，定位哪一条不通过（不重编译）。"""
import io
import json
import sys

p = sys.argv[1] if len(sys.argv) > 1 else r'build/v2144_verify/_out_new/v2144_child.json'
rows = json.load(io.open(p, encoding='utf-8'))
print('rows:', len(rows))
FIELDS = ['n', 'm', 'd', 'k', 'r', 'f16', 'ign', 'sm', 'ho', 'ht', 'ok', 'nq', 'eq',
          'pfx', 'pt', 'gsx', 'cpx', 'wgs', 'wcp', 'wpt', 'aln', 'alnbad']
bad = 0
for nm, v in rows.items():
    d = dict(zip(FIELDS, v))
    c = {}
    c['eq'] = bool(d['eq'])
    c['nq==m'] = (d['nq'] == d['m'])
    c['ok_in_0_40'] = d['ok'] in (0, 40)
    if d['ht'] >= 0:
        c['ok==want'] = (d['ok'] == (40 if d['ht'] else 0))
    if d['ht']:
        c['pfx'] = d['pfx'] in (40, 80)
        c['pt'] = (d['wpt'] < 0) or (d['pt'] == d['wpt'])
        c['gscp'] = (d['wgs'] < 0) or ((d['gsx'] == d['wgs']) and (d['cpx'] == d['wcp']))
        c['aln'] = (d['aln'] > 0) and (d['alnbad'] == 0)
    else:
        c['pfx0'] = (d['pfx'] == 0)
        c['pt0'] = (d['pt'] == 0)
        c['gscp0'] = (d['gsx'] == 0) and (d['cpx'] == 0)
        c['aln0'] = (d['aln'] == 0)
    f = [k for k, x in c.items() if not x]
    if f:
        bad += 1
        print('  FAIL %-18s %s   row=%s' % (nm, f, [d[x] for x in
              ('ok', 'nq', 'm', 'pfx', 'pt', 'gsx', 'cpx', 'aln', 'alnbad', 'ht', 'wpt', 'wgs', 'wcp')]))
print('bad=_bad2 应为 %d' % bad)
