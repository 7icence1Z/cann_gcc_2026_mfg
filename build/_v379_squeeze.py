# -*- coding: utf-8 -*-
import io
import sys
sys.stdout.reconfigure(encoding='utf-8')

p = r'build\_v379_gen.py'
t = io.open(p, encoding='utf-8', newline='').read()

reps = [
    ("""    // [v379] px0/px1 = 打包后的 (x-y)；pj = 每 lane 的块内下标 * (DD*4)（与 `ix` 同标度）；
    //   mta = 每段 {q, nbase, ofs}，stride 4（16 段 x 16 B = 256 B）""",
     """    // [v379] px0/px1 = 打包后的 (x-y)；pj = 块内下标*(DD*4)（同 `ix` 标度）；mta = 每段 {q,nbase,ofs}"""),
    ('(uint32_t)(oPX0 + (S) * 512u)', 'oPX0 + (S) * 512u'),
    ('(uint32_t)(oPX1 + (S) * 512u)', 'oPX1 + (S) * 512u'),
    ('(uint32_t)(oPIX + (S) * 512u)', 'oPIX + (S) * 512u'),
    ('switch (pnseg) {             // 槽宽 128 lane = 512 B（c_q 期望 51/sd 7 ⇒ 8 倍余量）',
     'switch (pnseg) {             // 槽宽 128 lane = 512 B；c_q 期望 51/sd 7 ⇒ 8 倍余量'),
    ('if (cw > nvu) { cw = nvu; }      // 防御：出参异常时不越读',
     'if (cw > nvu) { cw = nvu; }      // 防御：出参异常不越读'),
    ('if (cw == 0u) { continue; }      // 无候选 ⇒ 写回恒为空，与基链逐位同结果',
     'if (cw == 0u) { continue; }      // 无候选 ⇒ 与基链逐位同结果'),
    ('continue;   // 写回延到冲刷；段序 = 块升序+查询升序 ⇒ 仍是全局 j 升序',
     'continue;   // 写回延到冲刷；段序 = 块升序+查询升序 ⇒ 仍全局 j 升序'),
    ('// cw > 槽宽（r 极大的退化）：先冲刷**保证写序**，再让这一对走下面的基链。',
     '// cw > 槽宽（r 极大）：先冲刷**保证写序**，再让这一对走基链。'),
    ('// [v379] px0/px1', '// [v379] px0/px1'),
]
for a, b in reps:
    assert t.count(a) == 1, a[:50]
    t = t.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('gen patched')
