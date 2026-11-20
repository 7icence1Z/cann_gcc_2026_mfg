// =====================================================================================
// [v329-dmawrite] 块化写路径 vs 标量写路径的**逐槽等价性**（真 CORE 代码 + 模拟 UB/DataCopy）
// -------------------------------------------------------------------------------------
// 这一段会被 build/research/dmawrite/run_sim.py 拼在
//      PRELUDE + HELPER + HALF_REF + <radius.cpp 的 [CORE] 段> 之后
// 然后 g++ 编成一个 PC 程序跑。所以这里可以使用 kernel 的**真代码**
// （RadiusRunRange / RadiusScanQuery / RadiusScanBlock / RadiusCanBlock ...），
// 只把两样东西换成 PC 上的等价物：
//   RadiusBlockSink  →  UbSink（真正的 AscendC UB/DataCopy 用 std::vector + memcpy 顶替）
//   DataCopy(g, ub, count) →  逐元素搬运 + **32 B 向下取整**（照手册口径模拟，能抓到丢尾）
//
// 验的性质（每一条都直接对应 NOTES §3 的 I1..I5）：
//   E1 同一窗口/同一查询区间，「块化路」与「标量路」写出的**每个槽都相同**（含没写的槽）
//   E2 块化路落的段必须 ⊆ 本核两行窗口（越界立即判失败）
//   E3 段首、段长必须 32 B 对齐；DataCopy 的 count 取整必须无损
//   E4 多核：所有核的窗口并集 == [0,E)（无漏槽）；共享槽上所有核写出的值与单核参考相同
//   E5 多核（不吸附的精确切分）：每个槽恰好被一个核写一次
//   E6 放行/回退的次数必须都 > 0（否则等于只测了一条路）
// =====================================================================================
#include <cstdarg>

static int g_fail = 0;
static long long g_ck = 0, g_runs = 0, g_block = 0, g_direct = 0, g_multi = 0;

static void Bad(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    std::printf("FAIL ");
    std::vprintf(fmt, ap);
    std::printf("\n");
    va_end(ap);
    ++g_fail;
}

#define CK(cond, ...)                      \
    do {                                   \
        ++g_ck;                            \
        if (!(cond)) { Bad(__VA_ARGS__); } \
    } while (0)

static const int64_t UB_CAP = 2048;     // 必须 == RadiusBlockSink::SlotPerBuf
static const int64_t SENT = -777;       // 哨兵：没被写过的槽

// ------------------------------------------------------------------ 模拟 UB + DataCopy
struct UbSink {
    std::vector<int64_t> ub;      // 4 张区（双缓冲 × 两行）
    int64_t *g0, *g1;
    int64_t a0_, b0_, a1_, b1_;   // 本核窗口（只用于越界取证）
    int64_t base_, len_;
    int cur_;
    long long nflush, nput, nseg;

    UbSink() : ub((size_t)(4 * UB_CAP), 0), g0(0), g1(0), a0_(0), b0_(0), a1_(0), b1_(0),
               base_(0), len_(0), cur_(0), nflush(0), nput(0), nseg(0) {}

    int64_t Off(int buf, int row) const { return (2 * buf + row) * UB_CAP; }
    bool Blocked() const { return true; }
    bool Prefilled() const { return true; }

    // Duplicate<int32_t>(lt32_[off*2], -1, 2*len) —— int64 的 -1 = 两个 int32 0xFFFFFFFF
    void SetSeg(int64_t base, int64_t len) {
        if (len <= 0) { base_ = base; len_ = 0; return; }
        if ((base & 3) != 0) { Bad("E3 段首 %lld 未 32B 对齐（会跨颗粒）", (long long)base); }
        if ((len & 3) != 0) { Bad("E3 段长 %lld 未 32B 对齐（Duplicate/DataCopy 会越界或丢尾）",
                                 (long long)len); }
        if (len > UB_CAP) { Bad("E3 段长 %lld > Cap %lld", (long long)len, (long long)UB_CAP); }
        base_ = base;
        len_ = len;
        ++nseg;
        for (int r = 0; r < 2; ++r) {
            for (int64_t i = 0; i < len; ++i) { ub[(size_t)(Off(cur_, r) + i)] = -1; }
        }
    }

