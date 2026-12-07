import io, os, shutil, hashlib, sys

BASE = sys.argv[1] if len(sys.argv) > 1 else '/workspace/run_9502/src2646f16'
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


# Bisect the ~10 us gap between "tiling read done" (top3 = 16.8 us) and
# "cells arm body" (entry = 27.2 us).
#   top2  kernel entry            -> pre-Process floor
#   top3  after 6-word tiling read
#   top4  after op.Init(...)      -> + tiling_data build + KernelRadius ctor + Init
#   top5  after op.SetTiling(...) -> + 568 B struct copy
#   entry inside RadiusCellUB2D   -> + Process gates/dispatch/UB tensors
def mk(tag, old, new):
    dst = R + '/src' + tag
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(BASE, dst)
    p = dst + '/op_kernel/radius.cpp'
    s = rd(p)
    s = rep(s, old, new, tag)
    wr(p, s)
    b = io.open(p, 'rb').read()
    print(tag, len(b), 'crlf', b.count(b'\r\n'), hashlib.md5(b).hexdigest())


mk('2652top4', """    op.Init(x, y, ptr_x, ptr_y, out);
    op.SetTiling(tiling_data);""",
   """    op.Init(x, y, ptr_x, ptr_y, out);
    if (tiling != nullptr) { return; }   // [2652top4] post-Init probe
    op.SetTiling(tiling_data);""")

mk('2652top5', """    op.SetTiling(tiling_data);
    op.Process();""",
   """    op.SetTiling(tiling_data);
    if (tiling != nullptr) { return; }   // [2652top5] post-SetTiling probe
    op.Process();""")
