# -*- coding: utf-8 -*-
"""v1612-mruler2 = v1611-mruler 只改 host 的刻度常数 M: 1000 -> 2000。
内核逐字节不动（与 v1611 同 md5），所以两发之间唯一的差别就是这一个常数。"""
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'ops' / 'radius' / 'v1611-mruler'
DST = ROOT / 'ops' / 'radius' / 'v1612-mruler2'

if DST.exists():
    raise SystemExit('destination already exists: %s' % DST)
shutil.copytree(SRC, DST)

hp = DST / 'op_host' / 'radius.cpp'
ht = hp.read_text(encoding='utf-8', newline='')
A = 'spin = (uint32_t)(((m > 0 ? m : 0) >> 9) * 1000u);'
B = 'spin = (uint32_t)(((m > 0 ? m : 0) >> 9) * 2000u);'
assert ht.count(A) == 1, 'host anchor count = %d' % ht.count(A)
ht = ht.replace(A, B)
hp.write_text(ht, encoding='utf-8', newline='\n')


def rep(tag, p):
    b = p.read_bytes()
    print('%-28s %7d B  CRLF=%d  md5 %s'
          % (tag, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest().upper()))


print('=== v1612-mruler2 ===')
rep('op_kernel/radius.cpp', DST / 'op_kernel' / 'radius.cpp')
rep('op_host/radius.cpp', hp)

k1 = hashlib.md5((SRC / 'op_kernel' / 'radius.cpp').read_bytes()).hexdigest()
k2 = hashlib.md5((DST / 'op_kernel' / 'radius.cpp').read_bytes()).hexdigest()
assert k1 == k2, 'kernel must be byte-identical to v1611'
assert (DST / 'op_host' / 'radius.cpp').read_text(encoding='utf-8').count('* 2000u') == 1
print('SELF-CHECK OK  (kernel byte-identical to v1611, host M=2000 only)')
