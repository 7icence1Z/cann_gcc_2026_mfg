#!/bin/bash
# h73 — c3 cost-structure sweep on the REAL kernel (v373-ntab, md5 7cb9b829...).
#   fp16 / D=2 (the c3 arm: RadiusGridScan<2,true>) with 4 orthogonal axes:
#     A) n-sweep   (m=800,K=64,h=32)   -> per-(query,2048-block) cost
#     B) m-sweep   (n=16384,K=64,h=32) -> same slope, independent check
#     C) K-sweep   (m=800,n=16384,h=K/2) -> write-end / slot price
#     D) h-sweep   (m=800,n=16384,K=64) -> early-exit (cntq>=K) effect
#     E) fp32 cross-check (m=800,n=16384,K=64,h=32)
#   Timing = aclrtRecordEvent around ONE aclnnRadius launch, warm 3, reps=20, median+min.
#   No oracle: `fills` proves the kernel really wrote hits (so timing is not degenerate).
set +e
V=/workspace/dsh/variants/v373-ntab
NAME=v373-ntab
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
H=$V/run
mkdir -p $H
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I:${ASCEND_CUSTOM_OPP_PATH}
MD5=$(cut -d' ' -f1 $V/MD5.txt)
OUT=$V/logs/c3sweep.tsv
T0=$(date +%s)

cat > $H/sweep3.cpp <<'CPPEOF'
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <algorithm>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

static unsigned long long RS = 88172645463325252ULL;
static double urand() {
    RS ^= RS << 13; RS ^= RS >> 7; RS ^= RS << 17;
    return (double)((RS >> 11) & ((1ULL << 53) - 1)) / (double)(1ULL << 53);
}
static unsigned short f2h(float f) {
    unsigned x; memcpy(&x, &f, 4);
    unsigned s = (x >> 16) & 0x8000u;
    int e = (int)((x >> 23) & 0xffu) - 127 + 15;
    unsigned m = x & 0x7fffffu;
    if (e <= 0) { return (unsigned short)s; }
    if (e >= 31) { return (unsigned short)(s | 0x7c00u); }
    return (unsigned short)(s | ((unsigned)e << 10) | (m >> 13));
}
#define CK(expr) do { int _r = (int)(expr); if (_r != 0) { \
    printf("FAIL %s -> %d msg=%s\n", #expr, _r, aclGetRecentErrMsg()); return 2; } } while (0)

int main(int argc, char** argv)
{
    if (argc < 8) { printf("usage: sweep3 m K n D h dtype reps\n"); return 2; }
    long m = atol(argv[1]), K = atol(argv[2]), n = atol(argv[3]);
    int D = atoi(argv[4]);
    double h = atof(argv[5]);
    int fp16 = (strcmp(argv[6], "fp16") == 0);
    int reps = atoi(argv[7]);

    double r;
    if (D == 2) { r = sqrt(h / (M_PI * (double)n)); }
    else        { r = cbrt(3.0 * h / (4.0 * M_PI * (double)n)); }

    printf("VARIANT=%s MD5=%s\n", getenv("VAR_NAME") ? getenv("VAR_NAME") : "?",
           getenv("VAR_MD5") ? getenv("VAR_MD5") : "?");

    std::vector<float> hx((size_t)n * D), hy((size_t)m * D);
    for (size_t i = 0; i < hx.size(); ++i) { hx[i] = (float)urand(); }
    for (size_t i = 0; i < hy.size(); ++i) { hy[i] = (float)urand(); }
    std::vector<unsigned short> hxh, hyh;
    if (fp16) {
        hxh.resize(hx.size()); hyh.resize(hy.size());
        for (size_t i = 0; i < hx.size(); ++i) { hxh[i] = f2h(hx[i]); }
        for (size_t i = 0; i < hy.size(); ++i) { hyh[i] = f2h(hy[i]); }
    }
    size_t esz = fp16 ? 2 : 4;
    size_t sx = (size_t)n * D * esz, sy = (size_t)m * D * esz;
    size_t so = (size_t)2 * (size_t)m * K * sizeof(int64_t);

    CK(aclInit(nullptr));
    CK(aclrtSetDevice(0));
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));

    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr;
    CK(aclrtMalloc(&dx, sx, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dy, sy, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dpx, 16, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dpy, 16, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dout, so, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMemcpy(dx, sx, fp16 ? (void*)hxh.data() : (void*)hx.data(), sx, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dy, sy, fp16 ? (void*)hyh.data() : (void*)hy.data(), sy, ACL_MEMCPY_HOST_TO_DEVICE));
    std::vector<int64_t> pxh = {0, (int64_t)n}, pyh = {0, (int64_t)m};
    CK(aclrtMemcpy(dpx, 16, pxh.data(), 16, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dpy, 16, pyh.data(), 16, ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t xd[2] = {n, D}, xs2[2] = {D, 1};
    int64_t yd[2] = {m, D}, ys2[2] = {D, 1};
    int64_t pd[1] = {2}, ps[1] = {1};
    int64_t od[1] = {2 * m * K}, os[1] = {1};
    aclDataType dt = fp16 ? ACL_FLOAT16 : ACL_FLOAT;
    aclTensor* tx  = aclCreateTensor(xd, 2, dt, xs2, 0, ACL_FORMAT_ND, xd, 2, dx);
    aclTensor* ty  = aclCreateTensor(yd, 2, dt, ys2, 0, ACL_FORMAT_ND, yd, 2, dy);
    aclTensor* tpx = aclCreateTensor(pd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pd, 1, dpx);
    aclTensor* tpy = aclCreateTensor(pd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pd, 1, dpy);
    aclTensor* to  = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, dout);
    if (!tx || !ty || !tpx || !tpy || !to) { printf("tensor fail\n"); return 2; }

    uint64_t wsSize = 0; aclOpExecutor* exec = nullptr; void* ws = nullptr;
    int grc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, false, to, &wsSize, &exec);
    if (grc != 0) {
        printf("SWEEP D=%d m=%ld K=%ld n=%ld dtype=%s GETWS_FAIL=%d %s\n",
               D, m, K, n, argv[6], grc, aclGetRecentErrMsg());
        return 2;
    }
    if (wsSize > 0) { aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST); }
    aclSetAclOpExecutorRepeatable(exec);

    int call_rc = 0;
    for (int i = 0; i < 3; ++i) { call_rc |= (int)aclnnRadius(ws, wsSize, exec, stream); }
    CK(aclrtSynchronizeStream(stream));

    long fills = -1;
    {
        std::vector<int64_t> ho((size_t)2 * (size_t)m * K);
        if (aclrtMemcpy(ho.data(), so, dout, so, ACL_MEMCPY_DEVICE_TO_HOST) == 0) {
            fills = 0;
            for (long i = 0; i < m; ++i)
                for (long t = 0; t < K; ++t)
                    if (ho[(size_t)m * K + (size_t)i * K + (size_t)t] != -1) { ++fills; }
        }
    }

    aclrtEvent e0 = nullptr, e1 = nullptr;
    CK(aclrtCreateEvent(&e0));
    CK(aclrtCreateEvent(&e1));
    std::vector<double> tv;
    tv.reserve(reps);
    for (int it = 0; it < reps; ++it) {
        CK(aclrtSynchronizeStream(stream));
        CK(aclrtRecordEvent(e0, stream));
        int rr = (int)aclnnRadius(ws, wsSize, exec, stream);
        if (rr != 0) { call_rc |= rr; }
        CK(aclrtRecordEvent(e1, stream));
        CK(aclrtSynchronizeStream(stream));
        float ms = 0.0f;
        CK(aclrtEventElapsedTime(&ms, e0, e1));
        tv.push_back((double)ms * 1000.0);
    }
    std::sort(tv.begin(), tv.end());
    double mn = tv.front(), md = tv[tv.size() / 2];
    double mean = 0.0;
    for (size_t i = 0; i < tv.size(); ++i) { mean += tv[i]; }
    mean /= (double)tv.size();
    printf("SWEEP D=%d m=%ld K=%ld n=%ld h=%.0f r=%.6f dtype=%s rc=%d fills=%ld med=%.3f min=%.3f mean=%.3f\n",
           D, m, K, n, h, r, argv[6], call_rc, fills, md, mn, mean);
    fflush(stdout);

    aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
    aclDestroyTensor(tx); aclDestroyTensor(ty); aclDestroyTensor(tpx);
    aclDestroyTensor(tpy); aclDestroyTensor(to);
    if (ws) { aclrtFree(ws); }
    aclrtFree(dx); aclrtFree(dy); aclrtFree(dpx); aclrtFree(dpy); aclrtFree(dout);
    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
