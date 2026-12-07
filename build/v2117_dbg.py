# -*- coding: utf-8 -*-
import io, re, sys
sys.stdout.reconfigure(encoding='utf-8')
t = io.open('ops/radius/v2117-c4-2x-stage3/op_kernel/radius.cpp', encoding='utf-8', newline='').read()
src = t[t.index('struct RadiusCsrUB {'):]
print('ends at', src.index('};'))
src = src[:src.index('};')]
print('slice lines =', src.count('\n'))
ns = {}
for m in re.finditer(r'static constexpr int (\w+)\s*=\s*(.+?);', src):
    e = re.sub(r'\bDD\b', '2', m.group(2))
    e = re.sub(r'\(([^()]*)\)\s*\?\s*(.+?)\s*:\s*(.+)$', r'(\2 if \1 else \3)', e)
    ns[m.group(1)] = eval(e, {'__builtins__': {}}, dict(ns))
print('ccap/pcap/nmax/oPX/oHT/ubEnd =', ns['ccap'], ns['pcap'], ns['nmax'], ns['oPX'], ns['oHT'], ns['ubEnd'])
rxs = [
  r'LocalTensor<\s*\w+\s*>\s*(\w+)\s*\{?\(?\s*TPosition::VECCALC\s*,\s*([^,]+),\s*([^)};]+)',
]
for rx in rxs:
    ms = list(re.finditer(rx, src))
    print(rx, '->', len(ms), [m.group(1) for m in ms][:6])
