# -*- coding: utf-8 -*-
"""把 tmp_v1780_block4.txt 换进 v1780 的 XStrip ③④⑤ 段（单遍累积压实 + 切段拷贝）。

只改 ops/radius/v1780-c4-xstrip-sort/op_kernel/radius.cpp 的 ③④⑤，其余逐字节不动。
"""
import hashlib, io, sys
sys.stdout.reconfigure(encoding='utf-8')

K = r'D:\cann_gcc_2026_mfg\ops\radius\v1780-c4-xstrip-sort\op_kernel\radius.cpp'
B4 = r'D:\cann_gcc_2026_mfg\build\tmp_v1780_block4.txt'
S_A = '    // ---- ③ 第一遍：只取计数。'
S_B = '    // ---- ⑥ 逐查询：'

src = io.open(K, encoding='utf-8', newline='').read()
blk = io.open(B4, encoding='utf-8', newline='').read()
assert '\r' not in src and '\r' not in blk, 'CRLF in input'
assert src.count(S_A) == 1, src.count(S_A)
assert src.count(S_B) == 1, src.count(S_B)
i = src.index(S_A)
j = src.index(S_B)
assert i < j
old = src[i:j]
new = src[:i] + blk + src[j:]
io.open(K, 'w', encoding='utf-8', newline='\n').write(new)

raw = io.open(K, 'rb').read()
txt = raw.decode('utf-8')
ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
print('md5        =', hashlib.md5(raw).hexdigest().upper())
print('bytes      =', len(raw))
print('lines      =', txt.count('\n'))
print('CRLF       =', raw.count(b'\r\n'))
print('ctrl       =', len(ctrl))
print('old_block  = %d B / %d lines' % (len(old.encode('utf-8')), old.count('\n')))
print('new_block  = %d B / %d lines' % (len(blk.encode('utf-8')), blk.count('\n')))
print('XStrip defs=', txt.count('inline int RadiusCellXStrip('))
print('bad casts  =', txt.count('(float)(u') + txt.count('(float)(a.'))
