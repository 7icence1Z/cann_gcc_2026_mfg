// =====================================================================
// [v2007] bn=40 判题拓扑探针驱动（**本包新建**；不是常设门禁）
//
// 与 build/research/2dtile/drv.cpp 同一套用例文件 / 输出格式 / 调用约定，四处**只增不改**：
//   ① x / y / o0 / o1 一律 **64 B 对齐**：真机 GM 基址 >= 32 B，而本地 std::vector 只保证 16 B。
//      不对齐的话 `RadiusC3Tile4` 的 32 B 门会 fail-closed ⇒ 新臂一次都不跑（假阴性）。
//   ② 每核一行 `T7 block=… q0=… q1=… nq=… launch=… hits=… batches=…`（仅 `V2007_C3AN_PROBE` 下编译）。
//   ③ 汇总 `T7NQ nqsum=… blocks=…` + `T7TOTAL launch=… queries=… batches=… hits=…`。
//   ④ canary 按**对齐后**的基址检查，抓越界写。
// 输出：line1 = E，line2 = row0，line3 = row1（与 radius_ref / hostsim 一致）。
// stderr：STAT / ST2 / ST3 = 伪 UB 计数（只作参考）；T4* = 本包新臂的执行计数。
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

struct CaseIn {
    int64_t N = 0, M = 0, D = 2, K = 0;
    float r = 0.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
};

static std::string io_tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> io_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned x = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &x);
        v[i] = (uint8_t)x;
    }
    return v;
}

static int g_fail = 0;

static uint32_t align_up64(const void *p) {
    return (uint32_t)((64u - (uint32_t)((uintptr_t)p & 63u)) & 63u);
}

// 与 tools/radius_hostsim.py 的 run_kernel 同一套分段：q0 = m*bid/bn（必须与 host 一致）。
template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,
                    int64_t probe, int64_t bhead, int64_t &nqsum, int64_t &nblocks) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    std::vector<int64_t> bigraw((size_t)(2 * E + 2 * PAD + 8), 424242);
    int64_t *base = bigraw.data();
    base += (int64_t)(align_up64(base) / 8u);
    out.assign((size_t)(2 * E), 777);   // 777 = 未写哨兵：抓漏写

    const size_t xs = c.xbuf.size();
    const size_t ys = c.ybuf.size();
    std::vector<uint8_t> xa(xs + 64u, 0u), ya(ys + 64u, 0u);
    uint8_t *xp8 = xa.data(); xp8 += align_up64(xp8);
    std::memcpy(xp8, c.xbuf.data(), xs);
    uint8_t *yp8 = ya.data(); yp8 += align_up64(yp8);
    std::memcpy(yp8, c.ybuf.data(), ys);

    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(xp8);
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(yp8);
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = base + PAD;
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M;
        a.k = c.K;
        a.bx = (int64_t)c.px.size() - 1;
        a.by = (int64_t)c.py.size() - 1;
        a.n = c.N;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        if (a.q0 >= a.q1) { continue; }
        a.r = c.r;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign;
        a.seg = (a.bx > 1) || (a.by > 1);
        a.probe = (probe != 0);
        a.bhead = (bhead != 0);
        a.qblk = qblk;
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;
#ifdef V2007_C3AN_PROBE
        const long long l0 = g_v2007_launch;
        const long long h0 = g_v2007_hits;
        const long long b0 = g_v2007_batches;
        const long long c0 = g_v2007_chunks;
#endif
        RadiusRunRange<DD, FP16>(a);
        const int64_t nqi = a.q1 - a.q0;
        nqsum += nqi;
        ++nblocks;
#ifdef V2007_C3AN_PROBE
        fprintf(stderr, "T7 block=%lld q0=%lld q1=%lld nq=%lld launch=%lld hits=%lld batches=%lld chunks=%lld\n",
                (long long)bid, (long long)a.q0, (long long)a.q1, (long long)nqi,
                g_v2007_launch - l0, g_v2007_hits - h0, g_v2007_batches - b0,
                g_v2007_chunks - c0);
