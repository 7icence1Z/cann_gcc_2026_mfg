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


# v2655noqesc : price RadiusCubQEsc by simply not calling it.
#   NOT semantically correct (that is fine - timing probe only, verify will FAIL).
#   Answers: is the c3 per-query 3.3x anomaly the "cnt < kk => re-scan the dropped
#   table tail" escape path, or is it inside QVec itself?
dst = R + '/src2655noqesc'
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(BASE, dst)
p = dst + '/op_kernel/radius.cpp'
s = rd(p)
s = rep(s, """                if (cnt < kk) {
                    cnt = RadiusCubQEsc<FP16>(a, u, q0, q1, qj, lo0, hi0, lo1, hi1, lastJ + 1, cnt);
                }""",
        """                if (cnt < kk && lastJ == lastJ + 1) {   // [v2655noqesc] QEsc priced out (never taken)
                    cnt = RadiusCubQEsc<FP16>(a, u, q0, q1, qj, lo0, hi0, lo1, hi1, lastJ + 1, cnt);
                }""", 'noqesc')
wr(p, s)
b = io.open(p, 'rb').read()
print('noqesc', len(b), 'crlf', b.count(b'\r\n'), hashlib.md5(b).hexdigest())