CPPEOF

echo "===== compile ====="
g++ -O2 -std=c++17 $H/sweep3.cpp -o $H/sweep3 \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "binary $(stat -c %s $H/sweep3 2>/dev/null || echo NONE) B"

: > $OUT
one() {  # D m K n h dtype
  res=$(VAR_NAME=$NAME VAR_MD5=$MD5 \
        LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
        timeout 120 $H/sweep3 $2 $3 $4 $1 $5 $6 ${REPS:-20} 2>&1)
  echo "$res" | grep -E '^(SWEEP|VARIANT|FAIL)' | tail -2 | tr '\n' '|' >> $OUT
  echo "" >> $OUT
  echo "$res" | grep -E '^(SWEEP|FAIL)' | sed 's/^/[t+'"$(($(date +%s)-T0))"'s] /'
}
echo "===== A: n-sweep  m=800 K=64 h=32 fp16 D=2 ====="
for n in 2048 4096 8192 16384 32768 65536 131072; do one 2 800 64 $n 32 fp16; done
echo "===== B: m-sweep  n=16384 K=64 h=32 fp16 D=2 ====="
for mm in 40 80 200 400 800 1600; do one 2 $mm 64 16384 32 fp16; done
echo "===== C: K-sweep  m=800 n=16384 fp16 D=2 (h=K/2) ====="
one 2 800 64 16384 32 fp16
one 2 800 128 16384 64 fp16
one 2 800 256 16384 128 fp16
one 2 800 512 16384 256 fp16
echo "===== D: h-sweep  m=800 n=16384 K=64 fp16 D=2 ====="
one 2 800 64 16384 0 fp16
one 2 800 64 16384 8 fp16
one 2 800 64 16384 64 fp16
one 2 800 64 16384 200 fp16
echo "===== E: fp32 cross-check + near-c3 shape ====="
one 2 800 64 16384 32 fp32
one 2 400 64 131072 32 fp16
echo "===== raw ====="
cat $OUT
echo "=== h73 done $(date +%H:%M:%S) total=$(( $(date +%s) - T0 ))s ==="
