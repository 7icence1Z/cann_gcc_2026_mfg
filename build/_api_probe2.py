# -*- coding: utf-8 -*-
"""逐路径探（cannjudge.request 在 HTTPError 时 sys.exit，所以每条用 try/except SystemExit 兜）。"""
import io
import json
import sys

sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as cj  # noqa: E402

PID = '6af1ca066bd0f9be379a6c84'
PATHS = [
    '/api/problems/%s' % PID,
    '/api/problems/%s/template' % PID,
    '/api/problems/%s/ranking' % PID,
]
out = []
for p in PATHS:
    try:
        r = cj.request('GET', p)
        s = json.dumps(r, ensure_ascii=False)
        keys = sorted(r.keys()) if isinstance(r, dict) else type(r).__name__
        out.append('OK   %s  len=%d  keys=%s' % (p, len(s), keys))
        out.append(s[:4000])
    except SystemExit as e:
        out.append('FAIL %s  %s' % (p, str(e)[:80].replace('\n', ' ')))
    except Exception as e:  # noqa: BLE001
        out.append('FAIL %s  %s' % (p, type(e).__name__))
txt = '\n'.join(out)
io.open(r'D:\cann_gcc_2026_mfg\build\_api_probe.txt', 'w', encoding='utf-8', newline='\n').write(txt)
print(txt[:6000])
