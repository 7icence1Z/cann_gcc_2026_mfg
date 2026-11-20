# -*- coding: utf-8 -*-
import io
import json

SID = '6afd6ef885ad43bbe0dfce0b'
cache = json.load(io.open('build/shots_cache.json', encoding='utf-8'))
rec = cache[SID] if isinstance(cache, dict) and SID in cache else None
print(json.dumps(rec, ensure_ascii=False, indent=1)[:2000])