    void Put(int64_t s, int64_t v0, int64_t v1) {
        const int64_t o = s - base_;
        if (o < 0 || o >= len_) {
            Bad("E2 Put 槽 %lld 不在本段 [%lld,%lld) 内 ⇒ 会踩邻段/邻区",
                (long long)s, (long long)base_, (long long)(base_ + len_));
            return;
        }
        ub[(size_t)(Off(cur_, 0) + o)] = v0;
        ub[(size_t)(Off(cur_, 1) + o)] = v1;
        ++nput;
    }

    void FlushSeg() {
        if (len_ <= 0) { return; }
        if (base_ < a0_ || base_ + len_ > b0_) {
            Bad("E2 落盘段 [%lld,%lld) 越出 row0 窗口 [%lld,%lld)",
                (long long)base_, (long long)(base_ + len_), (long long)a0_, (long long)b0_);
        }
        if (base_ < a1_ || base_ + len_ > b1_) {
            Bad("E2 落盘段 [%lld,%lld) 越出 row1 窗口 [%lld,%lld)",
                (long long)base_, (long long)(base_ + len_), (long long)a1_, (long long)b1_);
        }
        int64_t n = len_;
        const int64_t bytes = n * 8;
        if (bytes % 32 != 0) {   // 手册：count*sizeof(T) 不对齐则**向下取整**（静默丢数据）
            n -= (bytes % 32) / 8;
            Bad("E3 DataCopy 取整丢尾：要搬 %lld 槽，实际 %lld 槽", (long long)len_, (long long)n);
        }
        for (int r = 0; r < 2; ++r) {
            int64_t *dst = (r == 0) ? g0 : g1;
            for (int64_t i = 0; i < n; ++i) { dst[base_ + i] = ub[(size_t)(Off(cur_, r) + i)]; }
        }
        ++nflush;
        cur_ ^= 1;
        len_ = 0;
    }
};

// ------------------------------------------------------------------ 一次跑（块化 or 标量）
template <int DD, bool FP16>
static bool RunSegment(RadiusCoreArgs &a, int64_t q0, int64_t q1, int64_t a0, int64_t b0,
                       int64_t a1, int64_t b1, bool tryBlock, int64_t *o0, int64_t *o1) {
    a.o0 = o0;
    a.o1 = o1;
    ++g_runs;
    if (tryBlock && RadiusCanBlock(a, q0, q1, a0, b0, a1, b1)) {
        UbSink u;
        u.g0 = o0;
        u.g1 = o1;
        u.a0_ = a0;
        u.b0_ = b0;
        u.a1_ = a1;
        u.b1_ = b1;
        RadiusRunRange<DD, FP16, UbSink>(a, q0, q1, a0, b0, a1, b1, u);
        ++g_block;
        return true;
    }
    RadiusDirectSink sd;
    sd.o0 = o0;
    sd.o1 = o1;
    sd.a0 = a0;
    sd.b0 = b0;
    sd.a1 = a1;
    sd.b1 = b1;
    RadiusRunRange<DD, FP16, RadiusDirectSink>(a, q0, q1, a0, b0, a1, b1, sd);
    ++g_direct;
    return false;
}

// ------------------------------------------------------------------ 形状 / 数据
struct Shape {
    int64_t N, M, K;
    bool ign;
    float r;
    bool probe;
};

static void FillData(std::vector<uint8_t> &xb, std::vector<uint8_t> &yb, const Shape &sh,
                     bool FP16, uint32_t seed) {
    std::mt19937 rng(seed);
    if (FP16) {
        xb.assign((size_t)(sh.N * 2 * 2), 0);   // DD 最多 3，多给一格无妨；下面按 DD 用
        yb.assign((size_t)(sh.M * 2 * 2), 0);
        xb.assign((size_t)(sh.N * 3 * 2), 0);
        yb.assign((size_t)(sh.M * 3 * 2), 0);
        uint16_t *xh = (uint16_t *)xb.data();
        uint16_t *yh = (uint16_t *)yb.data();
        for (size_t t = 0; t < (size_t)(sh.N * 3); ++t) {
            // 只造 e ∈ {13,14,15} 的规范数 ⇒ 值落在 [2^-2, 2^2]，有限、非 NaN
            xh[t] = (uint16_t)(((rng() & 1u) << 15) | ((13u + (rng() % 3u)) << 10) |
                               (rng() & 0x3FFu));
        }
        for (size_t t = 0; t < (size_t)(sh.M * 3); ++t) {
            yh[t] = (uint16_t)(((rng() & 1u) << 15) | ((13u + (rng() % 3u)) << 10) |
                               (rng() & 0x3FFu));
        }
    } else {
        xb.assign((size_t)(sh.N * 3 * 4), 0);
        yb.assign((size_t)(sh.M * 3 * 4), 0);
        float *xf = (float *)xb.data();
        float *yf = (float *)yb.data();
        std::uniform_real_distribution<double> u(-2.0, 2.0);
        for (size_t t = 0; t < (size_t)(sh.N * 3); ++t) { xf[t] = (float)u(rng); }
        for (size_t t = 0; t < (size_t)(sh.M * 3); ++t) { yf[t] = (float)u(rng); }
    }
}

