import io, os, shutil, sys, hashlib

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(ROOT, 'v2646-fp16cells')

def mkpkg(name):
    dst = os.path.join(ROOT, name)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(BASE, dst)
    return dst

def rd(p):
    return io.open(p, encoding='utf8', newline='').read()

def wr(p, s):
    with io.open(p, 'w', encoding='utf8', newline='\n') as f:
        f.write(s)

def rep(s, old, new, tag):
    n = s.count(old)
    if n != 1:
        raise SystemExit('FAIL %s: count=%d' % (tag, n))
    return s.replace(old, new, 1)

# ---------------------------------------------------------------- entry probe
d = mkpkg('v2648entry')
kp = os.path.join(d, 'op_kernel', 'radius.cpp')
s = rd(kp)
s = rep(s, """        RadiusCubUB u;

        RadiusBuildDeintMask<2>(u.dmk, (uint32_t)RADIUS_CUB_MWI);""",
        """        RadiusCubUB u;
        if (a.n >= 0) { return true; }   // [v2648entry] entry-floor probe
        RadiusBuildDeintMask<2>(u.dmk, (uint32_t)RADIUS_CUB_MWI);""", 'entry probe')
wr(kp, s)

# ------------------------------------------------------- batched write-back
d = mkpkg('v2648wb')
kp = os.path.join(d, 'op_kernel', 'radius.cpp')
s = rd(kp)

old_row = """__aicore__ inline void RadiusCubRow(RadiusCubUB &u, const RadiusCoreArgs &a, int64_t qid,
                                    int32_t cnt) {
    const int32_t kk = (int32_t)a.k;
    Duplicate(u.r32, (int32_t)-1, (uint32_t)kk);
    PipeBarrier<PIPE_V>();
    if (cnt > 0) {
        Duplicate(u.r32, (int32_t)qid, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
        const int32_t c8 = (cnt + 7) & ~7;
        if (c8 > cnt) {
            if (c8 < kk) { Duplicate(u.r32[(uint32_t)c8], (int32_t)-1, (uint32_t)(kk - c8)); }
            PipeBarrier<PIPE_V>();
            for (int32_t t = cnt; t < c8; ++t) { u.r32.SetValue((uint32_t)t, (int32_t)-1); }
        }
        PipeBarrier<PIPE_V>();
    }
    Cast(u.r64, u.r32, RoundMode::CAST_NONE, (int32_t)kk);
    Cast(u.r64b, u.hi, RoundMode::CAST_NONE, (int32_t)kk);
    PipeBarrier<PIPE_ALL>();
    GlobalTensor<int64_t> g0;
    GlobalTensor<int64_t> g1;
    g0.SetGlobalBuffer(a.o0 + qid * a.k);
    g1.SetGlobalBuffer(a.o1 + qid * a.k);
    DataCopyPad(g0, u.r64, {1, (uint32_t)(kk * 8), 0, 0, 0});
    DataCopyPad(g1, u.r64b, {1, (uint32_t)(kk * 8), 0, 0, 0});
    SetFlag<HardEvent::MTE3_V>(0);
    WaitFlag<HardEvent::MTE3_V>(0);
    PipeBarrier<PIPE_ALL>();
}"""

new_row = """// [v2648wb] stage one query row into UB slot `slot`; no GM traffic, no MTE3 wait.
__aicore__ inline void RadiusCubRowStage(RadiusCubUB &u, const RadiusCoreArgs &a, int64_t qid,
                                         int32_t cnt, int32_t slot) {
    const int32_t kk = (int32_t)a.k;
    const uint32_t off = (uint32_t)(slot * kk);
    Duplicate(u.r32, (int32_t)-1, (uint32_t)kk);
    PipeBarrier<PIPE_V>();
    if (cnt > 0) {
        Duplicate(u.r32, (int32_t)qid, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
        const int32_t c8 = (cnt + 7) & ~7;
        if (c8 > cnt) {
            if (c8 < kk) { Duplicate(u.r32[(uint32_t)c8], (int32_t)-1, (uint32_t)(kk - c8)); }
            PipeBarrier<PIPE_V>();
            for (int32_t t = cnt; t < c8; ++t) { u.r32.SetValue((uint32_t)t, (int32_t)-1); }
        }
        PipeBarrier<PIPE_V>();
    }
    Cast(u.r64[off], u.r32, RoundMode::CAST_NONE, (int32_t)kk);
    Cast(u.r64b[off], u.hi, RoundMode::CAST_NONE, (int32_t)kk);
    PipeBarrier<PIPE_V>();
}

// [v2648wb] flush a batch of staged rows: all DMAs issued back to back, one MTE3 wait.
__aicore__ inline void RadiusCubRowFlush(RadiusCubUB &u, const RadiusCoreArgs &a,
                                         const int64_t *qid, int32_t nq) {
    const int32_t kk = (int32_t)a.k;
    PipeBarrier<PIPE_ALL>();
    for (int32_t t = 0; t < nq; ++t) {
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(a.o0 + qid[t] * a.k);
        g1.SetGlobalBuffer(a.o1 + qid[t] * a.k);
        DataCopyPad(g0, u.r64[(uint32_t)(t * kk)], {1, (uint32_t)(kk * 8), 0, 0, 0});
        DataCopyPad(g1, u.r64b[(uint32_t)(t * kk)], {1, (uint32_t)(kk * 8), 0, 0, 0});
    }
    SetFlag<HardEvent::MTE3_V>(0);
    WaitFlag<HardEvent::MTE3_V>(0);
    PipeBarrier<PIPE_ALL>();
}"""

s = rep(s, old_row, new_row, 'row fn')

# batch size = staging slots (256 int64 per plane)
s = rep(s, """        const int32_t alx = (nx + 63) & ~63;""",
        """        const int32_t alx = (nx + 63) & ~63;
        int32_t bmax = (int32_t)(256 / ((kk < 1) ? 1 : kk));
        if (bmax > 8) { bmax = 8; }
        if (bmax < 1) { bmax = 1; }""", 'bmax')

s = rep(s, """            if (qn <= 0) { continue; }
            PipeBarrier<PIPE_ALL>();
            for (int32_t t = 0; t < qn; ++t) {""",
        """            if (qn <= 0) { continue; }
            PipeBarrier<PIPE_ALL>();
            int64_t bq[8];
            int32_t bqn = 0;
            for (int32_t t = 0; t < qn; ++t) {""", 'batch decl')

s = rep(s, """                RadiusCubRow(u, a, (int64_t)qj, cnt);
            }
        }
        return true;""",
        """                bq[bqn] = (int64_t)qj;
                RadiusCubRowStage(u, a, (int64_t)qj, cnt, bqn);
                ++bqn;
                if (bqn >= bmax) { RadiusCubRowFlush(u, a, bq, bqn); bqn = 0; }
            }
            if (bqn > 0) { RadiusCubRowFlush(u, a, bq, bqn); }
        }
        return true;""", 'batch tail')
wr(kp, s)

for nm in ('v2648entry', 'v2648wb'):
    p = os.path.join(ROOT, nm, 'op_kernel', 'radius.cpp')
    b = io.open(p, 'rb').read()
    print(nm, 'kernel', len(b), 'crlf', b.count(b'\r\n'),
          'md5', hashlib.md5(b).hexdigest())
