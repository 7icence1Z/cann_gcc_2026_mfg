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

# v2650: the 32 B-granule tail of `Duplicate`/`Cast` is only expressible as an exact
# element write, so the pad stays scalar -- but it moves to the *int64* row planes and
# sits behind a single PipeBarrier instead of two: 1 drain/query instead of 2.
STAGE_V2650 = """// [v2650] stage one query row into UB slot `slot`: one pipeline drain per query.
__aicore__ inline void RadiusCubRowStage(RadiusCubUB &u, const RadiusCoreArgs &a, int64_t qid,
                                         int32_t cnt, int32_t slot) {
    const int32_t kk = (int32_t)a.k;
    const uint32_t off = (uint32_t)(slot * kk);
    const int32_t g8 = (cnt > 0) ? ((cnt + 7) & ~7) : 0;
    Duplicate(u.r32, (int32_t)-1, (uint32_t)kk);
    PipeBarrier<PIPE_V>();
    Duplicate(u.hi, (int32_t)-1, (uint32_t)kk);
    PipeBarrier<PIPE_V>();
    if (cnt > 0) {
        Duplicate(u.r32, (int32_t)qid, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
        Cast(u.hi, u.gf, RoundMode::CAST_ROUND, (int32_t)g8);
        PipeBarrier<PIPE_V>();
    }
    Cast(u.r64[off], u.r32, RoundMode::CAST_NONE, (int32_t)kk);
    PipeBarrier<PIPE_V>();
    Cast(u.r64b[off], u.hi, RoundMode::CAST_NONE, (int32_t)kk);
    PipeBarrier<PIPE_ALL>();
    // exact 8 B patches for the partial granule; one drain covers both rows
    for (int32_t t = cnt; t < g8; ++t) {
        u.r64[off + (uint32_t)t].SetValue((int64_t)-1);
        u.r64b[off + (uint32_t)t].SetValue((int64_t)-1);
    }
}"""


def make_wb(dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(BASE, dst)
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


p = make_wb(R + '/src2650one')
s = rd(p)
s = rep(s, NEW_ROW.split('\n\n// [v2648wb] flush')[0], STAGE_V2650, 'stage')
wr(p, s)
b = io.open(p, 'rb').read()
print('one', len(b), 'crlf', b.count(b'\r\n'), hashlib.md5(b).hexdigest())
txt = io.open(p, encoding='utf8', newline='').read()
print('PIPE_ALL in stage region:', STAGE_V2650.count('PIPE_ALL'))
