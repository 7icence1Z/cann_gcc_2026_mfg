"""修一处台账归属错记：第 131 炮（sid 6afef944...）被 shots.py 记到了 v321-row0poison 名下。

病根 = AGENTS §0④ 那个陷阱：v321 的 NOTES.md 初稿在页首引用了 v320 那一炮的 sid，
而 collect() 按目录名 sorted() 先到先得 ⇒ 先扫到的包把 sid 认走了。
修法 = ① 已经从 v321 的 NOTES 里删掉那个 sid（只留包名）；② 把缓存里这一条清空，让 sync 重新认名。
"""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
CACHE = os.path.join(ROOT, 'build', 'shots_cache.json')
SID = '6afef94485ad43bbe0827291'

c = json.load(open(CACHE, encoding='utf-8'))
print('修前:', c.get(SID, {}).get('variant'), c.get(SID, {}).get('ts'))
if SID in c:
    c[SID]['variant'] = ''
    json.dump(c, open(CACHE, 'w', encoding='utf-8', newline='\n'), indent=1, ensure_ascii=False)
    print('已清空 variant')
else:
    print('缓存里没有这条')
