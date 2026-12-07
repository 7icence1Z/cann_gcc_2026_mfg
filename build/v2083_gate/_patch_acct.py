# -*- coding: utf-8 -*-
# 给 gate_v2083_us4.py 加「核账」两列 + 断言（AGENTS §9 ⑳）：
#   hit + fb + skip == bn（每核三种结局之一）且 Σnq == m（进臂的核把全部查询都算过）。
import io

p = 'build/v2083_gate/gate_v2083_us4.py'
s = io.open(p, encoding='utf-8').read()

old = """            nbad += 0 if ok else 1
            nhit += hit
            nmulti += multi
            log('%-22s %-7s %-8s %-7s %-6d %-5d %-5d %-5d %s' %
                (name, kd, rBG, astr, hit, fb, multi, bn, note))"""
new = """            if not acct:
                ok = False
                note += ' ❌ 核账不平（hit+fb+skip=%d≠%d 或 sum(nq)=%d≠m=%d）' % (
                    hit + fb + sk, bn, q, m_)
            nbad += 0 if ok else 1
            nhit += hit
            nmulti += multi
            log('%-22s %-7s %-8s %-7s %-6d %-5d %-5d %5d/%-5d %-5d %s' %
                (name, kd, rBG, astr, hit, fb, multi, q, m_, bn, note))"""
assert old in s, 'anchor row'
s = s.replace(old, new, 1)

old2 = """    log('%-22s %-7s %-8s %-7s %-6s %-5s %-5s %-5s %s' %
        ('case', 'kind', 'B==G', 'A==G', 'hit', 'fb', 'multi', 'bn', 'note'))"""
new2 = """    log('%-22s %-7s %-8s %-7s %-6s %-5s %-5s %-9s %-5s %s' %
        ('case', 'kind', 'B==G', 'A==G', 'hit', 'fb', 'multi', 'q/m', 'bn', 'note'))"""
assert old2 in s, 'anchor head'
s = s.replace(old2, new2, 1)

old3 = """    log('汇总：hit 合计 %d 核次；multi 插桩合计 %d 核次；不合格 %d 条' % (nhit, nmulti, nbad))"""
new3 = """    log('汇总：hit 合计 %d 核次；multi 插桩合计 %d 核次；不合格 %d 条'
        '（每行 hit+fb+skip 已核平 = bn，进臂核 sum(nq) == m）' % (nhit, nmulti, nbad))"""
assert old3 in s, 'anchor sum'
s = s.replace(old3, new3, 1)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched gate_v2083_us4.py')
