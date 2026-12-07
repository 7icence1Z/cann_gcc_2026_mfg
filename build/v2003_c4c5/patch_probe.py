# -*- coding: utf-8 -*-
import io

p = 'build/v2003_c4c5/xband_pc.py'
s = io.open(p, encoding='utf-8').read()

a = "WIDE = any(a == '--wide' for a in ARGS)"
b = "NOPACK = any(a == '--nopack' for a in ARGS)"
assert s.count(a) == 1
s = s.replace(a, b)

a = "        '#define V2003_XBAND_DBG 1' if stat else '',\n"
assert s.count(a) == 1, s.count(a)
s = s.replace(a, '')

a = "        '#define V2003_XBAND_WIDE 1' if WIDE else '',"
b = "        '#define V2003_XBAND_NOPACK 1' if NOPACK else '',"
assert s.count(a) == 1
s = s.replace(a, b)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('probe patched')
