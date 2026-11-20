# -*- coding: utf-8 -*-
"""Dump cached records for v218 / v247 so the case-1 times quoted in the new
sections can be replaced by real values (not inferred)."""
import io
import json

cache = json.load(io.open('build/shots_cache.json', encoding='utf-8'))
for sid, rec in cache.items():
    if rec.get('variant') in ('v218-wrapscan', 'v247-onecore', 'v268-gated', 'v236-dgeneric'):
        cases = rec.get('cases') or []
        c1 = cases[0] if len(cases) > 0 else {}
        c2 = cases[1] if len(cases) > 1 else {}
        print('%-14s %s  note=%s' % (rec.get('variant'), sid, rec.get('note')))
        print('    case1: %s  %s us' % (c1.get('status'), c1.get('time_us')))
        print('    case2: %s  prec=%s  %s us' % (c2.get('status'), c2.get('prec'), c2.get('time_us')))
