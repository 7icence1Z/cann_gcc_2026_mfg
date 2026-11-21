#!/bin/bash
# r6_13 — 在 910B3 上跑真 radius 核：扫 (n,m) 网格，出每对 cycle
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/dsh/c6/install/vendors/custom
H=/workspace/dsh/c6/harness
mkdir -p $H
source $I/bin/set_env.bash 2>/dev/null

cat > $H/driver.cpp <<'DREOF'
// r6 driver v2 — 真 radius 核在 910B3 上的 (n,m,K,hits) 计时 + 逐元素对拍
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <string>
#include <algorithm>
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

struct Sh { int n, m, k, hits; };

static int run_one(aclrtStream stream, int n, int m, int K, int HITS, int REPS, bool FULL)
{
    const int WARM = 2;
    double r = sqrt((double)HITS / (M_PI * (double)n));
    float r2 = (float)(r * r);
    size_t bx = (size_t)n * 2 * sizeof(float);
    size_t by = (size_t)m * 2 * sizeof(float);
    size_t bo = (size_t)2 * (size_t)m * K * sizeof(int64_t);
    std::vector<float> hx((size_t)n * 2), hy((size_t)m * 2);
    for (size_t i = 0; i < hx.size(); ++i) { hx[i] = (float)urand(); }
    for (size_t i = 0; i < hy.size(); ++i) { hy[i] = (float)urand(); }
    std::vector<int64_t> pxh = {0, (int64_t)n}, pyh = {0, (int64_t)m};

    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr;
    int rc = 0;
    rc |= (int)aclrtMalloc(&dx, bx, ACL_MEM_MALLOC_HUGE_FIRST);
    rc |= (int)aclrtMalloc(&dy, by, ACL_MEM_MALLOC_HUGE_FIRST);
    rc |= (int)aclrtMalloc(&dpx, 16, ACL_MEM_MALLOC_HUGE_FIRST);
    rc |= (int)aclrtMalloc(&dpy, 16, ACL_MEM_MALLOC_HUGE_FIRST);
    rc |= (int)aclrtMalloc(&dout, bo, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc != 0) { printf("malloc fail n=%d m=%d\n", n, m); return 2; }
    CK(aclrtMemcpy(dx, bx, hx.data(), bx, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dy, by, hy.data(), by, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dpx, 16, pxh.data(), 16, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dpy, 16, pyh.data(), 16, ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t dimsX[2] = {n, 2}, dimsY[2] = {m, 2}, dimsP[1] = {2}, dimsO[2] = {2, (int64_t)m * K};
    int64_t stX[2] = {2, 1}, stY[2] = {2, 1}, stP[1] = {1}, stO[2] = {(int64_t)m * K, 1};
    aclTensor* tx = aclCreateTensor(dimsX, 2, ACL_FLOAT, stX, 0, ACL_FORMAT_ND, dimsX, 2, dx);
    aclTensor* ty = aclCreateTensor(dimsY, 2, ACL_FLOAT, stY, 0, ACL_FORMAT_ND, dimsY, 2, dy);
    aclTensor* tpx = aclCreateTensor(dimsP, 1, ACL_INT64, stP, 0, ACL_FORMAT_ND, dimsP, 1, dpx);
    aclTensor* tpy = aclCreateTensor(dimsP, 1, ACL_INT64, stP, 0, ACL_FORMAT_ND, dimsP, 1, dpy);
    aclTensor* to = aclCreateTensor(dimsO, 2, ACL_INT64, stO, 0, ACL_FORMAT_ND, dimsO, 2, dout);
    if (!tx || !ty || !tpx || !tpy || !to) { printf("tensor fail\n"); return 2; }

    uint64_t wsSize = 0;
    void* ws = nullptr;
    aclOpExecutor* exec = nullptr;
    int grc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, (double)r, (int64_t)K, false, to, &wsSize, &exec);
    if (grc != 0) {
        printf("SHAPE n=%-7d m=%-6d k=%-3d GetWorkspaceSize FAIL %d %s\n", n, m, K, grc, aclGetRecentErrMsg());
        goto cleanup;
    }
    if (wsSize > 0) { aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST); }
    aclSetAclOpExecutorRepeatable(exec);
    CK(aclnnRadius(ws, wsSize, exec, stream));
    CK(aclrtSynchronizeStream(stream));
    {
        aclrtEvent e0 = nullptr, e1 = nullptr;
        CK(aclrtCreateEvent(&e0)); CK(aclrtCreateEvent(&e1));
        std::vector<double> tv;
        for (int it = 0; it < WARM + REPS; ++it) {
            CK(aclrtSynchronizeStream(stream));
            CK(aclrtRecordEvent(e0, stream));
            if (FULL) {
                uint64_t ws2 = 0; aclOpExecutor* ex2 = nullptr;
                int g2 = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, (double)r, (int64_t)K, false, to, &ws2, &ex2);
                if (g2 != 0) { printf("FULL tiling FAIL %d %s\n", g2, aclGetRecentErrMsg()); return 2; }
                CK(aclnnRadius(ws, wsSize, ex2, stream));
            } else {
                CK(aclnnRadius(ws, wsSize, exec, stream));
            }
            CK(aclrtRecordEvent(e1, stream));
            CK(aclrtSynchronizeStream(stream));
            float ms = 0.0f;
            CK(aclrtEventElapsedTime(&ms, e0, e1));
            if (it >= WARM) { tv.push_back((double)ms * 1000.0); }
        }
        std::sort(tv.begin(), tv.end());
        double med = tv[tv.size() / 2];
        long mis = -2, fills = 0;
        const bool doRef = ((long long)n * (long long)m <= 20000000LL && m <= 2000);
        if (doRef) {
            std::vector<int64_t> ho(2 * (size_t)m * K), ref(2 * (size_t)m * K);
            CK(aclrtMemcpy(ho.data(), bo, dout, bo, ACL_MEMCPY_DEVICE_TO_HOST));
    { printf("  DUMP"); for (int _z = 0; _z < 8; ++_z) printf(" %lld", (long long)ho[(size_t)_z]); printf("   ws=%p wsSize=%llu\n", ws, (unsigned long long)wsSize); }
            mis = 0;
            for (int i = 0; i < m; ++i) {
                float y0 = hy[(size_t)i * 2], y1 = hy[(size_t)i * 2 + 1];
                int c = 0;
                for (int j = 0; j < n && c < K; ++j) {
                    float d0 = hx[(size_t)j * 2] - y0, d1 = hx[(size_t)j * 2 + 1] - y1;
                    float d2 = d0 * d0 + d1 * d1;
                    if (d2 <= r2) { ref[(size_t)i * K + c] = i; ref[(size_t)m * K + (size_t)i * K + c] = j; ++c; }
                }
                fills += c;
                for (int t = c; t < K; ++t) { ref[(size_t)i * K + t] = -1; ref[(size_t)m * K + (size_t)i * K + t] = -1; }
            }
            long mNeg = 0, mHit = 0;
            std::string det;
            for (size_t s = 0; s < ref.size(); ++s) {
                if (ref[s] != ho[s]) {
                    if (ref[s] == -1) { ++mNeg; } else { ++mHit; }
                    if (mis < 6) {
                        size_t row = s / ((size_t)m * K), of2 = s % ((size_t)m * K);
                        char t2[128];
                        snprintf(t2, sizeof t2, " [r%zu i%d c%d ref=%lld got=%lld]",
                                 row, (int)(of2 / K), (int)(of2 % K), (long long)ref[s], (long long)ho[s]);
                        det += t2;
                    }
                    ++mis;
                }
            }
            printf("  MIS ref==-1:%ld ref==hit:%ld%s\n", mNeg, mHit, det.c_str());
            for (int row = 0; row < 2; ++row) {
                for (int qi = 0; qi < 3; ++qi) {
                    std::string ln = (row == 0) ? "R0 i" : "R1 i";
                    char h[32]; snprintf(h, sizeof h, "%d: ", qi); ln += h;
                    for (int c = 0; c < K; ++c) {
                        char t3[32]; snprintf(t3, sizeof t3, "%lld ", (long long)ho[(size_t)row * m * K + (size_t)qi * K + c]); ln += t3;
                    }
                    printf("  %s\n", ln.c_str());
                }
            }
        }
        double cyc = 40.0 * med * 1e-6 * 1.803e9 / ((double)n * (double)m);
        double perq = med * 1e-6 * 1.803e9 / (double)((m + 39) / 40);
        printf("SHAPE n=%-7d m=%-6d k=%-3d hits~%-3d ws=%llu  med=%9.3f us  min=%9.3f  cyc/pair=%.4f  cyc/q=%8.0f  mis=%ld\n",
               n, m, K, HITS, (unsigned long long)wsSize, med, tv.front(), cyc, perq, mis);
        fflush(stdout);
        aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
    }
