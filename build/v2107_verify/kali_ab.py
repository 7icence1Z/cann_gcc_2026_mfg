# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\build\v2107_verify')
import harness as H
# k%8!=0 的 560 处差异：是**父包就有**，还是本包改动 A 引入的？
#   ==> 同一驱动、同一用例，换父包内核再跑一遍（唯一判据）
hp = H.H(kernel=H.PARENT, tag='parent')
hn = H.H(tag='new')
for tag, h in (('parent-v2104', hp), ('new-v2107', hn)):
    for k in (5, 3):
        c = H.case_of('k%d' % k, 448, 75, 3, k, 6.0)
        t, e, s = h.run(c, 40)
        bad, first = H.cmp_tokens(t, H.golden(c))
        su = s['sum'] or {}
        print('%-12s k=%-2d mismatch=%-4d ok=%d/%d nq=%d' % (tag, k, bad, su.get('ok', -1), su.get('core', -1), su.get('nq', -1)))
