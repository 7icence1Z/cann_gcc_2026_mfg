# -*- coding: utf-8 -*-
"""Index top-level function bodies in a radius.cpp for narrow-op inventory."""
import re, sys, io

PKG = sys.argv[1] if len(sys.argv) > 1 else 'ops/radius/v2202-c5-cidfold'
path = PKG + '/op_kernel/radius.cpp'
lines = io.open(path, encoding='utf-8', errors='replace').read().split('\n')
print('lines', len(lines))

# find lines that look like a function definition: name(...) followed by { possibly next lines
pat = re.compile(r'^([A-Za-z_][\w:<>,\s\*&]*?)\s+([A-Za-z_]\w*)\s*\(')
decls = []
for i, l in enumerate(lines):
    s = l.strip()
    if not s or s.startswith('//') or s.startswith('*') or s.startswith('#'):
        continue
    m = re.match(r'^(?:template\s*<[^>]*>\s*)?(?:__aicore__\s+)?(?:__attribute__\(\([^)]*\)\)\s*)?(?:inline\s+)?(?:static\s+)?([A-Za-z_][\w:<>,\s\*&]*?)\s*\b([A-Za-z_]\w*)\s*\(', s)
    if m and m.group(1).strip() not in ('if', 'for', 'while', 'return', 'else'):
        # find opening brace within next 6 lines
        for j in range(i, min(i + 8, len(lines))):
            if '{' in lines[j]:
                decls.append((i + 1, m.group(2), m.group(1).strip(), j + 1))
                break

for d in decls:
    print('%5d  %-28s %s  (brace %d)' % (d[0], d[1], d[2][:40], d[3]))
