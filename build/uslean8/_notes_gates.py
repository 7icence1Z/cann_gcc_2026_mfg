# -*- coding: utf-8 -*-
import io

p = 'ops/radius/v2475-us4prep/NOTES.md'
s = io.open(p, encoding='utf-8', newline='').read()
old = ('| 低核对照 | 同上 `--bn=1` | **PASS**（0 不一致；接管 0 %，厚臂口径，符合预期） |')
new = ('| 低核对照 | 同上 `--bn=1` | **PASS**（0 不一致；接管 0 %，厚臂口径，符合预期） |\n'
       '| ms 拓扑 | 同上 `--bn=40` | **PASS**（0 不一致；接管 162/348 = 47 %） |\n'
       '| 中间档 | 同上 `--bn=8` | **PASS**（0 不一致；接管 232/348 = 67 %） |\n'
       '| 血统 A/B | `python -B build/uslean2/harness.py v2335-us4-fma --bn=20` | **PASS**，接管 **234/348**（与本包**同一接管集**）⇒ "加代码惩罚没碰的 shape" 这条风险在本机口径下不出现 |')
if old not in s:
    raise SystemExit('gate anchor missing')
s = s.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok', len(s.encode()))
