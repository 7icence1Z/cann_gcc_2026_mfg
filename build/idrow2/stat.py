import hashlib, io, os

PKG = 'ops/radius/v1710-idrow2'
p = PKG + '/op_kernel/radius.cpp'
d = io.open(p, 'rb').read()
print('radius.cpp bytes =', len(d), '(%.1f KB)' % (len(d) / 1024.0))
print('radius.cpp md5   =', hashlib.md5(d).hexdigest().upper())
print('crlf =', d.count(b'\r\n'), ' lines =', d.count(b'\n'))
print('PRINTF =', b'PRINTF' in d, ' getenv =', b'getenv' in d)
tot = 0
files = []
for r, _, ff in os.walk(PKG):
    for f in ff:
        fp = os.path.join(r, f)
        n = os.path.getsize(fp)
        tot += n
        files.append((os.path.relpath(fp, PKG), n, hashlib.md5(io.open(fp, 'rb').read()).hexdigest().upper()))
for rel, n, m in sorted(files):
    print('  %-28s %8d  %s' % (rel, n, m))
print('files =', len(files), ' pkg_bytes =', tot, '(%.1f KB)' % (tot / 1024.0))
