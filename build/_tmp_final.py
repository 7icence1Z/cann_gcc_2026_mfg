import hashlib, io, os
def st(pkg, paths):
    tot = 0; rows = []
    for rel in paths:
        p = os.path.join('ops/radius', pkg, rel)
        b = io.open(p,'rb').read(); tot += len(b)
        rows.append((rel, len(b), hashlib.md5(b).hexdigest().upper(), b.count(b'\r\n')))
    kt = io.open(os.path.join('ops/radius', pkg, 'op_kernel/radius.cpp'),'r',encoding='utf-8',newline='').read()
    print('== %s ==' % pkg)
    for r in rows: print('  %-30s %7d B  %s  CRLF=%d' % r)
    print('  四文件(op_*) = %d B ｜ 全包(含 NOTES) = %d B ｜ 限 390000 余 %d'
          % (sum(r[1] for r in rows if r[0].startswith('op_')), tot, 390000-tot))
    print('  PIPE_ALL=%d  Gather(=%d  GatherMask(=%d  |  Gather(cS[=%d  GatherMask(cS[=%d'
          % (kt.count('PIPE_ALL'), kt.count('Gather('), kt.count('GatherMask('),
             kt.count('Gather(cS['), kt.count('GatherMask(cS[')))
    for bad in ('PRINTF','getenv','K_MAX_SHAPE_DIM'):
        assert bad not in kt, bad
    assert all(r[3]==0 for r in rows)
    return tot

P = ['op_kernel/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h','op_host/radius.cpp','NOTES.md']
for pkg in ('v2251-us4-noh5','v2251b-us4-h3off','v2256-us4-tb8'):
    st(pkg, P); print()
