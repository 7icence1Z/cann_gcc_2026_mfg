// 独立 PC 对拍驱动（只用于 scratch 实验，不参与提交面）。
//
// 目的：验证「probe / bhead 这两个语义开关在 seg==false 的单批输入上是构造性 no-op」，
// 并反过来证明实验有功效（同一输入改 seg=true 时输出必须变）。
//
// 与 tools/radius_hostsim.py 的差别（这正是我们要绕过的局限）：
//   hostsim 的 run_kernel() 从不设置 args_.probe / args_.bhead，二者恒为结构体默认值 false，
//   且从不调用 op_host/SetTiling() ⇒ 本地根本走不到 v313 三区路径与 v323 bhead 路径。
//   本驱动把 probe/bhead/seg 都做成命令行参数，直接写进 RadiusCoreArgs。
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

#include "core.inc"

static uint16_t f2h(float f) {
    uint32_t u;
    std::memcpy(&u, &f, 4);
    const uint32_t s = (u >> 16) & 0x8000u;
    int32_t e = (int32_t)((u >> 23) & 0xFFu) - 127 + 15;
    uint32_t m = u & 0x7FFFFFu;
    if (e <= 0) { return (uint16_t)s; }
    if (e >= 31) { return (uint16_t)(s | 0x7C00u); }
    uint32_t half = s | ((uint32_t)e << 10) | (m >> 13);
    return (uint16_t)half;
}

int main(int argc, char **argv) {
    if (argc < 13) {
        std::fprintf(stderr, "usage: %s N M D K IGN FP16 R BX BY SEED PROBE BHEAD [BN] [EMPTYB]\n", argv[0]);
        return 2;
    }
    const int64_t N = std::atoll(argv[1]);
    const int64_t M = std::atoll(argv[2]);
    const int64_t D = std::atoll(argv[3]);
    const int64_t K = std::atoll(argv[4]);
    const int64_t IGN = std::atoll(argv[5]);
    const int64_t FP16 = std::atoll(argv[6]);
    const float R = (float)std::atof(argv[7]);
    const int64_t BX = std::atoll(argv[8]);
    const int64_t BY = std::atoll(argv[9]);
    const uint32_t SEED = (uint32_t)std::atoll(argv[10]);
    const int PROBE = std::atoi(argv[11]);
    const int BHEAD = std::atoi(argv[12]);
    const int64_t BN = (argc > 13) ? std::atoll(argv[13]) : 1;
    const int EMPTYB = (argc > 14) ? std::atoi(argv[14]) : 0;   // 1 = 造空批（px[b]==px[b+1]）

    std::mt19937_64 rng(SEED);
    std::uniform_real_distribution<double> ud(0.0, 1.0);

    // x/y：格点上的随机点（格点保证 fp16 也精确可表示 ⇒ 编码不会引入额外误差）
    std::vector<float> xv((size_t)(N * D)), yv((size_t)(M * D));
    for (size_t t = 0; t < xv.size(); ++t) { xv[t] = (float)((int)(ud(rng) * 64.0) * 0.25); }
    for (size_t t = 0; t < yv.size(); ++t) { yv[t] = (float)((int)(ud(rng) * 64.0) * 0.25); }

    // ptr_x / ptr_y：随机单调不减划分（可含空批）
    std::vector<int64_t> px((size_t)BX + 1, 0), py((size_t)BY + 1, 0);
    for (int64_t b = 1; b <= BX; ++b) {
        int64_t add = (int64_t)(ud(rng) * (double)(N / (BX > 0 ? BX : 1) + 1));
        if (EMPTYB && (b % 3) == 0) { add = 0; }
        px[(size_t)b] = px[(size_t)b - 1] + add;
    }
    px[(size_t)BX] = N;   // 题面 L267：ptr_x[Bx] = N
    for (int64_t b = 1; b <= BY; ++b) {
        int64_t add = (int64_t)(ud(rng) * (double)(M / (BY > 0 ? BY : 1) + 1));
        if (EMPTYB && (b % 2) == 0) { add = 0; }
        py[(size_t)b] = py[(size_t)b - 1] + add;
    }
    py[(size_t)BY] = M;   // 题面 L268：ptr_y[By] = M

    std::vector<uint8_t> xb, yb;
    if (FP16) {
        xb.resize((size_t)(N * D * 2));
        yb.resize((size_t)(M * D * 2));
        for (size_t t = 0; t < xv.size(); ++t) { uint16_t h = f2h(xv[t]); std::memcpy(&xb[t * 2], &h, 2); }
        for (size_t t = 0; t < yv.size(); ++t) { uint16_t h = f2h(yv[t]); std::memcpy(&yb[t * 2], &h, 2); }
    } else {
        xb.resize((size_t)(N * D * 4));
        yb.resize((size_t)(M * D * 4));
        std::memcpy(xb.data(), xv.data(), xb.size());
        std::memcpy(yb.data(), yv.data(), yb.size());
    }

    const int64_t E = M * K;
    std::vector<int64_t> out((size_t)(2 * E), 777);
    __gm__ uint8_t *xp = (__gm__ uint8_t *)xb.data();
    __gm__ uint8_t *yp = (__gm__ uint8_t *)yb.data();
    __gm__ int64_t *ppx = (__gm__ int64_t *)px.data();
    __gm__ int64_t *ppy = (__gm__ int64_t *)py.data();
    __gm__ int64_t *o0 = out.data();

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
    }
    std::printf("%lld\n", (long long)E);
    for (int64_t t = 0; t < E; ++t) { std::printf("%lld\n", (long long)out[(size_t)t]); }
    for (int64_t t = 0; t < E; ++t) { std::printf("%lld\n", (long long)out[(size_t)(E + t)]); }
    return 0;
}