// 窗口族：全放行 / 恰好本核段 / 段首差 1 / 段尾差 1 / 空窗口 / row1 只差尾 1
struct Win {
    int64_t a0, b0, a1, b1;
};

static std::vector<Win> MakeWins(int64_t E, int64_t M, int64_t K) {
    std::vector<Win> v;
    Win w;
    w.a0 = 0; w.b0 = E; w.a1 = 0; w.b1 = E; v.push_back(w);                 // 全放行
    const int64_t s = M / 2 * K;                                            // 半段查询对应的槽
    w.a0 = s; w.b0 = E; w.a1 = s; w.b1 = E; v.push_back(w);                  // 恰好后半
    w.a0 = (s >= 4 ? s - 4 : 0); w.b0 = E; w.a1 = w.a0; w.b1 = E; v.push_back(w);
    w.a0 = s + 1; w.b0 = E; w.a1 = s + 1; w.b1 = E; v.push_back(w);          // 段首差 1 ⇒ 必须回退
    w.a0 = 0; w.b0 = (E > 0 ? E - 1 : 0); w.a1 = 0; w.b1 = w.b0; v.push_back(w);  // 段尾差 1 ⇒ 回退
    w.a0 = E; w.b0 = E; w.a1 = E; w.b1 = E; v.push_back(w);                  // 空窗口
    w.a0 = 0; w.b0 = 0; w.a1 = 0; w.b1 = 0; v.push_back(w);                  // a0>b1 的空区间
    return v;
}

static std::vector<std::pair<int64_t, int64_t> > MakeQS(int64_t M) {
    std::vector<std::pair<int64_t, int64_t> > v;
    v.push_back(std::make_pair((int64_t)0, M));
    v.push_back(std::make_pair((int64_t)0, M / 2));
    v.push_back(std::make_pair(M / 2, M));
    if (M >= 1) { v.push_back(std::make_pair(M - 1, M)); }
    v.push_back(std::make_pair((int64_t)0, (int64_t)0));
    return v;
}

