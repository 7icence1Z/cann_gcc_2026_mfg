# -*- coding: utf-8 -*-
"""修 PowerShell here-string 把反引号+v 变成 0x0B 的老坑（AGENTS §7 1c）。"""
import io

p = r'ops\radius\v2401-c3grid\NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
bad = chr(0x0b) + '2335-us4-fma'
assert t.count(bad) == 1, t.count(bad)
t = t.replace(bad, '`v2335-us4-fma')
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
b = open(p, 'rb').read()
tt = b.decode('utf-8')
ctrl = [c for c in tt if ord(c) < 0x20 and c not in '\n\t']
print('bytes', len(b), 'CRLF', b.count(b'\r\n'), 'ctrl', len(ctrl))
