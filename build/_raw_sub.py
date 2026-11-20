# -*- coding: utf-8 -*-
"""把失败提交的原始 JSON 全字段打出来，找编译错误原文。"""
import io
import json
import sys

sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as cj  # noqa: E402

sid = sys.argv[1] if len(sys.argv) > 1 else '6afd098e6bd0f9be37c31494'
r = cj.request('GET', '/api/submissions/%s' % sid)
out = []
out.append('top-level keys: %s' % sorted(r.keys()))
for k, v in r.items():
    s = json.dumps(v, ensure_ascii=False)
    out.append('--- %s (%d chars) ---' % (k, len(s)))
    out.append(s[:3000])
txt = '\n'.join(out)
io.open(r'D:\cann_gcc_2026_mfg\build\_raw_%s.json' % sid, 'w', encoding='utf-8', newline='\n').write(txt)
for line in out:
    print(line[:1200])
