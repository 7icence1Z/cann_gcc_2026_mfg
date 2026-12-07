// =====================================================================
// [v1978 私有驱动]  只为一件事存在：**从 `__global__ radius()` 入口进去**
//   跑真实的 `Process()`（含 `GetBlockNum/GetBlockIdx`、接缝 s1 调用），
//   而不是像 `drv.cpp` 那样直接拼 `RadiusCoreArgs` 调 `RadiusRunRange`。
//
// 为什么必须这样：`drv.cpp` 不设 `a.bn/a.bid`，也不复现 `Process()` 的
//   「快路 / 慢路（off != 0）+ 接缝 s1」三种调用形态 ⇒ M4（c6 的
//   `RadiusUbDirect` 跨核唯一划分）与 M1（`SMALL_US` 快路）在里面
//   **一次都跑不到**。本文件把入口当普通函数调用（`__global__` 是空宏），
//   每个核按 `bn` 依次调一次 = 判题机上 `blockDim = bn` 的单核时序。
//
// 用例文件格式与 `build/research/2dtile/drv.cpp` **逐字相同**（`REF.dump_case` 写）：
//   N M D K ign {f16|f32} r bx by px* py* xhex yhex
// 输出文件格式也与它相同（`REF.load_out` 读）：
//   line1 = E，line2 = o0 的 E 个，line3 = o1 的 E 个
//
// 用法: drv1978 <case.txt> <out.txt> <bn> <small 0|1> <mode: A|B> [off8]
//   off8 : `out` 基址相对 32 B 边界的字节偏移（0/8/16/24），只为压 `Process()` 的慢路
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <cstdint>

// [v1981] 把指针抬到 a 字节对齐（a 必须是 2 的幂）
template <typename T>
static T *v1981_align(T *p, uintptr_t a) {
    return reinterpret_cast<T *>((reinterpret_cast<uintptr_t>(p) + (a - 1u)) & ~(a - 1u));
}

namespace AscendC {
int64_t g_bn_v = 1;
int64_t g_bid_v = 0;
inline int64_t GetBlockNum() { return g_bn_v; }
inline int64_t GetBlockIdx() { return g_bid_v; }
}  // namespace AscendC

struct CaseIn {
    int64_t N = 0, M = 0, D = 2, K = 0;
    float r = 0.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
    std::vector<uint8_t> xa, ya;          // [v1981] 32 B 对齐副本
    uint8_t *xp = nullptr;                 // [v1981] 入口闸要求 x & 31 == 0
    uint8_t *yp = nullptr;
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
static int64_t g_calls = 0;
// 未写哨兵：必须是**合法输出不可能取到的值**（合法值只有 -1 与 [0, max(n,m))）。
//   之前用 777 是错的：777 本身就是一个合法邻居下标，会把"写了"误判成"没写"。
static const int64_t SENT = -123456789;

// tiling 缓冲：16 个 uint32 真的只有 48 B 有用，但 shim 的 DataCopyPad 语义比真机宽松
//   （可能按元素数而非字节数解释 blockLen）⇒ 给足 256 字，越读也不会踩坏别的变量。
static std::vector<uint32_t> g_til;

template <typename DT_X, bool SMALL_US>
static void call_entry(CaseIn &c, uint8_t *outbase, uint8_t *tilbase) {
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xp);
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.yp);
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    radius<DT_X, SMALL_US>(reinterpret_cast<GM_ADDR>(xp), reinterpret_cast<GM_ADDR>(yp),
                           reinterpret_cast<GM_ADDR>(px), reinterpret_cast<GM_ADDR>(py),
                           reinterpret_cast<GM_ADDR>(outbase), (GM_ADDR)nullptr,
                           reinterpret_cast<GM_ADDR>(tilbase));
    ++g_calls;
}

template <bool SMALL_US>
static void run_all(CaseIn &c, uint8_t *outbase, int64_t bn) {
    if (c.D == 3) {
        if (c.fp16) { call_entry<half, SMALL_US>(c, outbase, (uint8_t *)g_til.data()); }
        else        { call_entry<float, SMALL_US>(c, outbase, (uint8_t *)g_til.data()); }
    } else {
        if (c.fp16) { call_entry<half, SMALL_US>(c, outbase, (uint8_t *)g_til.data()); }
        else        { call_entry<float, SMALL_US>(c, outbase, (uint8_t *)g_til.data()); }
    }
    (void)bn;
}

