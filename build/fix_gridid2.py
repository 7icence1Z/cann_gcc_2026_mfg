# -*- coding: utf-8 -*-
# 修正：Sub(张量,张量,标量,count) 这个重载不存在，标量形式一律用 Adds(dst,src,-标量,count)。
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
for old, new in [
        ('        Sub(tA, ddx, mnx, cnt);', '        Adds(tA, ddx, -mnx, cnt);'),
        ('        Sub(tB, ddy, mny, cnt);', '        Adds(tB, ddy, -mny, cnt);'),
        ('        Sub(tA, qLx, X0, nqc);', '        Adds(tA, qLx, -X0, nqc);'),
        ('        Sub(tB, qLy, Y0, nqc);', '        Adds(tB, qLy, -Y0, nqc);')]:
    assert s.count(old) == 1, (s.count(old), old)
    s = s.replace(old, new, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('sub->adds ok, %d B' % len(s.encode()))
