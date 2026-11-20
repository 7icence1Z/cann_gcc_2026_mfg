// coldab — 真机 A/B：冷首发 vs 预热 median/min，fp32/fp16 都可选，输出 OUTBIN 指纹。
//   argv: <tag> <md5> <fp16 0|1> <m> <K> <n> <reps>
//   语义与 c1 同构：单批 (px=[0,n], py=[0,m])、D=3、r 由 c1 填充率 12.125% 反解。
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <algorithm>
#include <ctime>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

#define CK(expr) do { int _r = (int)(expr); if (_r != 0) { \
    printf("FAIL %s -> %d  msg=%s\n", #expr, _r, aclGetRecentErrMsg()); return 2; } } while (0)

static unsigned long long RS = 88172645463325252ULL;
static double urand()
{
    RS ^= RS << 13; RS ^= RS >> 7; RS ^= RS << 17;
    return (double)((RS >> 11) & ((1ULL << 53) - 1)) / (double)(1ULL << 53);
}

static unsigned short f2h(float f)
{
    unsigned x;
    memcpy(&x, &f, 4);
    unsigned s = (x >> 16) & 0x8000u;
    int e = (int)((x >> 23) & 0xffu) - 127 + 15;
    unsigned m = x & 0x7fffffu;
    if (e <= 0) { return (unsigned short)s; }
    if (e >= 31) { return (unsigned short)(s | 0x7c00u); }
    return (unsigned short)(s | ((unsigned)e << 10) | (m >> 13));
}

static double now_s()
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + 1e-9 * (double)ts.tv_nsec;
}

static unsigned long long fnv(const void* p, size_t n)
{
    const unsigned char* b = (const unsigned char*)p;
    unsigned long long h = 1469598103934665603ULL;
    for (size_t i = 0; i < n; ++i) { h ^= b[i]; h *= 1099511628211ULL; }
    return h;
}

