import hashlib
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2503-t0c1')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2514-t0clean')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns('.git', '__pycache__'))

KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = open(KP, 'rb').read().decode('utf-8')
t = raw.replace('\r\n', '\n')
lines = t.split('\n')

# 找 v2503 的探针行：a.o0[0] = ...
idx = [i for i, l in enumerate(lines) if 'a.o0[0]' in l]
print('probe lines:', [(i + 1, lines[i].strip()[:90]) for i in idx])
assert len(idx) == 1, 'expected exactly one probe line'
i0 = idx[0]

old = lines[i0]
new = old.replace('a.o0[0]', 'a.o0[GetBlockIdx()]')
lines[i0] = new

out = '\n'.join(lines)
open(KP, 'wb').write(out.encode('utf-8'))

b = open(KP, 'rb').read()
s = b.decode('utf-8')
crlf = s.count('\r\n')
cr = s.count('\r') - crlf
ctrl = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('--- self-check ---')
print('bytes %d  lines %d' % (len(b), s.count('\n')))
print('crlf %d  bare-cr %d  ctrl %d  fffd %d' % (crlf, cr, len(ctrl), s.count('\ufffd')))
print('md5 %s' % hashlib.md5(b).hexdigest())
assert crlf == 0 and cr == 0 and len(ctrl) == 0 and s.count('\ufffd') == 0

print('OLD |', old.strip())
print('NEW |', new.strip())
for i in range(i0 - 4, i0 + 4):
    print('%5d | %s' % (i + 1, lines[i][:140]))

tot = sum(os.path.getsize(os.path.join(r_, f)) for r_, _, fs in os.walk(DST) for f in fs)
print('package total %d B' % tot)
