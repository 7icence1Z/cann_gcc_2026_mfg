# -*- coding: utf-8 -*-
"""在指定布局下把同一个 exe 连跑 N 次，看读数是否本身就不稳（UB）还是稳定可复现。"""
import hashlib
import io
import os
import subprocess
import sys

MINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_abi')
exe = sys.argv[1]
caselen = int(sys.argv[2]) if len(sys.argv) > 2 else 60
outlen = int(sys.argv[3]) if len(sys.argv) > 3 else 6
reps = int(sys.argv[4]) if len(sys.argv) > 4 else 4

base = io.open(os.path.join(MINE, 'case.txt'), 'rb').read()
cp = os.path.join(MINE, 'S%d_%s.txt' % (caselen, 'c' * max(0, caselen - 8)))
io.open(cp, 'wb').write(base)
op = os.path.join(MINE, 'S%d_%s.txt' % (outlen, 'o' * max(0, outlen - 8)))
hs = []
for i in range(reps):
    p = subprocess.run([exe, cp, op, '1', '40', '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        hs.append('CRASH')
        continue
    hs.append(hashlib.md5(io.open(op, 'rb').read()).hexdigest()[:8])
print('%s  case(%d) out(%d)  %d 次：%s' % (os.path.basename(exe), caselen, outlen, reps, ' '.join(hs)))
