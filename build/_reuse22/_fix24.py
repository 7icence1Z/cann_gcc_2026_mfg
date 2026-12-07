# -*- coding: utf-8 -*-
"""_fix24.py —— 收尾：去重、统一"1 发即满"、反证条件里的 121 → 168、补 delta22.py。"""
import pathlib

p = pathlib.Path('build/_reuse22/REPORT.md')
s = p.read_text(encoding='utf-8')

reps = [
 ('⇒ **dot 判别式的答案：地址无关、shape 无关、热态 2 发即满，复用/常驻在设备侧不成立。**',
  '⇒ **dot 判别式的答案：地址无关、shape 无关、热态 1 发即满，复用/常驻在设备侧不成立。**'),
 ('  "他们靠常驻省掉冷启"这条同样不成立。\n- ⇒ **"榜首靠常驻状态省掉冷启"这条不成立**：那个 590 µs 我们也没在付。',
  '  "他们靠常驻省掉冷启"这条同样不成立。'),
 ('   （现有反证：c1 20.4 µs < 冷启下限 121 µs。）',
  '   （现有反证：判题 c1 = 20.4 µs，而"冷发+5 发"的实测均值是 168~200 µs。）'),
 ('python -X utf8 -B build/_reuse22/sum22.py\n```',
  'python -X utf8 -B build/_reuse22/sum22.py   # 汇总两张表\npython -X utf8 -B build/_reuse22/delta22.py # 逐相 Δ（精确值）\n```'),
]
for a, b in reps:
    assert a in s, a[:40]
    s = s.replace(a, b, 1)
p.write_text(s, encoding='utf-8')
print('ok', len(s))
