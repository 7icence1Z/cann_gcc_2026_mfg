import os, hashlib
V = 'ops/radius/v2108-c6-csr-unlock'
tot = 0
for root, dirs, files in os.walk(V):
    for f in sorted(files):
        p = os.path.join(root, f)
        b = open(p, 'rb').read()
        ctrl = [c for c in b if c < 0x20 and c not in (0x0a, 0x09)]
        print('%-30s %7d CR=%d ctrl=%d bt=%d' % (os.path.relpath(p, V), len(b), b.count(b'\r\n'), len(ctrl), b.count(b'`')))
        if p.endswith(('.cpp', '.h')):
            tot += len(b)
print('TOTAL source bytes =', tot, '< 399360:', tot < 399360)
