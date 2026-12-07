import io, hashlib, zlib, os

def _find_root(d):
    # walk up until we see FACTS.md (robust against the off-by-one that bit us before)
    while True:
        if os.path.exists(os.path.join(d, 'FACTS.md')):
            return d
        p = os.path.dirname(d)
        if p == d:
            raise SystemExit('root not found')
        d = p


ROOT = _find_root(os.path.dirname(os.path.abspath(__file__)))


def rd(rel):
    return io.open(os.path.join(ROOT, rel), 'rb').read()


def stat(name, d):
    t = d.decode('utf-8')
    bad = [c for c in t if ord(c) < 0x20 and c not in u'\n\t']
    print(u'%-6s %7d B  md5 %s  crc %08X  CRLF=%d loneCR=%d ctrl=%d (float)(n=%d) lines=%d' % (
        name, len(d), hashlib.md5(d).hexdigest().upper(), zlib.crc32(d),
        d.count(b'\r\n'), d.count(b'\r') - d.count(b'\r\n'), len(bad),
        t.count(u'(float)('), t.count(u'\n')))


a = rd('ops/radius/v940-c2vec/op_kernel/radius.cpp')
b = rd('ops/radius/v1031-netdel/op_kernel/radius.cpp')
stat('v940', a)
stat('v1031', b)
print(u'net kernel %+d B' % (len(b) - len(a)))

print(u'')
print(u'=== host / headers ===')
for f in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h', 'NOTES.md'):
    pa = os.path.join(ROOT, 'ops/radius/v940-c2vec', f)
    pb = os.path.join(ROOT, 'ops/radius/v1031-netdel', f)
    da = io.open(pa, 'rb').read() if os.path.exists(pa) else b''
    db = io.open(pb, 'rb').read() if os.path.exists(pb) else b''
    same = (da == db)
    print(u'%-28s v940 %s  v1031 %s  %s' % (
        f,
        ('%d B' % len(da)) if da else 'MISSING',
        ('%d B' % len(db)) if db else 'MISSING',
        u'SAME' if same else u'DIFF %+d' % (len(db) - len(da))))

print(u'')
print(u'=== source total ===')
tot = 0
for f in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    tot += len(rd('ops/radius/v1031-netdel/' + f))
print(u'4-file total v1031 = %d B  (limit 400896, headroom %d)' % (tot, 400896 - tot))
tot0 = 0
for f in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    tot0 += len(rd('ops/radius/v940-c2vec/' + f))
print(u'4-file total v940  = %d B' % tot0)

print(u'')
print(u'=== barrier / PipeBarrier census (NET deletes one) ===')
ta = a.decode('utf-8')
tb = b.decode('utf-8')
for nm, t in ((u'v940', ta), (u'v1031', tb)):
    print(u'%-6s PipeBarrier<PIPE_V>=%d  PipeBarrier<PIPE_ALL>=%d  SetFlag=%d  WaitFlag=%d  PipeBarrier<total>=%d' % (
        nm, t.count(u'PipeBarrier<PIPE_V>'), t.count(u'PipeBarrier<PIPE_ALL>'),
        t.count(u'SetFlag'), t.count(u'WaitFlag'), t.count(u'PipeBarrier<')))
