import io, os, shutil, hashlib

R = '/workspace/run_9502'
BASE = R + '/src2646f16'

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

dst = R + '/src2648top'
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(BASE, dst)
p = dst + '/op_kernel/radius.cpp'
s = rd(p)
s = rep(s, """    uint32_t tvN;
    uint32_t tvM;""",
        """    if (tiling == nullptr) { return; }   // [v2648top] whole-kernel entry floor probe
    uint32_t tvN;
    uint32_t tvM;""", 'top')
wr(p, s)
b = io.open(p, 'rb').read()
print('top', len(b), 'crlf', b.count(b'\r\n'), hashlib.md5(b).hexdigest())