int main(int argc, char** argv)
{
    const char* tag = (argc > 1) ? argv[1] : "?";
    const char* md5 = (argc > 2) ? argv[2] : "?";
    int fp16 = (argc > 3) ? atoi(argv[3]) : 0;
    int m = (argc > 4) ? atoi(argv[4]) : 75;
    int K = (argc > 5) ? atoi(argv[5]) : 32;
    int n = (argc > 6) ? atoi(argv[6]) : 1024;
    int reps = (argc > 7) ? atoi(argv[7]) : 40;
    const int D = 3;

    double t_proc0 = now_s();
    printf("TAG=%s MD5=%s fp16=%d m=%d K=%d n=%d D=%d reps=%d\n", tag, md5, fp16, m, K, n, D, reps);
    fflush(stdout);

    // acl 必须先初始化，才能 aclrtMalloc（第一次踩过：malloc fail）。
    aclrtStream stream = nullptr;
    CK(aclInit(nullptr));
    CK(aclrtSetDevice(0));
    CK(aclrtCreateStream(&stream));

    const double fill = 0.12125;
    int hits = (int)(fill * K + 0.5);
    if (hits < 1) { hits = 1; }
    if (hits > K) { hits = K; }
    double r = cbrt(3.0 * hits / (4.0 * M_PI * (double)n));

    std::vector<float> hx((size_t)n * D), hy((size_t)m * D);
    for (size_t i = 0; i < hx.size(); ++i) { hx[i] = (float)urand(); }
    for (size_t i = 0; i < hy.size(); ++i) { hy[i] = (float)urand(); }
    std::vector<unsigned short> hxh, hyh;
    if (fp16) {
        hxh.resize(hx.size()); hyh.resize(hy.size());
        for (size_t i = 0; i < hx.size(); ++i) { hxh[i] = f2h(hx[i]); }
        for (size_t i = 0; i < hy.size(); ++i) { hyh[i] = f2h(hy[i]); }
    }

    const size_t esz = fp16 ? 2 : 4;
    const size_t bx = (size_t)n * D * esz;
    const size_t by = (size_t)m * D * esz;
    const size_t bo = (size_t)2 * (size_t)m * K * sizeof(int64_t);

    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr;
    int rc = 0;
    rc |= (int)aclrtMalloc(&dx, bx, ACL_MEM_MALLOC_HUGE_FIRST);
    rc |= (int)aclrtMalloc(&dy, by, ACL_MEM_MALLOC_HUGE_FIRST);
    rc |= (int)aclrtMalloc(&dpx, 16, ACL_MEM_MALLOC_HUGE_FIRST);
    rc |= (int)aclrtMalloc(&dpy, 16, ACL_MEM_MALLOC_HUGE_FIRST);
    rc |= (int)aclrtMalloc(&dout, bo, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc != 0) { printf("malloc fail\n"); return 2; }

    std::vector<int64_t> pxh = {0, (int64_t)n}, pyh = {0, (int64_t)m};
    CK(aclrtMemcpy(dx, bx, fp16 ? (void*)hxh.data() : (void*)hx.data(), bx, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dy, by, fp16 ? (void*)hyh.data() : (void*)hy.data(), by, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dpx, 16, pxh.data(), 16, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dpy, 16, pyh.data(), 16, ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t dimsX[2] = {n, D}, dimsY[2] = {m, D}, dimsP[1] = {2};
    int64_t dimsO[2] = {2, (int64_t)m * K};
    int64_t stX[2] = {D, 1}, stY[2] = {D, 1}, stP[1] = {1};
    int64_t stO[2] = {(int64_t)m * K, 1};
    aclDataType dt = fp16 ? ACL_FLOAT16 : ACL_FLOAT;
    aclTensor* tx = aclCreateTensor(dimsX, 2, dt, stX, 0, ACL_FORMAT_ND, dimsX, 2, dx);
    aclTensor* ty = aclCreateTensor(dimsY, 2, dt, stY, 0, ACL_FORMAT_ND, dimsY, 2, dy);
    aclTensor* tpx = aclCreateTensor(dimsP, 1, ACL_INT64, stP, 0, ACL_FORMAT_ND, dimsP, 1, dpx);
    aclTensor* tpy = aclCreateTensor(dimsP, 1, ACL_INT64, stP, 0, ACL_FORMAT_ND, dimsP, 1, dpy);
    aclTensor* to = aclCreateTensor(dimsO, 2, ACL_INT64, stO, 0, ACL_FORMAT_ND, dimsO, 2, dout);
    if (!tx || !ty || !tpx || !tpy || !to) { printf("tensor fail\n"); return 2; }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;

    // 冷首发：本进程里**第一次**调 op（含 workspace 计算与首次 launch），不做任何热身。
    double t0 = now_s();
    {
        int grc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, (int64_t)K, false, to,
                                                   &wsSize, &exec);
        if (grc != 0) {
            printf("CELL_GETWS_FAIL grc=%d dt=%s msg=%s\n", grc, fp16 ? "fp16" : "fp32",
                   aclGetRecentErrMsg());
            return 3;
        }
    }
    void* ws = nullptr;
    if (wsSize > 0) { aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST); }
    double t1 = now_s();
    {
        int lrc = (int)aclnnRadius(ws, wsSize, exec, stream);
        if (lrc != 0) {
            printf("CELL_LAUNCH_FAIL lrc=%d dt=%s msg=%s\n", lrc, fp16 ? "fp16" : "fp32",
                   aclGetRecentErrMsg());
            return 4;
        }
    }
    CK(aclrtSynchronizeStream(stream));
    double t2 = now_s();

    // 输出指纹 + 填充槽数
    std::vector<int64_t> ho(2 * (size_t)m * K);
    CK(aclrtMemcpy(ho.data(), bo, dout, bo, ACL_MEMCPY_DEVICE_TO_HOST));
    long fills = 0;
    for (int i = 0; i < m; ++i) {
        for (int t = 0; t < K; ++t) {
            if (ho[(size_t)m * K + (size_t)i * K + t] != -1) { ++fills; }
        }
    }
    unsigned long long h = fnv(ho.data(), bo);
    printf("OUT_FNV=%016llx FILLS=%ld\n", h, fills);

    // 热态：先跑 5 次不计，再逐次计时
    for (int i = 0; i < 5; ++i) {
        CK(aclnnRadius(ws, wsSize, exec, stream));
        CK(aclrtSynchronizeStream(stream));
    }
    std::vector<double> samp;
    for (int i = 0; i < reps; ++i) {
        double a = now_s();
        CK(aclnnRadius(ws, wsSize, exec, stream));
        CK(aclrtSynchronizeStream(stream));
        double b = now_s();
        samp.push_back((b - a) * 1e6);
    }
    std::sort(samp.begin(), samp.end());
    double med = samp[samp.size() / 2];
    double mn = samp.front();
    double tproc = now_s() - t_proc0;

    printf("RESULT tag=%s md5=%s fp16=%d n=%d m=%d K=%d ws=%llu "
           "COLD_GETWS_US=%.3f COLD_LAUNCH_US=%.3f COLD_TOT_US=%.3f MED_US=%.3f MIN_US=%.3f PROC_S=%.2f\n",
           tag, md5, fp16, n, m, K, (unsigned long long)wsSize,
           (t1 - t0) * 1e6, (t2 - t1) * 1e6, (t2 - t0) * 1e6, med, mn, tproc);
    fflush(stdout);

    aclDestroyTensor(tx); aclDestroyTensor(ty); aclDestroyTensor(tpx);
    aclDestroyTensor(tpy); aclDestroyTensor(to);
    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
