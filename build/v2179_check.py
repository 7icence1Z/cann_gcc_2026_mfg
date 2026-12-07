import hashlib, sys, os, re

PKG = 'ops/radius/v2179-c6-bisect-s3'
PARENT = 'ops/radius/v2173-c6-bisect'
FILES = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']

def info(p):
    b = open(p, 'rb').read()
    return b

tot = 0
print('file                              bytes      md5')
for f in FILES:
    b = info(os.path.join(PKG, f))
    tot += len(b)
    print('%-32s %8d  %s' % (f, len(b), hashlib.md5(b).hexdigest()))
print('SUM 4 files = %d  (<390000: %s)' % (tot, tot < 390000))

k = info(os.path.join(PKG, 'op_kernel/radius.cpp'))
kp = info(os.path.join(PARENT, 'op_kernel/radius.cpp'))
print('kernel CRLF count = %d, bare CR = %d' % (k.count(b'\r\n'), k.count(b'\r')))
ctrl = sorted({c for c in k if c < 0x20 and c not in (0x0a, 0x09)})
print('kernel control chars (excl LF/TAB) =', ctrl)
print('kernel PRINTF/getenv =', k.count(b'PRINTF'), k.count(b'getenv'))
print('parent kernel bytes %d md5 %s' % (len(kp), hashlib.md5(kp).hexdigest()))
print('kernel line count: parent %d, child %d (+%d)'
      % (kp.count(b'\n'), k.count(b'\n'), k.count(b'\n') - kp.count(b'\n')))

# hunk diff (line based)
a = kp.decode('utf-8').split('\n')
b = k.decode('utf-8').split('\n')
import difflib
ops = [x for x in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if x[0] != 'equal']
print('diff hunks =', len(ops))
for tag, i1, i2, j1, j2 in ops:
    print('  %s parent[%d:%d] -> child[%d:%d]' % (tag, i1 + 1, i2, j1 + 1, j2))
    for ln in b[j1:j2]:
        print('    + ' + ln)

# host invariants
h = info(os.path.join(PKG, 'op_host/radius.cpp')).decode('utf-8')
m = re.search(r'GetWorkspaceSizes\(1\)\[0\]\s*=\s*([^;]+);', h)
print('workspace expr =', m.group(1).strip() if m else 'NOT FOUND')
m2 = re.search(r'//\s*workspace[^\n]*', h)
print('host CRLF count =', info(os.path.join(PKG, 'op_host/radius.cpp')).count(b'\r\n'))
