import io, os, shutil, hashlib, sys

BASE = sys.argv[1] if len(sys.argv) > 1 else '/workspace/run_9502/src2648wb'
R = sys.argv[2] if len(sys.argv) > 2 else '/workspace/run_9502'


def rd(p):
    return io.open(p, encoding='utf8', newline='').read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf8', newline='\n') as f:
        f.write(s)


def rep(s, old, new, tag):
    n = s.count(old)
    if n != 1:
        raise SystemExit('FAIL %s count=%d' % (tag, n))
    return s.replace(old, new, 1)


# |A/B| which arm do c3 / c4 / c6 actually run?
#   RadiusCub2DOn = false  => cells arm is skipped, every cell falls back to
#   RadiusGlobalCSR.  Identical bytes otherwise.  Three readings per cell tell us
#   whether the cells arm is a win / a loss / never taken on that fixture.
dst = R + '/src2653nocells'
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(BASE, dst)
p = dst + '/op_kernel/radius.cpp'
s = rd(p)
s = rep(s, 'static constexpr bool RadiusCub2DOn = true;',
        'static constexpr bool RadiusCub2DOn = false;', 'nocells')
wr(p, s)
b = io.open(p, 'rb').read()
print('nocells', len(b), 'crlf', b.count(b'\r\n'), hashlib.md5(b).hexdigest())
