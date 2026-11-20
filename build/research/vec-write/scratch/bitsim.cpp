// 写侧等价性模拟器（只用于 build/research/vec-write/scratch/，不参与提交面）
//
// 目的：证明「K 次标量 GM 写 → UB 暂存 + 一次 DataCopy」在**字节级**与原 kernel 完全一致，
//       并把 32 B 落盘粒度、burst 长度/起址对齐、写序单调唯一做成**机器断言**（本地 hostsim 查不出这些）。
//
// 三组对照（同一份 case 生成器、同一段 CORE 扫描代码，只有 RADIUS_EMIT 宏不同）：
//   MODE 0 : 直写 GM（等价于 v324 原样）
//   MODE 1 : 写进 UB 暂存区，攒满 cap 槽就"发一次 DMA"（拷 used*8 字节）
//   MODE 2 : 同 MODE 1，但 DMA 按真机 **32 B 向上取整**落盘（用来演示风险，期望 FAIL）
//
// 编译：g++ -O2 -std=c++17 bitsim.cpp -o bitsim.exe
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
#include <random>
#include <limits>

#define __aicore__
#define __gm__

// ---------------- 全局状态（必须定义在 include 之前，供 RADIUS_EMIT* 使用） ----------------
struct SimStage {
    __gm__ int64_t *o[2];        // 两行行首
    std::vector<int64_t> ub[2];  // 暂存区（两行各 cap 槽）
    int64_t cap;                 // 容量（槽数）
    int64_t base;                // 缓冲第 0 槽的全局槽号
    int64_t used;                // 缓冲里已有多少槽
    int64_t cur;                 // 当前正在填的那一槽（-1 = 空）
    long long nScalar;
    long long nDma;
    long long nByte;
    long long burstMax;
    long long nSkip;      // MODE 4：被预填替代、不再下值的空槽数
};

static void sim_begin_chunk(void);

static SimStage g_st;
static int g_mode = 0;
static int g_fatal = 0;

static void sim_fatal(const char *why, long long a, long long b) {
    if (!g_fatal) { std::fprintf(stderr, "FATAL %s (a=%lld b=%lld)\n", why, a, b); }
    g_fatal = 1;
}

// 把暂存区 [base, base+used) 一次搬出去（两行各一发）
static void sim_flush(void) {
    SimStage &st = g_st;
    if (st.used <= 0) { return; }
    // 硬不变量 1：只整 8 槽（=64 B）成发 ⇒ burst 字节数必是 32 B 的倍数
    if ((st.used & 7) != 0) { sim_fatal("burst 长度不是 8 槽整数倍", st.used, 0); }
    // 硬不变量 2：起址 8 槽对齐
    if ((st.base & 7) != 0) { sim_fatal("burst 起址不是 8 槽对齐", st.base, 0); }
    const size_t n = (size_t)st.used * 8u;
    for (int r = 0; r < 2; ++r) {
        if (g_mode == 2) {
            const size_t up = ((n + 31u) / 32u) * 32u;   // 真机 32 B 向上取整
            std::memcpy((void *)(st.o[r] + st.base), (const void *)st.ub[r].data(), up);
        } else {
            std::memcpy((void *)(st.o[r] + st.base), (const void *)st.ub[r].data(), n);
        }
    }
    ++st.nDma;
    st.nByte += (long long)n * 2;
    if ((long long)n > st.burstMax) { st.burstMax = (long long)n; }
    st.used = 0;
    st.cur = -1;
}

// 一张新 buffer 开始用：MODE 4 先把整张预填成 (-1,-1)（真机是一条 Duplicate）
static void sim_begin_chunk(void) {
    if (g_mode != 4) { return; }
    for (int r = 0; r < 2; ++r) {
        for (int64_t t = 0; t < g_st.cap; ++t) { g_st.ub[r][(size_t)t] = -1; }
    }
}