#endif
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (base[t] != 424242 || base[2 * E + PAD + t] != 424242) {
            fprintf(stderr, "CANARY 越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = base[(size_t)(PAD + t)]; }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <col 0|1> [bn] [qblk] [probe] [bhead]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) {
        fprintf(stderr, "打不开用例文件: %s\n", argv[1]);
        return 2;
    }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) {
        std::string tok = io_tok(f);
        if (tok.empty()) {
            fprintf(stderr, "用例文件在第 %d 个 token 处截断\n", i + 1);
            fclose(f);
            return 2;
        }
        t.push_back(tok);
    }
    CaseIn c;
    c.N = atoll(t[0].c_str());
    c.M = atoll(t[1].c_str());
    c.D = atoll(t[2].c_str());
    c.K = atoll(t[3].c_str());
    c.ign = (atoll(t[4].c_str()) != 0);
    c.fp16 = (t[5] == "f16");
    c.r = (float)strtod(t[6].c_str(), nullptr);
    const int64_t bx = atoll(t[7].c_str());
    const int64_t by = atoll(t[8].c_str());
    c.px.resize((size_t)bx + 1);
    for (int64_t i = 0; i <= bx; ++i) { c.px[(size_t)i] = atoll(io_tok(f).c_str()); }
    c.py.resize((size_t)by + 1);
    for (int64_t i = 0; i <= by; ++i) { c.py[(size_t)i] = atoll(io_tok(f).c_str()); }
    c.xbuf = io_unhex(io_tok(f));
    c.ybuf = io_unhex(io_tok(f));
    fclose(f);

    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N * c.D * isz ||
        (int64_t)c.ybuf.size() != c.M * c.D * isz) {
        fprintf(stderr, "x/y 字节数不匹配 N*D*isz\n");
        return 2;
    }
    const int64_t col  = atoll(argv[3]);
    int64_t bn    = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t qblk  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t probe = (argc > 6) ? atoll(argv[6]) : 0;
    int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;
    if (bn < 1) { bn = 1; }
    (void)col;

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;
    AscendC::g_wrm_calls[0] = AscendC::g_wrm_calls[1] = 0;
    AscendC::g_wrm_pos[0] = AscendC::g_wrm_pos[1] = 0;

    std::vector<int64_t> out;
    int64_t nqsum = 0;
    int64_t nblocks = 0;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, qblk, probe, bhead, nqsum, nblocks); }
        else        { run_one<3, false>(c, out, bn, qblk, probe, bhead, nqsum, nblocks); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, qblk, probe, bhead, nqsum, nblocks); }
        else        { run_one<2, false>(c, out, bn, qblk, probe, bhead, nqsum, nblocks); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
    fprintf(stderr, "GATE A_calls=%ld A_pos=%ld A_nan=%ld B_calls=%ld B_pos=%ld B_nan=%ld\n",
            AscendC::g_wrm_calls[0], AscendC::g_wrm_pos[0], AscendC::g_wrm_nan[0],
            AscendC::g_wrm_calls[1], AscendC::g_wrm_pos[1], AscendC::g_wrm_nan[1]);
    fprintf(stderr, "STAT dc=%lld get=%lld set=%lld vec=%lld\n",
            AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_vec);
    fprintf(stderr, "ST2 gath=%lld dcCalls=%lld sf=%lld wait=%lld bar=%lld getGM=%lld\n",
            AscendC::g_n_gath, AscendC::g_n_dcc, AscendC::g_n_sf, AscendC::g_n_wait,
            AscendC::g_n_bar, AscendC::g_n_get_gm);
    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\n",
            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);
    fprintf(stderr, "T7NQ nqsum=%lld blocks=%lld E=%lld M=%lld D=%lld K=%lld fp16=%lld bn=%lld\n",
            (long long)nqsum, (long long)nblocks, (long long)E, (long long)c.M,
            (long long)c.D, (long long)c.K, (long long)(c.fp16 ? 1 : 0), (long long)bn);
#ifdef V2007_C3AN_PROBE
    fprintf(stderr, "T7TOTAL launch=%lld queries=%lld batches=%lld hits=%lld chunks=%lld\n",
            g_v2007_launch, g_v2007_queries, g_v2007_batches, g_v2007_hits, g_v2007_chunks);
#endif

    FILE *o = fopen(argv[2], "wb");
    if (!o) {
        fprintf(stderr, "打不开输出文件: %s\n", argv[2]);
        return 2;
    }
    fprintf(o, "%lld\n", (long long)E);
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)i]); }
    fprintf(o, "\n");
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)(E + i)]); }
    fprintf(o, "\n");
    fclose(o);
    return (g_fail == 0) ? 0 : 1;
}
