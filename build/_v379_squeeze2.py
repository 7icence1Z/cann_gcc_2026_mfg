# -*- coding: utf-8 -*-
import io
import sys
sys.stdout.reconfigure(encoding='utf-8')

p = r'build\_v379_gen.py'
t = io.open(p, encoding='utf-8', newline='').read()
reps = [
    ('// [v379] 批打包平板。只在 DD == 2 实体化 ⇒ DD == 3 的 ubEnd 与 v373 逐字节相同（无布局税）。',
     '// [v379] 批打包平板；只在 DD == 2 实体化 ⇒ D=3 的 ubEnd 逐字节不变（无布局税）'),
    ('uint32_t pnseg = 0u;   // [v379] 本批已装的段数（跨块跨查询，冲刷后归零）',
     'uint32_t pnseg = 0u;   // [v379] 本批段数（跨块跨查询；冲刷归零）'),
    ('// [v358] 恒等表（GatherMask 的 src）。标量建表 = v327 的真机形态；一次性、成本可忽略。',
     '// [v358] 恒等表（GatherMask 的 src）；标量建表 = v327 真机形态，一次性。'),
    ('if (pnseg > 0u) { RP_FLUSH(); }   // [v379] 必须早于空槽收尾（尾段从 qct 读起点）',
     'if (pnseg > 0u) { RP_FLUSH(); }   // [v379] 必须早于空槽收尾（尾段从 qct 读起点）'),
]
for a, b in reps:
    assert t.count(a) == 1, a[:40]
    t = t.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
