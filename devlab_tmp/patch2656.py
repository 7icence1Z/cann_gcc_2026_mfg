import io, os, shutil, hashlib, sys

BASE = sys.argv[1] if len(sys.argv) > 1 else '/workspace/run_9502/src2648wb'
R = sys.argv[2] if len(sys.argv) > 2 else '/workspace/run_9502'


def rd(p):
    return io.open(p, encoding='utf8', newline='').read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf8', newline='\n') as f:
        f.write(s)


def rep(s, old, new, tag, cnt=1):
    n = s.count(old)
    if n != cnt:
        raise SystemExit('FAIL %s count=%d want=%d' % (tag, n, cnt))
    return s.replace(old, new)


def mk(tag, subs):
    dst = R + '/src' + tag
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(BASE, dst)
    p = dst + '/op_kernel/radius.cpp'
    s = rd(p)
    for tag2, old, new, c in subs:
        s = rep(s, old, new, tag2, c)
    wr(p, s)
    b = io.open(p, 'rb').read()
    print(tag, len(b), 'crlf', b.count(b'\r\n'), hashlib.md5(b).hexdigest())


# ---- 2656qva: price [Duplicate x2 + 5 vector ops + CompareScalar + GatherMask + rsv V->S]
mk('2656qva', [('qva',
    """    int32_t got = (int32_t)rsv;
    if (got > kk) { got = kk; }""",
    """    int32_t got = (int32_t)rsv;
    if (got > kk) { got = kk; }
    if (got >= 0) { return got; }   // [v2656qva] post-gather probe""", 1)])

# ---- 2656norow: keep QVec+QEsc, drop the row write (Stage+Flush) entirely
mk('2656norow', [
    ('stage', """                RadiusCubRowStage(u, a, (int64_t)qj, cnt, bqn);""",
     """                if (cnt < 0) { RadiusCubRowStage(u, a, (int64_t)qj, cnt, bqn); }""", 1),
    ('fl1', """                if (bqn >= bmax) { RadiusCubRowFlush(u, a, bq, bqn); bqn = 0; }""",
     """                if (bqn >= bmax) { bqn = 0; }""", 1),
    ('fl2', """            if (bqn > 0) { RadiusCubRowFlush(u, a, bq, bqn); }""",
     """            if (bqn > 0) { bqn = 0; }""", 1),
])
