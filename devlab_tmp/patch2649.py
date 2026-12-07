import io, os, shutil, hashlib, sys

# usage: patch2649.py [BASE_DIR] [ROOT]
#   BASE_DIR = the v2646-fp16cells kernel dir to clone (contains op_kernel/, op_host/)
#   ROOT     = where src2648top2 / src2649qv are created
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

def mkpkg(dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(BASE, dst)

# ---------- A. v2648top2 : true whole-kernel entry floor (guard always true) ----------
mkpkg(R + '/src2648top2')
p = R + '/src2648top2/op_kernel/radius.cpp'
s = rd(p)
s = rep(s, """    uint32_t tvN;
    uint32_t tvM;""",
        """    if (tiling != nullptr) { return; }   // [v2648top2] whole-kernel entry floor probe
    uint32_t tvN;
    uint32_t tvM;""", 'top2')
wr(p, s)
b = io.open(p, 'rb').read()
print('top2', len(b), 'crlf', b.count(b'\r\n'), hashlib.md5(b).hexdigest())

# ---------- B. v2649qv : wb + drop the per-query scalar pad / redundant duplicate ----------
# Rebuild the wb body first (same literals as patch2648.py), then apply the QVec change.
NEW_ROW = """// [v2648wb] stage one query row into UB slot `slot`; no GM traffic, no MTE3 wait.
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

OLD_ROW = """__aicore__ inline void RadiusCubRow(RadiusCubUB &u, const RadiusCoreArgs &a, int64_t qid,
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


def make_wb(dst):
    mkpkg(dst)
    p = dst + '/op_kernel/radius.cpp'
    s = rd(p)
    s = rep(s, OLD_ROW, NEW_ROW, 'rowfn')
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
            for (int32_t t = 0; t < qn; ++t) {""", 'decl')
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
        return true;""", 'tail')
    wr(p, s)
    return p


# ---- v2649qv: on top of wb, kill the per-query hi duplicate + tail pad ----
p = make_wb(R + '/src2649qv')
s = rd(p)
s = rep(s, """    const int32_t kk = (int32_t)a.k;
    Duplicate(u.hi, (int32_t)-1, (uint32_t)kk);
    Duplicate(u.gf, -1.0f, (uint32_t)(((kk + 7) & ~7) + 8));
    PipeBarrier<PIPE_V>();
    if (nx <= 0) { return 0; }
    const uint32_t n = (uint32_t)al;""",
        """    const int32_t kk = (int32_t)a.k;
    if (nx <= 0) { return 0; }
    const uint32_t n = (uint32_t)al;
    // [v2649qv] one prefill replaces (Duplicate(hi,-1)+cast+scalar tail pad):
    // every lane past `got` stays -1.0f, so the int64 row carries -1 for the whole
    // tail [got, kk) with no scalar loop and no extra PIPE_ALL.
    const uint32_t nf = (n > (uint32_t)kk) ? n : (uint32_t)kk;
    Duplicate(u.gf, -1.0f, nf);
    PipeBarrier<PIPE_V>();""", 'qvec-head')
s = rep(s, """    int32_t got = (int32_t)rsv;
    if (got > kk) { got = kk; }
    if (got <= 0) { return 0; }
    const int32_t g8 = (got + 7) & ~7;
    Cast(u.hi, u.gf, RoundMode::CAST_ROUND, (int32_t)g8);
    PipeBarrier<PIPE_ALL>();

    for (int32_t t = got; t < g8; ++t) { u.hi.SetValue((uint32_t)t, (int32_t)-1); }
    if (g8 != got) { PipeBarrier<PIPE_ALL>(); }
    return got;""",
        """    int32_t got = (int32_t)rsv;
    if (got > kk) { got = kk; }
    if (got <= 0) { return 0; }
    return got;""", 'qvec-tail')
# Stage: cnt<=0 must not read a stale gf plane
s = rep(s, """    const uint32_t off = (uint32_t)(slot * kk);
    Duplicate(u.r32, (int32_t)-1, (uint32_t)kk);""",
        """    const uint32_t off = (uint32_t)(slot * kk);
    if (cnt <= 0) { Duplicate(u.gf, -1.0f, (uint32_t)kk); PipeBarrier<PIPE_V>(); }
    Duplicate(u.r32, (int32_t)-1, (uint32_t)kk);""", 'stage-empty')
# Stage: numeric float->int32 cast then widen, over the full kk (tail is -1 already)
s = rep(s, """    Cast(u.r64[off], u.r32, RoundMode::CAST_NONE, (int32_t)kk);
    Cast(u.r64b[off], u.hi, RoundMode::CAST_NONE, (int32_t)kk);
    PipeBarrier<PIPE_V>();
}""",
        """    Cast(u.hi, u.gf, RoundMode::CAST_ROUND, (int32_t)kk);
    Cast(u.r64[off], u.r32, RoundMode::CAST_NONE, (int32_t)kk);
    Cast(u.r64b[off], u.hi, RoundMode::CAST_NONE, (int32_t)kk);
    PipeBarrier<PIPE_V>();
}""", 'stage-cast')
# QEsc appends escaped hits into the float plane (the plane Stage now casts from),
# so the appended indices are not lost.
s = rep(s, """        u.hi.SetValue((uint32_t)cnt, (int32_t)j);
        ++cnt;""",
        """        u.gf.SetValue((uint32_t)cnt, (float)(int32_t)j);   // [v2649qv] append into the float plane
        ++cnt;""", 'qesc-append')
wr(p, s)
b = io.open(p, 'rb').read()
print('qv', len(b), 'crlf', b.count(b'\r\n'), hashlib.md5(b).hexdigest())

# sanity: no leftover scalar pad in the query path
txt = io.open(p, encoding='utf8', newline='').read()
print('hi.SetValue count', txt.count('u.hi.SetValue'))
print('gf.SetValue count', txt.count('u.gf.SetValue'))