template <int DD, bool FP16>
static void RunShape(const Shape &sh, uint32_t seed) {
    std::vector<uint8_t> xb, yb;
    FillData(xb, yb, sh, FP16, seed);
    std::vector<int64_t> px(2), py(2);
    px[0] = 0; px[1] = sh.N;
    py[0] = 0; py[1] = sh.M;
    const int64_t E = sh.M * sh.K;

    RadiusCoreArgs base;
    base.m = sh.M;
    base.k = sh.K;
    base.by = 1;
    base.bx = 1;
    base.n = sh.N;
    base.q0 = 0;
    base.q1 = sh.M;
    base.r = sh.r;
    base.r2 = sh.r * sh.r;
    base.ignSame = sh.ign;
    base.x = xb.data();
    base.y = yb.data();
    base.px = px.data();
    base.py = py.data();
    base.seg = false;
    base.probe = sh.probe;
    base.bhead = false;
    base.qblk = 0;
    base.wcap = 0;

    // ---- 单核参考：全放行 + 标量路（= v325 今天的行为）
    std::vector<int64_t> ref((size_t)(2 * E), SENT);
    {
        RadiusCoreArgs a = base;
        RunSegment<DD, FP16>(a, 0, sh.M, 0, E, 0, E, false, ref.data(), ref.data() + E);
    }

    const std::vector<Win> wins = MakeWins(E, sh.M, sh.K);
    const std::vector<std::pair<int64_t, int64_t> > qs = MakeQS(sh.M);
    const int64_t qblks[] = {0, 2, 8};
    const int64_t caps[] = {0, 64, UB_CAP};

    for (size_t wi = 0; wi < wins.size(); ++wi) {
        for (size_t qi = 0; qi < qs.size(); ++qi) {
            for (int bi = 0; bi < 3; ++bi) {
                for (int ci = 0; ci < 3; ++ci) {
                    const int64_t q0 = qs[qi].first, q1 = qs[qi].second;
                    std::vector<int64_t> o1v((size_t)(2 * E), SENT);
                    std::vector<int64_t> o2v((size_t)(2 * E), SENT);
                    // ① 标量路（wcap=0 ⇒ 一定回退）
                    RadiusCoreArgs a1 = base;
                    a1.qblk = qblks[bi];
                    a1.wcap = 0;
                    RunSegment<DD, FP16>(a1, q0, q1, wins[wi].a0, wins[wi].b0, wins[wi].a1,
                                         wins[wi].b1, true, o1v.data(), o1v.data() + E);
                    // ② 尽量块化（wcap 够就 DMA，不够/不合法就回退）
                    RadiusCoreArgs a2 = base;
                    a2.qblk = qblks[bi];
                    a2.wcap = caps[ci];
                    const bool used = RunSegment<DD, FP16>(a2, q0, q1, wins[wi].a0, wins[wi].b0,
                                                           wins[wi].a1, wins[wi].b1, true,
                                                           o2v.data(), o2v.data() + E);
                    // ---- E1：逐槽（含没写的槽）完全一致
                    for (int64_t t = 0; t < 2 * E; ++t) {
                        ++g_ck;
                        if (o1v[(size_t)t] != o2v[(size_t)t]) {
                            Bad("E1 写值不一致 slot=%lld row=%lld got=%lld want=%lld"
                                " | D=%d K=%lld M=%lld N=%lld r=%g ign=%d probe=%d qblk=%lld"
                                " cap=%lld win=(%lld,%lld,%lld,%lld) q=[%lld,%lld) blk=%d",
                                (long long)(t % (E > 0 ? E : 1)), (long long)(t / (E > 0 ? E : 1)),
                                (long long)o2v[(size_t)t], (long long)o1v[(size_t)t], DD,
                                (long long)sh.K, (long long)sh.M, (long long)sh.N, (double)sh.r,
                                (int)sh.ign, (int)sh.probe, (long long)qblks[bi], (long long)caps[ci],
                                (long long)wins[wi].a0, (long long)wins[wi].b0,
                                (long long)wins[wi].a1, (long long)wins[wi].b1,
                                (long long)q0, (long long)q1, (int)used);
                            break;   // 一条就够，别刷屏
                        }
                    }
                }
            }
        }
    }

    // ---- E4/E5 多核：窗口首尾相接（不吸附）+ 吸附到 4 的整数倍（会共享 ≤3 槽）
    if (sh.M >= 2 && E >= 8) {
        for (int mode = 0; mode < 2; ++mode) {
            const int64_t bns[] = {2, 3, 5, 8};
            for (int xi = 0; xi < 4; ++xi) {
                const int64_t bn = bns[xi];
                std::vector<int64_t> w0((size_t)bn), w1((size_t)bn);
                for (int64_t c = 0; c < bn; ++c) {
                    const int64_t qa = sh.M * c / bn, qb2 = sh.M * (c + 1) / bn;
                    int64_t lo = qa * sh.K, hi = qb2 * sh.K;
                    if (mode == 1) {   // 吸附：lo 向下取 4 的倍数、hi 向上取 4 的倍数
                        lo = (lo / 4) * 4;
                        hi = ((hi + 3) / 4) * 4;
                        if (hi > E) { hi = E; }
                        if (c == 0) { lo = 0; }
                        if (c == bn - 1) { hi = E; }
                    }
                    w0[(size_t)c] = lo;
                    w1[(size_t)c] = hi;
                }
                std::vector<std::vector<int64_t> > own((size_t)bn);
                for (int64_t c = 0; c < bn; ++c) {
                    own[(size_t)c].assign((size_t)(2 * E), SENT);
                    RadiusCoreArgs a = base;
                    a.qblk = 0;
                    a.wcap = UB_CAP;
                    RunSegment<DD, FP16>(a, sh.M * c / bn, sh.M * (c + 1) / bn, w0[(size_t)c],
                                         w1[(size_t)c], w0[(size_t)c], w1[(size_t)c], true,
                                         own[(size_t)c].data(), own[(size_t)c].data() + E);
                    ++g_multi;
                    // 每个被写过的槽都必须与单核参考相同
                    for (int64_t t = 0; t < 2 * E; ++t) {
                        if (own[(size_t)c][(size_t)t] == SENT) { continue; }
                        ++g_ck;
                        if (own[(size_t)c][(size_t)t] != ref[(size_t)t]) {
                            Bad("E4 核 %lld 写的 slot=%lld 与单核参考不符 got=%lld want=%lld"
                                " | K=%lld M=%lld D=%d bn=%lld mode=%d",
                                (long long)c, (long long)t, (long long)own[(size_t)c][(size_t)t],
                                (long long)ref[(size_t)t], (long long)sh.K, (long long)sh.M, DD,
                                (long long)bn, mode);
                        }
                    }
                }
                // 覆盖：每个槽至少被一个核写过；mode==0（精确切分）时恰好一次
                for (int64_t t = 0; t < 2 * E; ++t) {
                    int cnt = 0;
                    for (int64_t c = 0; c < bn; ++c) {
                        if (own[(size_t)c][(size_t)t] != SENT) { ++cnt; }
                    }
                    ++g_ck;
                    if (cnt < 1) {
                        Bad("E4 漏槽 slot=%lld（所有核都没写）| K=%lld M=%lld bn=%lld mode=%d",
                            (long long)t, (long long)sh.K, (long long)sh.M, (long long)bn, mode);
                    }
                    if (mode == 0 && cnt != 1) {
                        Bad("E5 重复写 slot=%lld cnt=%d（精确切分下应当恰好一次）| K=%lld M=%lld bn=%lld",
                            (long long)t, cnt, (long long)sh.K, (long long)sh.M, (long long)bn);
                    }
                }
            }
        }
    }
}

