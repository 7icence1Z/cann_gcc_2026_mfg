# -*- coding: utf-8 -*-
"""删掉 SHOTS.md 里的幻行（sid 6afc8f846bd0f9be371d5c3a 从未真实提交：PENDING 里没有它、
判题 API 查询报错、且 01:31:34 的 v198 真实 sid 是 6afc8f766bd0f9be371bd3da —— 这一行是早先手抄 sid 抄错产生的）。"""
import io

P = 'ops/radius/SHOTS.md'
SID = '6afc8f846bd0f9be371d5c3a'
t = io.open(P, encoding='utf-8', newline='').read()
lines = t.split('\n')
keep = [l for l in lines if SID not in l]
assert len(lines) - len(keep) == 1, (len(lines), len(keep))
t = '\n'.join(keep)
assert SID not in t
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(P, 'rb').read()
print('removed 1 phantom line; SHOTS.md ->', len(b), 'B; crlf =', b.count(b'\r\n'))
