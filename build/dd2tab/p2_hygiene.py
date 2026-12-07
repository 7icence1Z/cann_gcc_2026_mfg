import io, hashlib, os, re, subprocess, sys

PKG = r'ops\radius\v2563-dd2tab'
FILES = [r'op_kernel\radius.cpp', r'op_host\radius.cpp', r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h']

tot = 0
for f in FILES:
    p = os.path.join(PKG, f)
    b = open(p, 'rb').read()
    t = io.open(p, encoding='utf-8', newline='').read()
    tot += len(b)
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('%s | %d B | md5=%s | CRLF=%d | FFFD=%d | ctrl=%d | lines=%d' % (
        f, len(b), hashlib.md5(b).hexdigest().upper(), b.count(b'\r\n'), t.count('\ufffd'), len(ctrl), t.count('\n') + 1))
print('FOUR-FILE TOTAL = %d B ; hard cap 399360 ; margin %d B ; 390KiB=399360' % (tot, 399360 - tot))
print('sum-of-files < 405504(396KB)?', tot < 405504)

# host: workspace / printf / getenv
h = io.open(os.path.join(PKG, r'op_host\radius.cpp'), encoding='utf-8', newline='').read()
k = io.open(os.path.join(PKG, r'op_kernel\radius.cpp'), encoding='utf-8', newline='').read()
for name, txt in [('host', h), ('kernel', k)]:
    print('%s: PRINTF=%d getenv=%d' % (name, txt.count('PRINTF'), txt.count('getenv')))
for m in re.finditer(r'GetWorkspaceSizes?\([^;]*;[^\n]*\n[^\n]*', h):
    print('WS>', m.group(0).replace('\n', ' \\n '))
print('brace balance host:', h.count('{') - h.count('}'), ' kernel:', k.count('{') - k.count('}'))
print('cap rule occurrences host:', h.count('cap > 12'))

# cap rule diff vs v2561 host
import difflib
p1 = io.open(r'ops\radius\v2561-nettab\op_host\radius.cpp', encoding='utf-8', newline='').read().split('\n')
p2 = h.split('\n')
d = list(difflib.unified_diff(p1, p2, 'v2561_host', 'v2563_host', n=2, lineterm=''))
print('---- host unified diff (%d lines) ----' % len(d))
print('\n'.join(d))