static void sim_put(int row, int64_t s, int64_t v, bool skip) {
    SimStage &st = g_st;
    if (g_mode == 0) { st.o[row][s] = v; ++st.nScalar; return; }
    int64_t idx;
    if (st.used == 0) {
        st.base = s; st.used = 1; st.cur = s; idx = 0;
        sim_begin_chunk();                        // 该张的上一轮 DMA 是否已结束 + （可选）预填
    } else if (s == st.base + st.used) {          // 下一槽
        st.cur = s; ++st.used; idx = st.used - 1;
        if (st.used > st.cap) {                   // 溢流：先把满的 cap 打出去
            st.used = st.cap; sim_flush(); st.base = s; st.used = 1; st.cur = s; idx = 0;
            sim_begin_chunk();
        }
    } else if (s == st.cur) {                     // 同一槽的另一行
        idx = st.used - 1;
    } else {
        sim_fatal("写序既非连续也不重复", s, st.cur);
        return;
    }
    if (!skip) { st.ub[row][(size_t)idx] = v; ++st.nScalar; }
    else { ++st.nSkip; }
}

#define RADIUS_EMIT0(s, v) sim_put(0, (s), (v), false)
#define RADIUS_EMIT1(s, v) sim_put(1, (s), (v), false)
#define RADIUS_EMIT_EMPTY(s) do { sim_put(0, (s), -1, g_mode == 4); \
                                  sim_put(1, (s), -1, g_mode == 4); } while (0)

#ifdef PRISTINE
#include "core.inc"      // 原样 CORE：o0[s] = vi 直写（证明"打宏"这一步是惰性的）
#else
#include "core_p.inc"
#endif

static uint16_t f2h(float f) {
    uint32_t u;
    std::memcpy(&u, &f, 4);
    const uint32_t s = (u >> 16) & 0x8000u;
    int32_t e = (int32_t)((u >> 23) & 0xFFu) - 127 + 15;
    uint32_t m = u & 0x7FFFFFu;
    if (e <= 0) { return (uint16_t)s; }
    if (e >= 31) { return (uint16_t)(s | 0x7C00u); }
    return (uint16_t)(s | ((uint32_t)e << 10) | (m >> 13));
}

