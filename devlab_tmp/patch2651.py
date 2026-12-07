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


# v2651top3: return right AFTER the 6-word tiling read, BEFORE KernelRadius is built.
#   top2 (kernel entry)  -> top3 (tiling read done) -> entry (cells arm body)
# splits the ~9.5 us "prologue" into (tiling GM reads) vs (Init/SetTiling/Process).
dst = R + '/src2651top3'
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(BASE, dst)
p = dst + '/op_kernel/radius.cpp'
s = rd(p)
s = rep(s, """    RadiusTilingData tiling_data;
    tiling_data.n          = tvN;""",
        """    if (tiling != nullptr) { return; }   // [v2651top3] post-tiling prologue probe
    RadiusTilingData tiling_data;
    tiling_data.n          = tvN;""", 'top3')
wr(p, s)
b = io.open(p, 'rb').read()
print('top3', len(b), 'crlf', b.count(b'\r\n'), hashlib.md5(b).hexdigest())
