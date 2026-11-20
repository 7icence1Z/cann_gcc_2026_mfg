# -*- coding: utf-8 -*-
import io
import sys
sys.stdout.reconfigure(encoding='utf-8')

p = r'build\_v379_gen.py'
t = io.open(p, encoding='utf-8', newline='').read()
reps = [
    ("""                    if (cw > nvu) { cw = nvu; }      // 防御：出参异常不越读
""", """                    if (cw > nvu) { cw = nvu; }
"""),
    ("""                        mta.SetValue(4u * pnseg + 0u, (int32_t)q);
                        mta.SetValue(4u * pnseg + 1u, (int32_t)nbase);
                        mta.SetValue(4u * pnseg + 2u, (int32_t)cw);
""", """                        mta.SetValue(4u * pnseg + 0u, (int32_t)q);
                        mta.SetValue(4u * pnseg + 1u, (int32_t)nbase);
                        mta.SetValue(4u * pnseg + 2u, (int32_t)cw);
"""),
    ('// ===== [v379 · 本炮唯一变量] 批打包两条宏 =====', '// ===== [v379] 批打包两条宏 ====='),
    ('// ===== [v379 · 本炮唯一变量] D=2：x0 预筛', '// ===== [v379] D=2：x0 预筛'),
]
for a, b in reps:
    assert t.count(a) == 1, a[:40]
    t = t.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
