# -*- coding: utf-8 -*-
"""AGENTS.md 顶部 🟣 块：补第 50 炮（⑩）并回收字节（上限 65141 B）。

只删与 shotlog / FIRE 重复或不承担推理的字节；每条都断言恰好命中一次。
"""

import io

P = 'AGENTS.md'
LIMIT = 65141

t = io.open(P, encoding='utf-8', newline='').read()
n0 = len(t.encode('utf-8'))
assert n0 == 65137, n0

CUTS = [
    # a/b：完整 sid 与 build/shotlog.tsv 重复，AGENTS 里不再留 24 位
    ('\uff08\u7b2c 47 \u70ae\uff0csid `6afd981485ad43bbe02e7940`\uff09',
     '\uff08\u7b2c 47 \u70ae\uff09'),
    ('\uff08\u7b2c 48 \u70ae\uff0csid `6afda77585ad43bbe04d1a1b`\uff09',
     '\uff08\u7b2c 48 \u70ae\uff09'),
    # c：v186 那句只留结论
    ('\u26a0\ufe0f **\u4e0e `v186`\uff08`1/160`\uff09\u540c\u8bbe\u8ba1\u540c\u91cf** \u21d2 '
     '\u53ea\u8bfb\u51fa\u300cgolden \u663e\u5f0f `(-1,-1)` \u7387 0.6\u20132.5%\u300d\u3002',
     '\u26a0\ufe0f \u4e0e `v186`\uff08`1/160`\uff09\u540c\u91cf \u21d2 \u300c`(-1,-1)` '
     '\u7387 0.6\u20132.5%\u300d\u3002'),
    # d：⑨/⑩ 已把"预填 0"单测掉
    ('\uff08`G0` = golden `row0 \u2209 {i,-1}`\uff0c**\u542b\u9884\u586b 0 \u672a\u5199**\uff09',
     '\uff08`G0` = golden `row0 \u2209 {i,-1}`\uff09'),
    # e：⑨ 的尾巴已被 ⑩ 接走
    ('\uff0821:53:35\uff0c`6afdaddf\u2026`\uff09**\uff1a`(0,0)` \u63a2\u9488 \u21d2 \u7528\u4f8b 2 '
     '**`0.09375`** \u21d2 **\u6b8b\u91cf\u4e0d\u662f\u9884\u586b `(0,0)`**\uff08\u8be5\u652f'
     '\u9884\u8a00 0.325\uff09\uff1b`#{golden row0 == -1}` \u4ecd\u7a7a\u767d = '
     '\u4e0b\u4e00\u53d1\u6700\u5e72\u51c0\u683c\u3002\u8be6 FIRE \u00a74.56\u3002',
     '\uff0821:53:35\uff09**\uff1a`(0,0)` \u63a2\u9488 \u21d2 \u7528\u4f8b 2 **`0.09375`** '
     '\u21d2 **\u6b8b\u91cf\u4e0d\u662f\u9884\u586b `(0,0)`**\uff08\u8be5\u652f\u9884\u8a00 '
     '0.325\uff09\u3002\u8be6 FIRE \u00a74.56\u3002'),
    # f：噪声那条只留数字
    ('\uff08\u7b2c 39 \u70ae\u5b9e\u8bc1\uff1a`v247` \u5355\u6838 `0.81875` vs `v268-gated` '
     '\u7528\u4f8b 2 \u540c\u4e00\u4ee3\u7801\u8def\u5f84 `0.61875`\uff0c\u0394`= 32/160 = 0.2`\uff1b'
     '\u4e0e `v218` \u4e24\u53d1 \u0394`0.18125`\u3001`v236` \u4e24\u53d1 \u0394`0.225` \u540c\u91cf\u7ea7\uff09',
     '\uff08\u7b2c 39 \u70ae\uff1a`v247` \u5355\u6838 `0.81875` vs `v268` \u540c\u4ee3\u7801'
     '\u8def\u5f84 `0.61875`\uff0c\u0394`=32/160`\uff1b`v218` \u4e24\u53d1 \u0394`0.18125`\u3001'
     '`v236` \u0394`0.225` \u540c\u91cf\u7ea7\uff09'),
    # g：⑧ 只留结论
    ('**\u6587\u6863\u4f18\u5148\u7ea7\u2460\uff08\u771f CANN \u73af\u5883\u7684\u8f93\u51fa'
     '\u63cf\u8ff0\u7b26\u56de\u653e\uff09\u672c\u5730\u505a\u4e0d\u4e86**',
     '**\u6587\u6863\u4f18\u5148\u7ea7\u2460\uff08\u771f CANN \u56de\u653e\uff09\u672c\u5730'
     '\u505a\u4e0d\u4e86**'),
]

for old, new in CUTS:
    assert t.count(old) == 1, ('cut not found', old[:40], t.count(old))
    t = t.replace(old, new)

NINE = '\u2468 \u7b2c 49 \u70ae `v276-zzprobe`'
i = t.index(NINE)
j = t.index('\n', i)
TEN = ('\n> **\u2469 \u7b2c 50 \u70ae `v277-row0minus`\uff0822:03:52\uff09**\uff1a`row0=-1/row1=-2` '
       '\u21d2 \u7528\u4f8b 2 **`0.0125` = `p275/2` \u6574** \u21d2 `#{g0==-1} = #{(-1,-1)}`\uff0c'
       '\u6b8b\u91cf `row0 \u2209 {i,-1,0}`\u3002\u989d\u5ea6 50/50 \u7528\u5c3d\u3002')
t = t[:j] + TEN + t[j:]

ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl and '\r' not in t
n1 = len(t.encode('utf-8'))
assert n1 <= LIMIT, n1
io.open(P, 'w', encoding='utf-8', newline='').write(t)
print('AGENTS.md %d -> %d B  (limit %d, headroom %d)' % (n0, n1, LIMIT, LIMIT - n1))
print('ALL OK')
