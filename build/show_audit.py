# -*- coding: utf-8 -*-
import json
import sys

d = json.load(open(r'build\audit\v13-candidates.json', encoding='utf-8'))
print('top keys:', list(d.keys()))
meta = {k: v for k, v in d.items() if k not in ('candidates', 'gaps', 'files', 'opaque_artifacts')}
print('meta:', json.dumps(meta, ensure_ascii=False)[:600])
for c in (d.get('candidates') or []):
    print('CAND:', json.dumps(c, ensure_ascii=False)[:700])
for g in (d.get('gaps') or []):
    print('GAP :', json.dumps(g, ensure_ascii=False)[:400])
for o in (d.get('opaque_artifacts') or []):
    print('OPAQ:', json.dumps(o, ensure_ascii=False)[:300])
print('files seat:', len(d.get('files') or []))
for f in (d.get('files') or []):
    print('  ', f if isinstance(f, str) else json.dumps(f, ensure_ascii=False)[:120])
