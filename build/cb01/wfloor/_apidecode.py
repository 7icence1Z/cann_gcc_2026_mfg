# -*- coding: utf-8 -*-
import re, sys
sys.stdout.reconfigure(encoding='utf-8')
raw = open(r'build/cb01/root/_apilist_910b3.html', 'rb').read()
t = raw.decode('utf-8', errors='replace')
# repair double-encoded mojibake: utf8 -> latin1 -> utf8
try:
    t = t.encode('latin-1', errors='replace').decode('utf-8', errors='replace')
except Exception as e:
    print('repair failed', e)
print('LEN', len(t))
for name in ['Scatter', 'Sort32', 'GatherMask']:
    idxs = [m.start() for m in re.finditer('>' + name + '<', t)]
    print('###', name, idxs[:3])
    for i in idxs[:1]:
        s = max(0, i - 1200); e = min(len(t), i + 500)
        seg = re.sub(r'<[^>]+>', ' ', t[s:e]); seg = re.sub(r'\s+', ' ', seg)
        print(seg)
    print()
