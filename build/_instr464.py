# -*- coding: utf-8 -*-
"""临时探针：确认 v464 的 burst 分支在本地门禁里真的被执行（跑完必须用 mk464.py 重新生成）。"""
import io

P = 'ops/radius/v464-burstgrid/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
old = '        if (sk.burst) {\n            SetFlag<HardEvent::S_MTE3>(0);'
new = ('        if (sk.burst) {\n'
       '            { static int g_n = 0; if (g_n < 3) { ++g_n; '
       'fprintf(stderr, "[BURST] nslot=%lld sbase=%lld nq=%lld\\n", '
       '(long long)nslot, (long long)sbase, (long long)nq); } }\n'
       '            SetFlag<HardEvent::S_MTE3>(0);')
if s.count(old) != 1:
    raise SystemExit('anchor count %d' % s.count(old))
io.open(P, 'w', encoding='utf-8', newline='').write(s.replace(old, new, 1))
print('instrumented ok')
