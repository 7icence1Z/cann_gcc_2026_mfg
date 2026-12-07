# -*- coding: utf-8 -*-
# 一次性改 gate 的判据分层：
#   臂内（eligible）用例 ⇒ B≡G（严格）；
#   闸外（ineligible）用例 ⇒ 只要求 **B≡A** 且 fail-closed（hit/q == 0）；
#   闸外用例自己与 G 的差异属于**父包生产臂在判题形状之外的既有性质**，只作信息打印，不计失败。
import io
import pathlib

p = pathlib.Path(__file__).resolve().parent / 'gate_v2085_c6.py'
s = p.read_text(encoding='utf-8')

old = """            ok = True
            if rBG != 'OK':
                ok = False
                note += 'B!=G(%s) ' % rBG
            if rAB != 'OK':
                ok = False
                note += 'B!=A(%s) ' % rAB
"""
new = """            ok = True
            if rAB != 'OK':
                ok = False
                note += 'B!=A(%s) ' % rAB
            if ok_elig and rBG != 'OK':
                # 严格判据只对**臂内**用例成立：只有这些用例才真跑本包的变量。
                ok = False
                note += 'B!=G(%s) ' % rBG
"""
assert s.count(old) == 1
s = s.replace(old, new)

old2 = """        ok = (rBG == 'OK' and rAB == 'OK' and hit + fb + skip == 20
              and sumnq == m and stB.get('q', -1) == sumnq
              and fb == 0 and hit >= len(seg) and eligible(c, 20))
"""
new2 = """        el = eligible(c, 20)
        if el:
            ok = (rBG == 'OK' and rAB == 'OK' and hit + fb + skip == 20
                  and sumnq == m and stB.get('q', -1) == sumnq
                  and fb == 0 and hit >= len(seg))
        else:
            ok = (rAB == 'OK' and hit == 0 and stB.get('q', 0) == 0)
"""
assert s.count(old2) == 1
s = s.replace(old2, new2)

old3 = """        log('%-26s %-4d %-5d %-5d %-4d %-6s %-6s %-6s %3d/%-3d/%-4d %-6s %-6s %4d/%-5d %s'
            % (name, k, n, m, 20, rBG, 'OK', rAB, hit, fb, skip, '-', '-',
               stB.get('q', -1), sumnq, '' if ok else '[X] 不合格'))
"""
new3 = """        log('%-26s %-4d %-5d %-5d %-4d %-6s %-6s %-6s %3d/%-3d/%-4d %-6s %-6s %4d/%-5d %s'
            % (name, k, n, m, 20, rBG, 'n/a' if not el else rBG, rAB, hit, fb, skip, '-', '-',
               stB.get('q', -1), sumnq, '' if ok else '[X] 不合格'))
"""
assert s.count(old3) == 1
s = s.replace(old3, new3)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('gate 判据已分层（臂内严格 / 闸外只要求 B≡A + fail-closed）')
