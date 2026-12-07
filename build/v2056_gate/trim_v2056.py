# -*- coding: utf-8 -*-
# v2056 体积压降：只删**纯注释行块**（历史血统叙述），不动任何代码行。
# 依据：4 文件总和必须 < 392000 B（AGENTS §3 同款门），本包现值 405146 ⇒ 需砍 ~16.2 KB。
# 行号取自 trim 前的一次全量扫描（block>=800B，降序删除以免位移）。
import io, sys, hashlib

P = 'ops/radius/v2056-csr-halo2d/op_kernel/radius.cpp'
RNG = [(80, 108), (851, 868), (970, 983), (1391, 1405), (2484, 2497),
       (2718, 2732), (2872, 2887), (3612, 3625), (3968, 3983), (5527, 5540)]

raw = io.open(P, encoding='utf-8', newline='').read()
lines = raw.split('\n')
before = len(raw.encode('utf-8'))
md5b = hashlib.md5(raw.encode('utf-8')).hexdigest()

# 安全校验：待删行必须全是空行或整行注释，且不得有行尾反斜杠续行
for a, z in RNG:
    for t in range(a - 1, z):
        s = lines[t].strip()
        assert s == '' or s.startswith('//'), 'L%d 不是纯注释' % (t + 1)
        assert not lines[t].rstrip().endswith('\\'), 'L%d 有续行反斜杠' % (t + 1)

for a, z in sorted(RNG, reverse=True):
    del lines[a - 1:z]

out = '\n'.join(lines)
assert '\r\n' not in out and '\r' not in out
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)

after = len(out.encode('utf-8'))
tot4 = 18571 + 1562 + 3430 + after
print('kernel  %d -> %d  (-%d)' % (before, after, before - after))
print('md5     %s -> %s' % (md5b, hashlib.md5(out.encode('utf-8')).hexdigest()))
print('4file   %d  (limit 392000, %.0f B headroom)' % (tot4, 392000 - tot4))
print('CRLF    %d   lines %d' % (out.count('\r\n'), out.count('\n')))
