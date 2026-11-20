# -*- coding: utf-8 -*-
"""补丁 2：`GatherMask(sel, ix, mk32` 实际有 6 处（每份稠密扫描 3 处：探针×2 + 主循环×1）。"""
import hashlib
import io

P = 'ops/radius/v347-densefp16/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
n = s.count('GatherMask(sel, ix, mk32')
s = s.replace('GatherMask(sel, ix, mk32', 'GatherMask(sel, ixs, mk32')
s = s.replace('\r\n', '\n')
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(s)
print('replaced %d' % n)
print('md5 %s  %d B  crlf %d' % (hashlib.md5(s.encode('utf-8')).hexdigest().upper(),
                                len(s.encode('utf-8')), s.count('\r\n')))
for tag in ('CreateVecIndex(ix,', '(uint32_t)0u', 'GatherMask(sel, ix'):
    print('leftover %-22s = %d' % (tag, s.count(tag)))