cleanup:
    aclDestroyTensor(tx); aclDestroyTensor(ty); aclDestroyTensor(tpx);
    aclDestroyTensor(tpy); aclDestroyTensor(to);
    aclrtFree(dx); aclrtFree(dy); aclrtFree(dpx); aclrtFree(dpy); aclrtFree(dout);
    return 0;
}

int main(int argc, char** argv)
{
    bool FULL = (argc > 1 && strcmp(argv[1], "full") == 0);
    if (FULL) { for (int i = 1; i < argc; ++i) { argv[i] = argv[i + 1]; } --argc; }
    int REPS = (argc > 1) ? atoi(argv[1]) : 10;
    if (REPS <= 0) { REPS = 10; }
    std::vector<Sh> grid;
    if (argc > 1 && (strcmp(argv[1], "mx") == 0 || strcmp(argv[1], "mx2") == 0 || strcmp(argv[1], "mx3") == 0)) {
        // mx [n] [m]  ->  K ∈ {32,64,128} × hits ∈ {0,3,12,40}
        int n = (argc > 2) ? atoi(argv[2]) : 2048;
        int m = (argc > 3) ? atoi(argv[3]) : 20000;
        int ks[] = {32, 64, 128};
        int hs[] = {0, 3, 12, 40};
        if (strcmp(argv[1], "mx2") == 0) { ks[0] = 64; ks[1] = 128; hs[0] = 100; hs[1] = 200; }
        if (strcmp(argv[1], "mx3") == 0) { ks[0] = 64; ks[1] = 68; ks[2] = 100; hs[0] = 3; hs[1] = 3; hs[2] = 3; }
        for (int a = 0; a < 3; ++a) { for (int b = 0; b < 4; ++b) { grid.push_back({n, m, ks[a], hs[b]}); } }
    } else if (argc >= 6) {
        // reps K n m hits
        grid.push_back({atoi(argv[3]), atoi(argv[4]), atoi(argv[2]), atoi(argv[5])});
    } else if (argc >= 5) {
        // reps K n m  -> 同 n,m 扫 hits
        int n = atoi(argv[3]), m = atoi(argv[4]);
        int hs[] = {0, 3, 12, 40};
        for (int i = 0; i < 4; ++i) { grid.push_back({n, m, atoi(argv[2]), hs[i]}); }
    } else if (argc >= 4) {
        // reps K n  -> K 扫描
        int n = atoi(argv[3]);
        int ks[] = {4, 8, 16, 32, 63};
        for (int i = 0; i < 5; ++i) { grid.push_back({n, 20000, ks[i], 3}); }
    } else {
        grid.push_back({2048, 20000, 32, 3});
    }
    CK(aclInit(nullptr));
    CK(aclrtSetDevice(0));
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));
    for (size_t i = 0; i < grid.size(); ++i) {
        if (run_one(stream, grid[i].n, grid[i].m, grid[i].k, grid[i].hits, REPS, FULL) != 0) { printf("run_one FAIL\n"); break; }
    }
    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
DREOF
echo "===== compile ====="
g++ -O2 -std=c++17 -ffp-contract=off $H/driver.cpp -o $H/driver \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -30
echo "g++ rc=$? bin=$(stat -c %s $H/driver 2>/dev/null || echo NONE) B"
echo
echo "===== run ====="
LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
    $H/driver 10 64 2048 20000 12
echo "----- driver rc=$? -----"
