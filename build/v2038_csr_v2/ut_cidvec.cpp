// [v2038] 单元测试：向量化 cid（RadiusCsrGTab + RadiusCsrCidVec）与标量 RadiusCsrCid 逐点对拍。
//   目的：把"40 核 A/B 失败"归因到 cid 数值 / Gather 平面 / 算子语义中的哪一个。
//   用法：g++ -O1 -std=c++17 ut_cidvec.cpp -o ut_cidvec.exe && ./ut_cidvec.exe
#define __aicore__
#define __gm__
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include "../research/2dtile/shim2dt.h"
using namespace AscendC;

struct U {
    LocalTensor<float> dd, tmp, ppj, raw, hrow;
};

static void CsrGTab(LocalTensor<int32_t> tab, int32_t dd4) {
    tab.SetValue(0u, 0);
    tab.SetValue(1u, dd4);
    PipeBarrier<PIPE_ALL>();
    int32_t half = 2;
    while (half < 512) {
        Adds(tab[half], tab, dd4 * half, (uint32_t)half);
        half <<= 1;
    }
    PipeBarrier<PIPE_V>();
}

template <int DD>
static void CidVec(U &u, const LocalTensor<uint32_t> &gtab, int32_t len,
                   const float *mn, const float *iv, const int32_t *gn,
                   int32_t gx, int32_t gxy) {
    const uint32_t nu = (uint32_t)len;
    Gather(u.dd,  u.raw, gtab, 0u, nu);
    Gather(u.tmp, u.raw, gtab, 4u, nu);
    if (DD == 3) { Gather(u.ppj, u.raw, gtab, 8u, nu); }
    PipeBarrier<PIPE_V>();
    Adds(u.dd,  u.dd,  -mn[0], nu);
    Muls(u.dd,  u.dd,  iv[0], nu);
    Maxs(u.dd,  u.dd,  0.0f, nu);
    Mins(u.dd,  u.dd,  (float)(int32_t)(gn[0] - 1), nu);
    Adds(u.tmp, u.tmp, -mn[1], nu);
    Muls(u.tmp, u.tmp, iv[1], nu);
    Maxs(u.tmp, u.tmp, 0.0f, nu);
    Mins(u.tmp, u.tmp, (float)(int32_t)(gn[1] - 1), nu);
    if (DD == 3) {
        Adds(u.ppj, u.ppj, -mn[2], nu);
        Muls(u.ppj, u.ppj, iv[2], nu);
        Maxs(u.ppj, u.ppj, 0.0f, nu);
        Mins(u.ppj, u.ppj, (float)(int32_t)(gn[2] - 1), nu);
    }
    PipeBarrier<PIPE_V>();
    Muls(u.tmp, u.tmp, (float)(int32_t)gx, nu);
    if (DD == 3) {
        Add(u.dd, u.dd, u.tmp, nu);
        Muls(u.ppj, u.ppj, (float)(int32_t)gxy, nu);
        Add(u.ppj, u.ppj, u.dd, nu);
    } else {
        Add(u.ppj, u.dd, u.tmp, nu);
    }
    PipeBarrier<PIPE_ALL>();
}

static int32_t CidScalar(const float *mn, const float *iv, const int32_t *gn,
                         int DD, float x, float y, float z) {
    int32_t ix = (int32_t)((x - mn[0]) * iv[0]);
    int32_t iy = (int32_t)((y - mn[1]) * iv[1]);
    int32_t iz = (DD == 3) ? (int32_t)((z - mn[2]) * iv[2]) : 0;
    ix = ix < 0 ? 0 : (ix >= gn[0] ? gn[0] - 1 : ix);
    iy = iy < 0 ? 0 : (iy >= gn[1] ? gn[1] - 1 : iy);
    iz = iz < 0 ? 0 : (iz >= gn[2] ? gn[2] - 1 : iz);
    return ix + iy * gn[0] + iz * gn[0] * gn[1];
}

int main() {
    float mn[3] = {0.0f, 0.0f, 0.0f};
    float iv[3] = {3.2f, 3.2f, 3.2f};
    int32_t gn[3] = {32, 32, 32};
    const int32_t gx = 32, gxy = 32 * 32;
    srand(7);
    for (int DD = 2; DD <= 3; ++DD) {
        U u;
        u.raw  = LocalTensor<float>(TPosition::VECCALC, 163328u, 1536u);
        u.dd   = LocalTensor<float>(TPosition::VECCALC, 111616u, 4096u);
        u.tmp  = LocalTensor<float>(TPosition::VECCALC, 128000u, 4096u);
        u.ppj  = LocalTensor<float>(TPosition::VECCALC, 95232u, 4096u);
        u.hrow = LocalTensor<float>(TPosition::VECCALC, 40960u, 1280u);
        int bad = 0, tested = 0;
        for (int trial = 0; trial < 200; ++trial) {
            const int len = 1 + (rand() % 512);
            for (int t = 0; t < len; ++t)
                for (int d = 0; d < DD; ++d)
                    u.raw.SetValue((uint32_t)(t * DD + d), -2.0f + 14.0f * ((float)(rand() % 1000) / 999.0f));
            CsrGTab(u.hrow.ReinterpretCast<int32_t>(), DD * 4);
            LocalTensor<uint32_t> gtb = u.hrow.ReinterpretCast<uint32_t>();
            if (DD == 2) { CidVec<2>(u, gtb, len, mn, iv, gn, gx, gxy); }
            else         { CidVec<3>(u, gtb, len, mn, iv, gn, gx, gxy); }
            for (int t = 0; t < len; ++t) {
                const float x = u.raw.GetValue((uint32_t)(t * DD + 0));
                const float y = u.raw.GetValue((uint32_t)(t * DD + 1));
                const float z = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
                const int32_t ref = CidScalar(mn, iv, gn, DD, x, y, z);
                const int32_t got = (int32_t)u.ppj.GetValue((uint32_t)t);
                ++tested;
                if (ref != got) {
                    if (bad < 6)
                        printf("  DD=%d trial=%d len=%d t=%d ref=%d got=%d  x=%.6f y=%.6f z=%.6f"
                               "  planes: dx=%.6f ty=%.6f pz=%.6f\n",
                               DD, trial, len, t, ref, got, (double)x, (double)y, (double)z,
                               (double)u.dd.GetValue((uint32_t)t), (double)u.tmp.GetValue((uint32_t)t),
                               (double)u.ppj.GetValue((uint32_t)t));
                    ++bad;
                }
            }
        }
        printf("DD=%d tested=%d bad=%d  %s\n", DD, tested, bad, bad == 0 ? "OK" : "MISMATCH");
    }
    return 0;
}
