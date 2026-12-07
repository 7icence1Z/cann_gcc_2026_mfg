// =====================================================================
// [v1963/us4-anyk 专用窗口驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 为什么必须另写一个驱动（`build/research/2dtile/drv.cpp` 不够用）：
//   ① 它调 1 参 `RadiusRunRange<DD,FP16>(a)`，窗口恒为 `[0,E)` ⇒ **永远不进**
//      `KernelRadius::Process()` 那条"按绝对 64 B 缓存行吸附"的慢路；
//      而 `k % 8 != 0` 的形状**100% 走慢路**（`Process()` L2521 的快路门是
//      `off == 0 && (kk & 7) == 0`）⇒ 本包唯一改的"错位窗口逐查询裁剪写"**零覆盖**。
//   ② 它把 `o0` 钉在 `big.data() + 64`（`std::vector` 只保证 16 B）⇒ 输出基址的
//      `off mod 64` 是随机的、不可控；而 `off` 恰恰决定两条行的 32 B 相位。
//   本驱动把两件事都变成**显式参数**：
//      `<ofs>`  = `o0` 相对 64 B 对齐基址的**槽**偏移（0..7 ⇒ off = 8*ofs ∈ {0,8,...,56}）
//      `<mode>` = 0 = **逐核复刻 `Process()` 的 s0/s1**（含接缝段 s1），再调 `RadiusRunSegs`
//                 1 = 满窗 `[0,E)`（等价旧驱动的 1 参调用，用来分离"窗口切分"与"写回裁剪"）
//
// 用法: sim <case.txt> <out.txt> <col> <bn> <ofs> <mode>
// 输出格式与 `drv.cpp` 一致：line1 = E，line2 = row0 的 E 个，line3 = row1 的 E 个。
// stderr:
//   WIN bid=.. s0=q0,q1,a0,b0,a1,b1 s1=..   ← 每核实际窗口（Python 侧独立复刻，逐值对拍）
//   V1963 hit=.. decl=..                    ← 机制计数（进入并返回 true / 进入但 decline）
//   STAT / ST2 / ST3                        ← 与 drv.cpp 同口径的桩计数器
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

// ---- 64 B 对齐基址（不依赖 `_aligned_malloc` 的平台差异）----
static int64_t *align64(std::vector<int64_t> &v, size_t n) {
    v.assign(n + 24, 424242);
    const uintptr_t p = (uintptr_t)v.data();
    const size_t mis = (size_t)((64u - (p & 63u)) & 63u);
    return v.data() + (int64_t)(mis / 8u);
}

// =====================================================================
// `KernelRadius::Process()` 窗口复刻（逐字照抄 op_kernel/radius.cpp L2510–2621）
//   输入只依赖 (m, kk, bid, bn, off)，与点集无关 ⇒ 可以独立验"两行窗口恰好覆盖 [0,e)"。
// =====================================================================
struct Win2 {
    RadiusSeg s0, s1;
};

static Win2 process_windows(int64_t m, int64_t kk, int64_t bid, int64_t bn, int64_t off) {
    const int64_t e = m * kk;
    Win2 w;
    w.s0.q0 = 0; w.s0.q1 = 0; w.s0.a0 = 0; w.s0.b0 = 0; w.s0.a1 = 0; w.s0.b1 = 0;
    w.s1.q0 = 0; w.s1.q1 = 0; w.s1.a0 = 0; w.s1.b0 = 0; w.s1.a1 = 0; w.s1.b1 = 0;
    if (off == 0 && (kk & 7) == 0) {
        const int64_t q0 = m * bid / bn;
        const int64_t q1 = m * (bid + 1) / bn;
        if (q0 >= q1) { return w; }
        w.s0.q0 = q0; w.s0.q1 = q1;
        w.s0.a0 = 0;  w.s0.b0 = e;
        w.s0.a1 = 0;  w.s0.b1 = e;
        return w;
    }
    const int64_t ph0 = ((64 - off) & 63) >> 3;
    const int64_t ph1 = (ph0 - (e & 7)) & 7;
    const int64_t qs0 = m * bid / bn;
    const int64_t qs1 = m * (bid + 1) / bn;

    int64_t lo0, hi0, lo1, hi1;
    if (bid == 0) {
        lo0 = 0;
    } else {
        lo0 = qs0 * kk + ((ph0 - qs0 * kk) & 7);
        if (lo0 > e) { lo0 = e; }
    }
    hi0 = qs1 * kk + ((ph0 - qs1 * kk) & 7);
    if (hi0 > e) { hi0 = e; }
    if (bid == bn - 1) { hi0 = e; }

    if (bid == 0) {
        lo1 = (ph1 < e) ? ph1 : e;
    } else {
        lo1 = qs0 * kk + ((ph1 - qs0 * kk) & 7);
        if (lo1 > e) { lo1 = e; }
    }
    hi1 = qs1 * kk + ((ph1 - qs1 * kk) & 7);
    if (hi1 > e) { hi1 = e; }
    if (bid == bn - 1) { hi1 = e; }

    if (lo0 > hi0) { lo0 = hi0; }
    if (lo1 > hi1) { lo1 = hi1; }

    int64_t qa0 = 0x7FFFFFFFFFFFFFFFLL;
    int64_t qa1 = 0;
    if (lo0 < hi0) { qa0 = lo0 / kk; qa1 = (hi0 + kk - 1) / kk; }
    if (lo1 < hi1) {
        const int64_t t0 = lo1 / kk;
        const int64_t t1 = (hi1 + kk - 1) / kk;
        if (t0 < qa0) { qa0 = t0; }
        if (t1 > qa1) { qa1 = t1; }
    }
    if (qa0 < 0) { qa0 = 0; }
    if (qa1 > m) { qa1 = m; }
    if (qa0 < qa1) {
        w.s0.q0 = qa0; w.s0.q1 = qa1;
        w.s0.a0 = lo0; w.s0.b0 = hi0;
        w.s0.a1 = lo1; w.s0.b1 = hi1;
    }
    if (ph1 > 0 && hi0 == e && lo0 < hi0) {
        w.s1.a0 = 0;
        w.s1.b0 = 0;
        w.s1.a1 = 0;
        w.s1.b1 = (ph1 < e) ? ph1 : e;
        w.s1.q0 = 0;
        w.s1.q1 = (w.s1.b1 + kk - 1) / kk;
        if (w.s1.q1 > m) { w.s1.q1 = m; }
    }
    return w;
}

