# -*- coding: utf-8 -*-
# 回滚 fix_halfopen 的谓词改动：恢复 Mins(下界)+Maxs(上界) & EQ 0。
#   [教训] Mins(v-lo,0)+Mins(v-hi,0) < 0 <=> (v<lo)||(v<hi) <=> v<hi，不是半开区间。
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
subs = [
    ('        Adds(tB, ddx, -qx1, cnt); Mins(tB, tB, 0.0f, cnt);',
     '        Adds(tB, ddx, -qx1, cnt); Maxs(tB, tB, 0.0f, cnt);'),
    ('        Adds(tB, ddy, -qy1, cnt); Mins(tB, tB, 0.0f, cnt);',
     '        Adds(tB, ddy, -qy1, cnt); Maxs(tB, tB, 0.0f, cnt);'),
    ('        CompareScalar(u.msk, tA, 0.0f, CMPMODE::LT, (uint32_t)cnt);',
     '        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)cnt);'),
    ('        Adds(tB, qLx, -cx1, nqc); Mins(tB, tB, 0.0f, nqc);',
     '        Adds(tB, qLx, -cx1, nqc); Maxs(tB, tB, 0.0f, nqc);'),
    ('        Adds(tB, qLy, -cy1, nqc); Mins(tB, tB, 0.0f, nqc);',
     '        Adds(tB, qLy, -cy1, nqc); Maxs(tB, tB, 0.0f, nqc);'),
    ('        CompareScalar(u.msk, tA, 0.0f, CMPMODE::LT, (uint32_t)nqc);',
     '        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)nqc);'),
]
for old, new in subs:
    assert s.count(old) == 1, (s.count(old), old)
    s = s.replace(old, new, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('inclusive restored, %d B' % len(s.encode()))