int main(int argc, char **argv) {
    if (argc < 15) {
        std::fprintf(stderr, "usage: %s MODE CAP N M D K IGN FP16 R BX BY PROBE BHEAD SEED [BN]\n", argv[0]);
        return 2;
    }
    g_mode = std::atoi(argv[1]);
    const int64_t CAP = std::atoll(argv[2]);
    const int64_t N = std::atoll(argv[3]);
    const int64_t M = std::atoll(argv[4]);
    const int64_t D = std::atoll(argv[5]);
    const int64_t K = std::atoll(argv[6]);
    const int64_t IGN = std::atoll(argv[7]);
    const int64_t FP16 = std::atoll(argv[8]);
    const float R = (float)std::atof(argv[9]);
    const int64_t BX = std::atoll(argv[10]);
    const int64_t BY = std::atoll(argv[11]);
    const int PROBE = std::atoi(argv[12]);
    const int BHEAD = std::atoi(argv[13]);
    const uint32_t SEED = (uint32_t)std::atoll(argv[14]);
    const int64_t BN = (argc > 15) ? std::atoll(argv[15]) : 1;

    std::mt19937_64 rng(SEED);
    std::uniform_real_distribution<double> ud(0.0, 1.0);
    std::vector<float> xv((size_t)(N * D)), yv((size_t)(M * D));
    for (size_t t = 0; t < xv.size(); ++t) { xv[t] = (float)((int)(ud(rng) * 64.0) * 0.25); }
    for (size_t t = 0; t < yv.size(); ++t) { yv[t] = (float)((int)(ud(rng) * 64.0) * 0.25); }

    std::vector<int64_t> px((size_t)BX + 1, 0), py((size_t)BY + 1, 0);
    for (int64_t b = 1; b <= BX; ++b) {
        px[(size_t)b] = px[(size_t)b - 1] + (int64_t)(ud(rng) * (double)(N / BX + 1));
    }
    px[(size_t)BX] = N;
    for (int64_t b = 1; b <= BY; ++b) {
        py[(size_t)b] = py[(size_t)b - 1] + (int64_t)(ud(rng) * (double)(M / BY + 1));
    }
    py[(size_t)BY] = M;

    std::vector<uint8_t> xraw, yraw;
    if (FP16) {
        xraw.resize((size_t)(N * D * 2));
        yraw.resize((size_t)(M * D * 2));
        for (size_t t = 0; t < xv.size(); ++t) { uint16_t h = f2h(xv[t]); std::memcpy(&xraw[t * 2], &h, 2); }
        for (size_t t = 0; t < yv.size(); ++t) { uint16_t h = f2h(yv[t]); std::memcpy(&yraw[t * 2], &h, 2); }
    } else {
        xraw.resize((size_t)(N * D * 4));
        yraw.resize((size_t)(M * D * 4));
        std::memcpy(xraw.data(), xv.data(), xraw.size());
        std::memcpy(yraw.data(), yv.data(), yraw.size());
    }

    const int64_t E = M * K;
    // +16 槽尾部余量：MODE 2 的 32 B 向上取整模型会探出边界，给它一块可写的垃圾区
    std::vector<int64_t> out((size_t)(2 * E + 16), 777);   // 777 = "没写过"哨兵

    __gm__ uint8_t *xp = (__gm__ uint8_t *)xraw.data();
    __gm__ uint8_t *yp = (__gm__ uint8_t *)yraw.data();
    __gm__ int64_t *ppx = (__gm__ int64_t *)px.data();
    __gm__ int64_t *ppy = (__gm__ int64_t *)py.data();
    __gm__ int64_t *o0 = out.data();

    std::vector<int64_t> ubstore[2];
    for (int r = 0; r < 2; ++r) {
        ubstore[r].assign((size_t)CAP + 8, 0);
        g_st.ub[r] = ubstore[r];
    }
    g_st.o[0] = o0;
    g_st.o[1] = o0 + E;
    g_st.cap = CAP;
    g_st.base = 0;
    g_st.used = 0;
    g_st.cur = -1;
    g_st.nScalar = g_st.nDma = g_st.nByte = g_st.burstMax = g_st.nSkip = 0;

    for (int64_t bid = 0; bid < BN; ++bid) {
        RadiusCoreArgs a;
        a.m = M; a.k = K; a.n = N;
        a.bx = BX; a.by = BY;
        a.q0 = M * bid / BN;
        a.q1 = M * (bid + 1) / BN;
        if (a.q0 >= a.q1) { continue; }
        a.r = R;
        a.r2 = (R > 0.0f) ? (R * R) : 0.0f;
        a.ignSame = (IGN != 0);
        a.seg = (BX > 1) || (BY > 1);
        a.probe = (PROBE != 0);
        a.bhead = (BHEAD != 0);
        a.x = xp; a.y = yp; a.px = ppx; a.py = ppy;
        a.o0 = o0; a.o1 = o0 + E;
        if (D == 3) {
            if (FP16) { RadiusRunRange<3, true>(a); } else { RadiusRunRange<3, false>(a); }
        } else {
            if (FP16) { RadiusRunRange<2, true>(a); } else { RadiusRunRange<2, false>(a); }
        }
        if (g_mode != 0) { sim_flush(); g_st.base = 0; g_st.used = 0; g_st.cur = -1; }
    }

    std::fprintf(stderr, "STAT mode=%d cap=%lld scalar=%lld skip=%lld dma=%lld bytes=%lld burstMax=%lld\n",
                 g_mode, (long long)CAP, g_st.nScalar, g_st.nSkip, g_st.nDma, g_st.nByte, g_st.burstMax);
    if (g_fatal) { std::fprintf(stderr, "FAIL\n"); return 3; }
    std::printf("%lld\n", (long long)E);
    for (int64_t t = 0; t < E; ++t) { std::printf("%lld\n", (long long)out[(size_t)t]); }
    for (int64_t t = 0; t < E; ++t) { std::printf("%lld\n", (long long)out[(size_t)(E + t)]); }
    return 0;
}
