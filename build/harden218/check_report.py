#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_report.py —— REPORT.md 体检：LF-only、无控制字符、无 diffuse 笔误、行数/字节。"""
import io
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

P = r'D:\cann_gcc_2026_mfg\build\harden218\REPORT.md'
data = io.open(P, 'rb').read()
txt = data.decode('utf-8')
print('bytes =', len(data))
print('LF    =', txt.count('\n'))
print('CRLF  =', data.count(b'\r\n'), '  bare CR =', data.count(b'\r') - data.count(b'\r\n'))
bad = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
print('ctrl  =', [hex(ord(c)) for c in bad])
for tok in ('```diffuse', '` `', '  '):
    pass
print('diffuse typo =', txt.count('```diffuse'))
for i, ln in enumerate(txt.split('\n'), 1):
    if ln.startswith('```') and ln not in ('```', '```diff', '```python', '```c', '```cpp'):
        print('  fence L%d: %r' % (i, ln))
print('ends with newline =', txt.endswith('\n'))