int main() {
    std::printf("=== [v329-dmawrite] 块化写 vs 标量写 逐槽等价性（真 CORE 代码 + 模拟 UB）===\n");
    const Shape shapes[] = {
        {7, 3, 4, false, 1.0f, false},
        {12, 5, 8, false, 0.5f, false},
        {13, 7, 4, true, 3.0f, false},
        {17, 9, 12, false, 1.0f, false},
        {23, 11, 4, false, 0.0f, false},      // r=0：整段 -1（预填吃满，主收益场景）
        {19, 13, 8, true, 1e30f, false},      // r2=inf：全部命中（尾部补齐一次都不跑）
        {11, 20, 4, false, 1.0f, false},
        {31, 6, 32, false, 1.0f, false},      // k=32 ⇒ 逐查询段 6*32=192 ≤ 2048
        {29, 4, 64, false, 1.0f, false},      // k=64 ⇒ 4*64=256
        {37, 40, 4, false, 1.0f, false},      // 40 查询 × 4 = 160 ≤ 2048
        {41, 40, 64, false, 1.0f, false},     // 40*64=2560 > 2048 ⇒ 逐查询必回退、分块可放行
        {6, 3, 4, true, 1.0f, true},          // probe 路
        {8, 5, 8, false, 2.0f, true},         // probe 路
        {3, 3, 2, false, 1.0f, false},        // k%4!=0 ⇒ 恒回退
        {5, 7, 1, false, 1.0f, false},        // k%4!=0 ⇒ 恒回退
    };
    const int NS = (int)(sizeof(shapes) / sizeof(shapes[0]));
    uint32_t seed = 20261120u;
    for (int i = 0; i < NS; ++i) {
        RunShape<2, false>(shapes[i], seed + (uint32_t)i * 17u);
        RunShape<3, false>(shapes[i], seed + (uint32_t)i * 17u + 1u);
        RunShape<2, true>(shapes[i], seed + (uint32_t)i * 17u + 2u);
        RunShape<3, true>(shapes[i], seed + (uint32_t)i * 17u + 3u);
    }
    std::printf("形状 %d × (D=2/3) × (fp16/fp32) = %d 组；单核对比 %lld 次跑（块化 %lld / 标量 %lld）\n",
                NS, NS * 4, g_runs, g_block, g_direct);
    std::printf("多核跑 %lld 次；断言 %lld 条\n", g_multi, g_ck);
    CK(g_block > 0, "E6 块化路一次都没跑到 ⇒ 等于没测");
    CK(g_direct > 0, "E6 回退路一次都没跑到 ⇒ 等于没测");
    std::printf("\n合计：断言 %lld，反例 %d\n", g_ck, g_fail);
    std::printf("%s\n", g_fail == 0 ? "RESULT: PASS（块化路与标量路逐槽等价，含多核拼块）"
                                    : "RESULT: FAIL（上面有反例）");
    return g_fail == 0 ? 0 : 1;
}