static void fill_tiling(CaseIn &c) {
    g_til.assign(256u, 0u);
    g_til[0] = (uint32_t)c.N;
    g_til[1] = (uint32_t)c.M;
    g_til[2] = (uint32_t)c.D;
    g_til[3] = (uint32_t)c.K;
    g_til[4] = (uint32_t)(c.px.size() - 1);   // bx
    g_til[5] = (uint32_t)(c.py.size() - 1);   // by
    g_til[6] = c.fp16 ? 1u : 0u;
    g_til[7] = c.ign ? 1u : 0u;
    const float r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
    uint32_t b;
    memcpy(&b, &r2, 4); g_til[8] = b;
    memcpy(&b, &c.r, 4); g_til[9] = b;
    g_til[10] = 0u;   // spin
    g_til[11] = 0u;   // qblk
}

int main(int argc, char **argv) {
    if (argc < 6) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <bn> <small 0|1> <A|B> [off8]   [-DV1981_PROBE 时打印 PROBE 行]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) { fprintf(stderr, "打不开用例文件: %s\n", argv[1]); return 2; }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) {
        std::string tok = io_tok(f);
        if (tok.empty()) { fprintf(stderr, "用例文件在第 %d 个 token 处截断\n", i + 1); fclose(f); return 2; }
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

    c.xa.assign(c.xbuf.size() + 64u, 0u);
    c.ya.assign(c.ybuf.size() + 64u, 0u);
    c.xp = v1981_align(c.xa.data(), 32u);
    c.yp = v1981_align(c.ya.data(), 32u);
    if (!c.xbuf.empty()) { memcpy(c.xp, c.xbuf.data(), c.xbuf.size()); }
    if (!c.ybuf.empty()) { memcpy(c.yp, c.ybuf.data(), c.ybuf.size()); }

    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N * c.D * isz || (int64_t)c.ybuf.size() != c.M * c.D * isz) {
        fprintf(stderr, "x/y 字节数不匹配 N*D*isz\n");
        return 2;
    }
    int64_t bn = atoll(argv[3]);
    if (bn < 1) { bn = 1; }
    const bool small = (atoll(argv[4]) != 0);
    const char mode = argv[5][0];
    const int64_t off8 = (argc > 6) ? atoll(argv[6]) : 0;
    const int64_t E = c.M * c.K;

    fill_tiling(c);

    // 输出缓冲：前 64 B 是 canary、末尾 64 B 是 canary；off8 只挪 o0 的基址
    const int64_t PAD = 64;
    std::vector<int64_t> bigv((size_t)(2 * E + 2 * PAD + 8 + 64), 424242);
    int64_t *big = v1981_align(bigv.data(), 256u);   // [v1981] out & 63 == 0（入口闸）
    __gm__ int64_t *base = big + PAD + off8 / 8;
    ::AscendC::g_bn_v = bn;

    if (mode == 'B') {
        // ---------- 结构模式：覆盖 + 跨核值一致性 ----------
        // 为什么不是"整行归属"：输出是 **两平面连成一条槽流**（o1 = o0 + E），E % 4 != 0 时
        //   平面 1 的 32 B 对齐只能靠 `ph1` 槽的接缝移位（`Process()` 慢路），**一行可以合法地
        //   被两个核各写一部分**。所以真正的安全性质只有两条：
        //     ① 每个槽至少被一个核写过（无洞 ⇒ 不漏写）；
        //     ② 同一槽被多个核写时，写的值必须相同（无撕裂）。
        std::vector<int64_t> acc((size_t)(2 * E), SENT);
        std::vector<int> owner((size_t)(2 * E), -1);
        int64_t dup = 0, conflict = 0;
        for (int64_t bid = 0; bid < bn; ++bid) {
            for (int64_t i = 0; i < 2 * E; ++i) { big[(size_t)(PAD + i)] = SENT; }
            ::AscendC::g_bid_v = bid;
            if (small) { run_all<true>(c, (uint8_t *)base, bn); }
            else       { run_all<false>(c, (uint8_t *)base, bn); }
            int64_t own = 0;
            int64_t lo0 = -1;
            for (int64_t i = 0; i < 2 * E; ++i) {
                const int64_t v = big[(size_t)(PAD + i)];
                if (v == SENT) { continue; }
                if (i < E && (lo0 < 0 || i < lo0)) { lo0 = i; }
                if (acc[(size_t)i] == SENT) {
                    acc[(size_t)i] = v;
                    owner[(size_t)i] = (int)bid;
                    ++own;
                } else {
                    ++dup;
                    if (acc[(size_t)i] != v) {
                        if (conflict < 4) {
                            fprintf(stderr, "FAIL 跨核值冲突: 平面%d 槽 %lld: bid=%d 写 %lld / bid=%lld 写 %lld\n",
                                    (i < E) ? 0 : 1, (long long)((i < E) ? i : (i - E)),
                                    owner[(size_t)i], (long long)acc[(size_t)i],
                                    (long long)bid, (long long)v);
                        }
                        ++conflict;
                    }
                }
            }
            if (own > 0 && lo0 >= 0 && (lo0 & 7) != 0) {
                fprintf(stderr, "WARN bid=%lld 平面0 首个写位置 %lld 不是 8 槽(64 B)倍数\n",
                        (long long)bid, (long long)lo0);
            }
            fprintf(stderr, "CORE bid=%lld owned=%lld\n", (long long)bid, (long long)own);
        }
        int64_t hole0 = 0, hole1 = 0, live = 0;
        for (int64_t i = 0; i < 2 * E; ++i) {
            if (owner[(size_t)i] < 0) { if (i < E) { ++hole0; } else { ++hole1; } }
            else { ++live; }
        }
        fprintf(stderr, "STRUCT slots=%lld 覆盖=%lld 洞o0=%lld 洞o1=%lld 跨核重复=%lld 值冲突=%lld calls=%lld\n",
                (long long)(2 * E), (long long)live, (long long)hole0, (long long)hole1,
                (long long)dup, (long long)conflict, (long long)g_calls);
        if (hole0 != 0 || hole1 != 0 || conflict != 0) { ++g_fail; }
        // 结构模式也要落一份全核数据给 Python 对拍（重跑一遍 mode A 的语义）
        for (int64_t i = 0; i < 2 * E; ++i) { big[(size_t)(PAD + i)] = SENT; }
        for (int64_t bid = 0; bid < bn; ++bid) {
            ::AscendC::g_bid_v = bid;
            if (small) { run_all<true>(c, (uint8_t *)base, bn); }
            else       { run_all<false>(c, (uint8_t *)base, bn); }
        }
    } else {
        for (int64_t i = 0; i < 2 * E; ++i) { big[(size_t)(PAD + i)] = SENT; }
        for (int64_t bid = 0; bid < bn; ++bid) {
            ::AscendC::g_bid_v = bid;
            if (small) { run_all<true>(c, (uint8_t *)base, bn); }
            else       { run_all<false>(c, (uint8_t *)base, bn); }
        }
    }

    for (int64_t k = 0; k < PAD; ++k) {
        if (big[(size_t)k] != 424242 || big[(size_t)(PAD + 2 * E + 8 + k)] != 424242) {
            fprintf(stderr, "FAIL canary 越界写\n");
            ++g_fail;
            break;
        }
    }
    fprintf(stderr, "STAT calls=%lld E=%lld bn=%lld small=%d mode=%c off8=%lld\n",
            (long long)g_calls, (long long)E, (long long)bn, (int)small, mode, (long long)off8);

