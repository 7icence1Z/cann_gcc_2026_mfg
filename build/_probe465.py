# -*- coding: utf-8 -*-
"""临时探针：在 v465 的阶梯预铺里插 fprintf，定位 shim 里的堆损坏点。用完必须重跑 mk465.py。"""
import io

p = 'ops/radius/v465-row0dma/op_kernel/radius.cpp'
s = io.open(p, encoding='utf-8', newline='').read()

old = '        GlobalTensor<int64_t> gr0;\n        gr0.SetGlobalBuffer(a.o0);'
assert s.count(old) == 1, s.count(old)
probe1 = old + ('\n        fprintf(stderr, "PRE oR0=%u ubEnd=%u b0=%ld a0=%ld kk=%ld qper=%ld\\n",'
                ' (unsigned)oR0, (unsigned)ubEnd, (long)b0, (long)a0, (long)kk,'
                ' (long)((int64_t)R0SLOT/kk));')
s = s.replace(old, probe1)

old2 = '                DataCopyPad(gr0[st], r0[(st - w)], cp0);'
assert s.count(old2) == 1, s.count(old2)
probe2 = ('                fprintf(stderr, "PRE-DMA st=%ld en=%ld bl=%u win=%ld\\n",'
          ' (long)st, (long)en, (unsigned)cp0.blockLen, (long)win);\n'
          + old2 +
          '\n                fprintf(stderr, "PRE-OK st=%ld\\n", (long)st);')
s = s.replace(old2, probe2)

io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('probes in', len(s))
