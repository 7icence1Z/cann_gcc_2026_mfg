# -*- coding: utf-8 -*-
"""Fill v268-gated/NOTES.md placeholders with the real shot record, and print the
authoritative create_time from shots_cache.json."""
import io
import json
import os

SID = '6afd6ef885ad43bbe0dfce0b'

cache = json.load(io.open('build/shots_cache.json', encoding='utf-8'))
rec = None
if isinstance(cache, dict):
    for k, v in cache.items():
        if isinstance(v, dict) and v.get('sid', k) == SID:
            rec = v
            break
    if rec is None and SID in cache:
        rec = cache[SID]
elif isinstance(cache, list):
    for v in cache:
        if v.get('sid') == SID:
            rec = v
            break
print('record keys:', sorted(rec.keys()) if isinstance(rec, dict) else type(rec))
if isinstance(rec, dict):
    for k in ('sid', 'create_time', 'status', 'score', 'theory_score'):
        if k in rec:
            print('%-14s %s' % (k, rec[k]))
    if 'result' in rec:
        print('result:')
        for c in rec['result']:
            print('   ', c)
