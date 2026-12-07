# -*- coding: utf-8 -*-
"""给 NOTES.md 补一句：v2386_abl.py 已加拒绝覆盖保护。"""
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2386-c4aos\NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
old = '都会**覆盖**本包的 `op_kernel/radius.cpp`；'
new = '都会**覆盖**本包的 `op_kernel/radius.cpp`（后者已加"拒绝覆盖交付态"的保护）；'
assert t.count(old) == 1, t.count(old)
t = t.replace(old, new)
assert t.count('\r') == 0
io.open(P, 'w', encoding='utf-8', newline='').write(t)

b = io.open(P, 'rb').read()
s = b.decode('utf-8')
print('NOTES %d B  CRLF=%d  BOM=%s  FFFD=%d  ctrl=%d'
      % (len(b), b.count(b'\r\n'), b[:3] == b'\xef\xbb\xbf', s.count('\ufffd'),
         sum(1 for c in s if ord(c) < 32 and c not in '\n\t')))
