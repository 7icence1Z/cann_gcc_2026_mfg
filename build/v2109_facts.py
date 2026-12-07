
import hashlib, io, os
d = 'ops/radius/v2109-c5-qtail-hist2'
tot = 0
for root, _, fs in os.walk(d):
    for f in sorted(fs):
        p = os.path.join(root, f).replace('\\', '/')
        b = open(p, 'rb').read()
        tot += len(b)
        print('%-46s %8d  CR=%d  md5=%s' % (p, len(b), b.count(b'\r'), hashlib.md5(b).hexdigest()))
print('TOTAL', tot)
