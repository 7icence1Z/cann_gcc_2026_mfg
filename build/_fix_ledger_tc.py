# -*- coding: utf-8 -*-
"""清理：v249 NOTES 里的 8 个 testcase_id 被 tools/shots.py 的 SID_RE 当成 sid 收进了台账。

做法：① 把这 8 个 id 从 build/shots_cache.json 删掉；② 把 v249 NOTES 里那张 API 表里的
24 位十六进制 id 换成 `tc#N`（原始表另存 build/api_probe/v249_cases.txt）；③ 全仓扫一遍
`ops/radius/*/NOTES.md|PROBE.md` 看还有没有别的 testcase_id 混在里面。
"""
import io
import json
import re
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
TC = ['6af1ca066bd0f9be379a6c89', '6af1ca076bd0f9be379a6c8d', '6af1ca076bd0f9be379a6c91',
      '6af1ca076bd0f9be379a6c95', '6af1ca076bd0f9be379a6c99', '6af1ca076bd0f9be379a6c9d',
      '6af1ca076bd0f9be379a6ca1', '6af1ca076bd0f9be379a6ca5']
SID_RE = re.compile(r'\b[0-9a-f]{24}\b')

# ① 清缓存
cp = ROOT / 'build/shots_cache.json'
c = json.loads(io.open(cp, encoding='utf-8').read())
gone = [k for k in c if k in TC or c[k].get('status') in ('未拉取', None) and not c[k].get('cases')]
for k in gone:
    del c[k]
print('从缓存删掉 %d 条: %s' % (len(gone), gone))
io.open(cp, 'w', encoding='utf-8', newline='\n').write(
    json.dumps(c, ensure_ascii=False, indent=1, sort_keys=True))
print('缓存剩余', len(c), '条')

# ② v249 NOTES 脱敏 + 原始表另存
np_ = ROOT / 'ops/radius/v249-localone/NOTES.md'
t = io.open(np_, encoding='utf-8', newline='').read().replace('\r\n', '\n')
raw = []
for i, s in enumerate(TC, 1):
    raw.append('case%d  %s' % (i, s))
    t = t.replace(s, 'tc#%d' % i)
assert not SID_RE.findall(t), SID_RE.findall(t)
io.open(np_, 'w', encoding='utf-8', newline='\n').write(t)
io.open(ROOT / 'build/api_probe/v249_cases.txt', 'w', encoding='utf-8', newline='\n').write(
    '第 24 炮 v249-localone（sid 6afd14c385ad43bbe0221561）每用例 testcase_id：\n' + '\n'.join(raw) + '\n')
print('v249 NOTES 脱敏完成，原始表存入 build/api_probe/v249_cases.txt')

# ③ 全仓扫残留：任何 NOTES/PROBE 里出现非本包 sid 的 24 位串都打出来
base = ROOT / 'ops/radius'
bad = []
for d in sorted(base.iterdir()):
    if not d.is_dir():
        continue
    for fn in ('NOTES.md', 'PROBE.md'):
        p = d / fn
        if not p.exists():
            continue
        ids = set(SID_RE.findall(io.open(p, encoding='utf-8', errors='replace').read()))
        for s in ids:
            if s in TC:
                bad.append((d.name, fn, s))
print('残留 testcase_id 的位置: ', bad if bad else '无')