template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t ofs, int64_t mode) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    std::vector<int64_t> big;
    int64_t *base = align64(big, (size_t)(2 * E + 2 * PAD + 8));
    out.assign((size_t)(2 * E), 777);   // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = base + PAD + ofs;
    const int64_t off = (int64_t)(reinterpret_cast<uintptr_t>(o0) & 63u);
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
        a.probe = false;
        a.bhead = false;
        a.qblk = 0;
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;
        RadiusSeg s0, s1;
        if (mode == 1) {
            s0.q0 = a.q0; s0.q1 = a.q1;
            s0.a0 = 0; s0.b0 = E; s0.a1 = 0; s0.b1 = E;
            s1.q0 = 0; s1.q1 = 0; s1.a0 = 0; s1.b0 = 0; s1.a1 = 0; s1.b1 = 0;
        } else {
            Win2 w = process_windows(c.M, c.K, bid, bn, off);
            s0 = w.s0;
            s1 = w.s1;
        }
        fprintf(stderr,
                "WIN bid=%lld s0=%lld,%lld,%lld,%lld,%lld,%lld s1=%lld,%lld,%lld,%lld,%lld,%lld\n",
                (long long)bid,
                (long long)s0.q0, (long long)s0.q1, (long long)s0.a0,
                (long long)s0.b0, (long long)s0.a1, (long long)s0.b1,
                (long long)s1.q0, (long long)s1.q1, (long long)s1.a0,
                (long long)s1.b0, (long long)s1.a1, (long long)s1.b1);
        RadiusRunSegs<DD, FP16, true>(a, s0, s1);
        if (mode == 2) {                    // P9 自检：故意越界写 1 槽，证明金丝雀**抓得住**
            a.o0[2 * E] = (int64_t)-12345;
        }
    }
    // 双向金丝雀：写窗口两侧各 PAD+ofs / PAD 槽
    for (int64_t t = 0; t < PAD + ofs; ++t) {
        if (base[(size_t)t] != 424242) {
            fprintf(stderr, "CANARY 左越界写 off=%lld ofs=%lld idx=%lld\n",
                    (long long)off, (long long)ofs, (long long)t);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (base[(size_t)(PAD + ofs + 2 * E + t)] != 424242) {
            fprintf(stderr, "CANARY 右越界写 off=%lld ofs=%lld idx=%lld\n",
                    (long long)off, (long long)ofs, (long long)t);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = base[(size_t)(PAD + ofs + t)]; }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <col> [bn] [ofs] [mode]\n", argv[0]);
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
    int64_t bn   = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t ofs  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t mode = (argc > 6) ? atoll(argv[6]) : 0;
    if (bn < 1) { bn = 1; }
    if (ofs < 0) { ofs = 0; }
    if (ofs > 7) { ofs = 7; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;
    AscendC::g_wrm_calls[0] = AscendC::g_wrm_calls[1] = 0;
    AscendC::g_wrm_pos[0] = AscendC::g_wrm_pos[1] = 0;

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, ofs, mode); }
        else        { run_one<3, false>(c, out, bn, ofs, mode); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, ofs, mode); }
        else        { run_one<2, false>(c, out, bn, ofs, mode); }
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
    fprintf(stderr, "ST2 gath=%lld dcCalls=%lld sf=%lld wait=%lld bar=%lld getGM=%lld wrmCalls=%ld\n",
            AscendC::g_n_gath, AscendC::g_n_dcc, AscendC::g_n_sf, AscendC::g_n_wait,
            AscendC::g_n_bar, AscendC::g_n_get_gm,
            AscendC::g_wrm_inv[0] + AscendC::g_wrm_inv[1]);
    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\n",
            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);
    fprintf(stderr, "V1963 hit=%lld decl=%lld\n",
            (long long)v1963_hit, (long long)v1963_decl);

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
