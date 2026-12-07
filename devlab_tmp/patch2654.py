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


# v2654tab : return right after the per-core candidate-table build, i.e.
#   fixed = [gates + 32 samples + gx/gy + table loop]  and
#   tail  = [query chunk loop / cells body]
# Pairs with wb (full body) to split the ~9/26/34 us "fixed" cost of c6/c3/c4.
dst = R + '/src2654tab'
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(BASE, dst)
p = dst + '/op_kernel/radius.cpp'
s = rd(p)
s = rep(s, """        const int32_t alx = (nx + 63) & ~63;""",
        """        const int32_t alx = (nx + 63) & ~63;
        if (nx >= 0) { return true; }   // [v2654tab] post-table-build probe""", 'tab')
wr(p, s)
b = io.open(p, 'rb').read()
print('tab', len(b), 'crlf', b.count(b'\r\n'), hashlib.md5(b).hexdigest())
