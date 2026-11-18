// radius CPU 调试驱动（tikicpulib / ICPU_RUN_KF）—— 把**真 kernel** 在 PC 上跑一遍，回读整块 out。
//
// 用法: ut <tag> <bn> <bx> <by> <n> <m> <d> <k> <r> <seed> [ignoreSame]
//
// 判题机只回传 precision 一个数字；这里能拿到每个槽的 (row0,row1)，才能做逐槽对拍。
// out 预填 7777（哨兵）：仍为 7777 的槽 = kernel 一个字节都没写，比判题机的 0 预填更有信息。
//
// 来源：2026-11-18 在 CANNLab CPU 实例（CANN 9.0.0）上跑通。
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "tikicpulib.h"

// ---- CPU 调试补丁 ----
// CANN 9.0.0 的 tikicpulib 头集**不提供** GET_TILING_DATA_WITH_STRUCT（那是 NPU 侧 tiling 宏）。
// 语义等价的最小替代：把 host 传进来的 tiling GM buffer 原样拷成同名结构体。
// 只在本地 UT 生效，不影响提交包（提交包由 ccec 编，用的是真宏）。
#ifndef GET_TILING_DATA_WITH_STRUCT
#define GET_TILING_DATA_WITH_STRUCT(structType, varName, tilingPtr) \
    structType varName;                                             \
    std::memcpy(&varName, (const void*)(tilingPtr), sizeof(structType))
#endif

#include "radius_cur.cpp"   // 由 run.sh 拷进来的当前变体 kernel（模板需要在本 TU 内可见才能实例化）

static const int64_t kPrefill = 7777;

static uint64_t g_lcg = 1;
static inline uint32_t nextu()
{
    g_lcg = g_lcg * 6364136223846793005ULL + 1442695040888963407ULL;
    return static_cast<uint32_t>(g_lcg >> 33);
}

// 把 total 平均分成 parts 段，返回第 idx 段的长度（余数优先给前面的段）
static int64_t share(int64_t total, int64_t parts, int64_t idx)
{
    return total / parts + ((idx < total % parts) ? 1 : 0);
}

