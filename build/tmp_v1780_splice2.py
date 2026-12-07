# -*- coding: utf-8 -*-
# 用 build/tmp_v1780_block3.txt 替换 clean 内核里 1560..1879 行（常量 + TileFlush + QueryOld + XStrip）。
import io, hashlib, sys

CLEAN = r'build\tmp_v1780_kernel_clean.cpp'
BLOCK = r'build\tmp_v1780_block3.txt'
DST   = r'ops\radius\v1780-c4-xstrip-sort\op_kernel\radius.cpp'

t = io.open(CLEAN, encoding='utf-8', newline='').read()
b = io.open(BLOCK, encoding='utf-8', newline='').read()
L = t.split('\n')
assert 'v1780 \u00b7 \u672c\u5305\u552f\u4e00\u673a\u5236\u53d8\u91cf' in L[1559], L[1559]
assert L[1878].startswith('}'), L[1878]
assert L[1880].startswith('template<int DD>'), L[1880]
assert 'RadiusCellExact' in L[1881], L[1881]
b = b.rstrip('\n')
new = L[:1559] + b.split('\n') + L[1879:]
out = '\n'.join(new)
if not out.endswith('\n'):
    out += '\n'
io.open(DST, 'w', encoding='utf-8', newline='\n').write(out)
print('bytes', len(out.encode('utf-8')))
print('lines', out.count('\n'))
print('crlf', out.count('\r\n'))
ctrl = [c for c in out if ord(c) < 0x20 and c not in '\n\t']
print('ctrl', len(ctrl))
print('md5', hashlib.md5(out.encode('utf-8')).hexdigest().upper())
# 关键符号只出现一次
for s in ['static constexpr int XS_N', 'static constexpr int XS_CAP', 'static constexpr int XS_HMAX',
          'RadiusCellTileFlush', 'RadiusCellQueryOld', 'RadiusCellXStrip']:
    print(s, '->', out.count(s))
# 禁止 (float)(unsigned) 形态
import re
bad = re.findall(r'\(float\)\s*\(\s*(?:uint32_t|uint64_t|unsigned)', out)
print('bad_casts', len(bad))
