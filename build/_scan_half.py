# -*- coding: utf-8 -*-
"""扫全台账缓存：列出**所有**精确 `prec == 0.5` 的读数，按用例分组（只读）。"""
import io
import json

d = json.load(io.open('build/shots_cache.json', encoding='utf-8'))


def key(sid):
    rec = d[sid]
    note = (rec.get('note') or '').split('\t')
    when = note[3] if len(note) > 3 else '?'
    return when


hits = {}
for sid, rec in d.items():
    for i, c in enumerate(rec.get('cases') or [], 1):
        p = c.get('prec')
        if p is not None and abs(float(p) - 0.5) < 1e-12:
            hits.setdefault(i, []).append((key(sid), rec.get('variant'), sid, c.get('time_us'),
                                           rec.get('status')))

print('精确 0.5 的总条目：', sum(len(v) for v in hits.values()))
for i in sorted(hits):
    print('\n=== 用例 %d：%d 次 ===' % (i, len(hits[i])))
    for when, var, sid, t, st in sorted(hits[i]):
        print('  %s  %-24s %s  prec=0.5  %.1f us  overall=%s' % (when, var, sid, t or -1, st))

# 附带：每个用例出现过哪些 prec（看格点）
import collections
print('\n=== 各用例 prec 值分布（top 8）===')
for i in range(1, 9):
    vals = collections.Counter()
    for rec in d.values():
        cs = rec.get('cases') or []
        if len(cs) >= i and cs[i - 1].get('prec') is not None:
            vals[round(float(cs[i - 1]['prec']), 6)] += 1
    print(' 用例%d: %s' % (i, dict(vals.most_common(8))))