int main(int argc, char** argv)
{
    if (argc < 11) {
        printf("usage: ut tag bn bx by n m d k r seed [ignoreSame]\n");
        return 2;
    }
    const std::string tag = argv[1];
    const int64_t bn = atoll(argv[2]);
    const int64_t bx = atoll(argv[3]);
    const int64_t by = atoll(argv[4]);
    const int64_t n = atoll(argv[5]);
    const int64_t m = atoll(argv[6]);
    const int64_t d = atoll(argv[7]);
    const int64_t k = atoll(argv[8]);
    const float r = static_cast<float>(atof(argv[9]));
    const int64_t seed = atoll(argv[10]);
    const int64_t ign = (argc > 11) ? atoll(argv[11]) : 0;
    const int64_t E = m * k;

    // ---------------- 造输入（确定性 LCG，坐标取 [0,16) 的整数 ⇒ d2 精确，无浮点抖动） ----------------
    std::vector<float> x(static_cast<size_t>(n * d), 0.0f);
    std::vector<float> y(static_cast<size_t>(m * d), 0.0f);
    std::vector<int64_t> px(static_cast<size_t>(bx + 1), 0);
    std::vector<int64_t> py(static_cast<size_t>(by + 1), 0);
    g_lcg = static_cast<uint64_t>(seed) * 0x9E3779B97F4A7C15ULL + 1ULL;
    for (int64_t b = 1; b <= bx; ++b) { px[b] = px[b - 1] + share(n, bx, b - 1); }
    for (int64_t b = 1; b <= by; ++b) { py[b] = py[b - 1] + share(m, by, b - 1); }
    for (int64_t i = 0; i < n * d; ++i) { x[static_cast<size_t>(i)] = static_cast<float>(nextu() % 16u); }
    for (int64_t i = 0; i < m * d; ++i) { y[static_cast<size_t>(i)] = static_cast<float>(nextu() % 16u); }

    // ---------------- tiling ----------------
    RadiusTilingData td;
    memset(&td, 0, sizeof(td));
    td.n = static_cast<uint32_t>(n);
    td.m = static_cast<uint32_t>(m);
    td.d = static_cast<uint32_t>(d);
    td.k = static_cast<uint32_t>(k);
    td.bx = static_cast<uint32_t>(bx);
    td.by = static_cast<uint32_t>(by);
    td.isFp16 = 0u;
    td.ignoreSame = static_cast<uint32_t>(ign);
    td.r2 = r * r;
    td.r = r;

    // ---------------- GM + 跑 kernel ----------------
    GM_ADDR gx = (GM_ADDR)AscendC::GmAlloc(static_cast<size_t>(n * d * 4));
    GM_ADDR gy = (GM_ADDR)AscendC::GmAlloc(static_cast<size_t>(m * d * 4));
    GM_ADDR gpx = (GM_ADDR)AscendC::GmAlloc(static_cast<size_t>((bx + 1) * 8));
    GM_ADDR gpy = (GM_ADDR)AscendC::GmAlloc(static_cast<size_t>((by + 1) * 8));
    GM_ADDR gout = (GM_ADDR)AscendC::GmAlloc(static_cast<size_t>(2 * E * 8));
    GM_ADDR gws = (GM_ADDR)AscendC::GmAlloc(static_cast<size_t>(64));
    GM_ADDR gtd = (GM_ADDR)AscendC::GmAlloc(sizeof(RadiusTilingData));

    memcpy(gx, x.data(), static_cast<size_t>(n * d * 4));
    memcpy(gy, y.data(), static_cast<size_t>(m * d * 4));
    memcpy(gpx, px.data(), static_cast<size_t>((bx + 1) * 8));
    memcpy(gpy, py.data(), static_cast<size_t>((by + 1) * 8));
    memcpy(gtd, &td, sizeof(RadiusTilingData));
    memset(gws, 0, 64);
    int64_t* hout = reinterpret_cast<int64_t*>(gout);
    for (int64_t i = 0; i < 2 * E; ++i) { hout[i] = kPrefill; }

    AscendC::SetKernelMode(KernelMode::AIV_MODE);
    ICPU_SET_TILING_KEY(0);
    ICPU_RUN_KF(radius<float>, bn, gx, gy, gpx, gpy, gout, gws, gtd);

    // ---------------- 落盘 ----------------
    char path[512];
    snprintf(path, sizeof(path), "out/%s.out.txt", tag.c_str());
    FILE* f = fopen(path, "wb");
    if (f == nullptr) { printf("ERR cannot open %s\n", path); return 3; }
    fprintf(f, "CASE tag=%s bn=%lld bx=%lld by=%lld n=%lld m=%lld d=%lld k=%lld r=%g ign=%lld seed=%lld E=%lld prefill=%lld\n",
            tag.c_str(), (long long)bn, (long long)bx, (long long)by, (long long)n, (long long)m, (long long)d,
            (long long)k, (double)r, (long long)ign, (long long)seed, (long long)E, (long long)kPrefill);
    int64_t written = 0;
    for (int64_t s = 0; s < E; ++s) {
        const int64_t r0 = hout[s];
        const int64_t r1 = hout[E + s];
        if (r0 != kPrefill || r1 != kPrefill) { ++written; }
        fprintf(f, "SLOT %lld %lld %lld\n", (long long)s, (long long)r0, (long long)r1);
    }
    fclose(f);

    snprintf(path, sizeof(path), "out/%s.in.txt", tag.c_str());
    f = fopen(path, "wb");
    if (f == nullptr) { printf("ERR cannot open %s\n", path); return 3; }
    fprintf(f, "CASE tag=%s seed=%lld n=%lld m=%lld d=%lld k=%lld bx=%lld by=%lld r=%g ign=%lld\n",
            tag.c_str(), (long long)seed, (long long)n, (long long)m, (long long)d, (long long)k,
            (long long)bx, (long long)by, (double)r, (long long)ign);
    fprintf(f, "X");
    for (int64_t i = 0; i < n * d; ++i) { fprintf(f, " %g", (double)x[static_cast<size_t>(i)]); }
    fprintf(f, "\nY");
    for (int64_t i = 0; i < m * d; ++i) { fprintf(f, " %g", (double)y[static_cast<size_t>(i)]); }
    fprintf(f, "\nPX");
    for (int64_t i = 0; i <= bx; ++i) { fprintf(f, " %lld", (long long)px[static_cast<size_t>(i)]); }
    fprintf(f, "\nPY");
    for (int64_t i = 0; i <= by; ++i) { fprintf(f, " %lld", (long long)py[static_cast<size_t>(i)]); }
    fprintf(f, "\n");
    fclose(f);

    printf("OK tag=%s bn=%lld E=%lld written=%lld/%lld\n", tag.c_str(), (long long)bn, (long long)E,
           (long long)written, (long long)E);
    return 0;
}
