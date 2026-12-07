# -*- coding: utf-8 -*-
import io, os, subprocess, sys, re
sys.stdout.reconfigure(encoding='utf-8')
tu = r'D:\cann_gcc_2026_mfg\build\v2107_verify\_out\_tu_new_us4.cpp'
p = subprocess.run([r'C:\mingw64\bin\g++.exe','-O2','-std=c++17','-w','-fsyntax-only',tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
allerr = (p.stdout or '') + (p.stderr or '')
lines = [l for l in allerr.split('\n') if 'error:' in l]
print('rc', p.returncode, 'errors', len(lines))
seen = set()
for l in lines:
    m = re.search(r"error: (.*)", l)
    s = m.group(1)[:150] if m else l[:150]
    loc = l.split(':')[1] if l.count(':') >= 3 else '?'
    key = s
    print('%-6s %s' % (loc, s))
