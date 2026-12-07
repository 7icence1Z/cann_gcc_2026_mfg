# -*- coding: utf-8 -*-
"""v1690-wsprobe 的等价性体检：CORE 段逐字节比对 + wsProbe 引用计数。

门禁只编 `[CORE-BEGIN]..[CORE-END]`，所以「CORE 段逐字节相同」是本包输出等价性的
唯一可本地证明的部分；入口那 17 行另算（见 NOTES.md §8）。
"""
import hashlib
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
BASE = 'ops/radius/v940-c2vec/op_kernel/radius.cpp'
NEW = 'ops/radius/v1690-wsprobe/op_kernel/radius.cpp'
HOST = 'ops/radius/v1690-wsprobe/op_host/radius.cpp'
B0 = '// ======== [CORE-BEGIN] ========'
B1 = '// ======== [CORE-END] ========'


def core(path):
    t = io.open(path, encoding='utf-8', newline='').read()
    i = t.index(B0)
    j = t.index(B1)
    seg = t[i:j + len(B1)]
    return seg, t[:i], t[j:]


for p in (BASE, NEW):
    seg, head, tail = core(p)
    print('%-38s CORE %7d B  md5=%s' % (p.split('/')[-3], len(seg.encode()),
                                        hashlib.md5(seg.encode()).hexdigest().upper()))
    print('%38s  head(tail) = %d / %d B' % ('', len(head.encode()), len(tail.encode())))

s0 = core(BASE)[0]
s1 = core(NEW)[0]
print('\nCORE 段逐字节相同: %s' % (s0 == s1))

for p, label in ((NEW, 'kernel'), (HOST, 'host')):
    t = io.open(p, encoding='utf-8', newline='').read()
    print('%-6s 中 wsProbe 出现 %d 次' % (label, t.count('wsProbe')))