#ifdef V1981_PROBE
    {
        int call = 0, hit = 0, hitCores = 0;
        for (int i = 0; i < 64; ++i) { call += g_probe_call[i]; hit += g_probe_hit[i]; }
        for (int64_t b2 = 0; b2 < bn && b2 < 64; ++b2) {
            if (g_probe_hit[(int)b2] > 0) { ++hitCores; }
        }
        fprintf(stderr, "PROBE call=%d hit=%d hitCores=%d bn=%lld\n",
                call, hit, hitCores, (long long)bn);
        for (int64_t b2 = 0; b2 < bn && b2 < 64; ++b2) {
            fprintf(stderr, "PROBE bid=%lld call=%d hit=%d\n",
                    (long long)b2, g_probe_call[(int)b2], g_probe_hit[(int)b2]);
        }
    }
#endif
    FILE *o = fopen(argv[2], "wb");
    if (!o) { fprintf(stderr, "打不开输出文件: %s\n", argv[2]); return 2; }
    fprintf(o, "%lld\n", (long long)E);
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)big[(size_t)(PAD + i)]); }
    fprintf(o, "\n");
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)big[(size_t)(PAD + E + i)]); }
    fprintf(o, "\n");
    fclose(o);
    return (g_fail == 0) ? 0 : 1;
}
