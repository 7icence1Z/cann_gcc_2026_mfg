import hashlib, os

pairs = [
    ('op_kernel/radius.cpp',),
    ('op_host/radius.cpp',),
    ('op_kernel/radius_tiling.h',),
    ('op_kernel/tiling_key_radius.h',),
]
base = 'ops/radius/v325-multiplex'
new = 'ops/radius/v326-vecgate'
for (rel,) in pairs:
    a = os.path.join(base, rel)
    b = os.path.join(new, rel)
    da = open(a, 'rb').read()
    db = open(b, 'rb').read()
    same = 'SAME' if da == db else 'DIFF'
    print('%-34s %-8s %7d %7d  %s..  %s..' % (
        rel, same, len(da), len(db),
        hashlib.md5(da).hexdigest()[:8], hashlib.md5(db).hexdigest()[:8]))
    print('    crlf a=%d b=%d' % (da.count(b'\r\n'), db.count(b'\r\n')))
