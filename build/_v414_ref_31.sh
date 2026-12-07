#!/bin/bash
# 31 — Stage 4b: numpy oracle -> C++ aclnn driver -> verify + time
#   m=20 K=16 n=2048 D=2 float; outputs int64[m,K] + int32[m,K]
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
B=/workspace/dsh/builds/harness-radiusprobe
I=$B/install/vendors/customize
H=/workspace/dsh/harness/radiusprobe
mkdir -p $H
source $I/bin/set_env.bash

echo "===== 1. numpy oracle ====="
python3 - "$H" <<'PY'
import sys, numpy as np
H = sys.argv[1]
m, K, n, D = 20, 16, 2048, 2
r = np.float32(0.05); r2 = np.float32(r * r)
rng = np.random.default_rng(20261120)
x = rng.random((n, D), dtype=np.float32)
q = rng.random((m, D), dtype=np.float32)

d2 = ((q[:, None, 0] - x[None, :, 0]) ** 2 + (q[:, None, 1] - x[None, :, 1]) ** 2).astype(np.float32)
d2_64 = (q.astype(np.float64)[:, None, 0] - x.astype(np.float64)[None, :, 0]) ** 2 \
      + (q.astype(np.float64)[:, None, 1] - x.astype(np.float64)[None, :, 1]) ** 2
margin = float(np.min(np.abs(d2.astype(np.float64) - float(r2))))
agree = bool(np.array_equal(d2 <= r2, d2_64 <= float(r2)))
print(f"  r2={r2!r}  min|d2-r2|={margin:.3e}  f32/f64-decision-agree={agree}")
print(f"  hits/query: min={int((d2<=r2).sum(1).min())} max={int((d2<=r2).sum(1).max())} "
      f"mean={float((d2<=r2).sum(1).mean()):.2f}")

hit = (d2 <= r2)
ref_idx = np.full((m, K), -1, np.int32)
ref_out = np.full((m, K), -1, np.int64)
for i in range(m):
    take = np.nonzero(hit[i])[0][:K]
    ref_idx[i, :len(take)] = take
    ref_out[i, :len(take)] = take
print(f"  empty slots = {int((ref_idx == -1).sum())} / {m*K}")

x.astype(np.float32).tofile(f"{H}/x.bin")
q.astype(np.float32).tofile(f"{H}/q.bin")
ref_out.tofile(f"{H}/ref_out.bin")
ref_idx.tofile(f"{H}/ref_idx.bin")
open(f"{H}/meta.txt", "w").write(f"{m} {K} {n} {D}\n")
print("  wrote x/q/ref_out/ref_idx/meta")
PY

echo
echo "===== 2. driver source ====="
cat > $H/driver.cpp <<'EOF'
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <algorithm>
#include <chrono>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius_probe.h"

#define CK(expr) do { int _r = (int)(expr); if (_r != 0) { \
    printf("FAIL %s -> %d  msg=%s\n", #expr, _r, aclGetRecentErrMsg()); return 2; } } while (0)

static double us_since(std::chrono::steady_clock::time_point a, std::chrono::steady_clock::time_point b)
{ return std::chrono::duration<double, std::micro>(b - a).count(); }

static void stat(const char* tag, std::vector<double>& v)
{
    std::sort(v.begin(), v.end());
    double sum = 0; for (double d : v) { sum += d; }
    printf("  %-30s median=%9.3f us  min=%9.3f us  mean=%9.3f us  (n=%zu)\n",
           tag, v[v.size() / 2], v.front(), sum / v.size(), v.size());
}

template <typename T>
static void readbin(const char* path, std::vector<T>& v, size_t count)
{
    v.resize(count);
    FILE* f = fopen(path, "rb");
    if (!f) { printf("cannot open %s\n", path); exit(2); }
    size_t got = fread(v.data(), sizeof(T), count, f);
    fclose(f);
    if (got != count) { printf("short read %s: %zu/%zu\n", path, got, count); exit(2); }
}

int main(int argc, char** argv)
{
    const char* dir = (argc > 1) ? argv[1] : ".";
    int REPS = (argc > 2) ? atoi(argv[2]) : 50;
    const int WARM = 5;
    char p[1024];
    int m = 0, K = 0, n = 0, D = 0;
    snprintf(p, sizeof(p), "%s/meta.txt", dir);
    FILE* mf = fopen(p, "r");
    if (!mf) { printf("no meta.txt\n"); return 2; }
    if (fscanf(mf, "%d %d %d %d", &m, &K, &n, &D) != 4) { printf("bad meta\n"); return 2; }
    fclose(mf);
    printf("RADIUS_PROBE m=%d K=%d n=%d D=%d\n", m, K, n, D);

    std::vector<float> hq, hx;
    std::vector<int64_t> hout, href_out;
    std::vector<int32_t> hidx, href_idx;
    snprintf(p, sizeof(p), "%s/q.bin", dir);       readbin<float>(p, hq, (size_t)m * D);
    snprintf(p, sizeof(p), "%s/x.bin", dir);       readbin<float>(p, hx, (size_t)n * D);
    snprintf(p, sizeof(p), "%s/ref_out.bin", dir); readbin<int64_t>(p, href_out, (size_t)m * K);
    snprintf(p, sizeof(p), "%s/ref_idx.bin", dir); readbin<int32_t>(p, href_idx, (size_t)m * K);
    hout.assign((size_t)m * K, 777);
    hidx.assign((size_t)m * K, 777);

    CK(aclInit(nullptr));
    CK(aclrtSetDevice(0));
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));

    void *dq = nullptr, *dx = nullptr, *dout = nullptr, *dix = nullptr;
    CK(aclrtMalloc(&dq, hq.size() * 4, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dx, hx.size() * 4, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dout, hout.size() * 8, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dix, hidx.size() * 4, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMemcpy(dq, hq.size() * 4, hq.data(), hq.size() * 4, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dx, hx.size() * 4, hx.data(), hx.size() * 4, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dout, hout.size() * 8, hout.data(), hout.size() * 8, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dix, hidx.size() * 4, hidx.data(), hidx.size() * 4, ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t qd[2] = {m, D}, xd[2] = {n, D}, od[2] = {m, K}, id[2] = {m, K};
    int64_t qs[2] = {D, 1}, xs[2] = {D, 1}, os[2] = {K, 1}, is[2] = {K, 1};
    aclTensor* tq = aclCreateTensor(qd, 2, ACL_FLOAT, qs, 0, ACL_FORMAT_ND, qd, 2, dq);
    aclTensor* tx = aclCreateTensor(xd, 2, ACL_FLOAT, xs, 0, ACL_FORMAT_ND, xd, 2, dx);
    aclTensor* to = aclCreateTensor(od, 2, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 2, dout);
    aclTensor* ti = aclCreateTensor(id, 2, ACL_INT32, is, 0, ACL_FORMAT_ND, id, 2, dix);
    if (!tq || !tx || !to || !ti) { printf("FAIL aclCreateTensor\n"); return 2; }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    CK(aclnnRadiusProbeGetWorkspaceSize(tq, tx, to, ti, &wsSize, &exec));
    void* ws = nullptr;
    if (wsSize > 0) { CK(aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST)); }
    printf("  workspace = %llu B\n", (unsigned long long)wsSize);
    CK(aclSetAclOpExecutorRepeatable(exec));

    CK(aclnnRadiusProbe(ws, wsSize, exec, stream));
    CK(aclrtSynchronizeStream(stream));
    CK(aclrtMemcpy(hout.data(), hout.size() * 8, dout, hout.size() * 8, ACL_MEMCPY_DEVICE_TO_HOST));
    CK(aclrtMemcpy(hidx.data(), hidx.size() * 4, dix, hidx.size() * 4, ACL_MEMCPY_DEVICE_TO_HOST));

    int bad_out = 0, bad_idx = 0, first = -1;
    for (size_t k = 0; k < hout.size(); ++k) {
        if (hout[k] != href_out[k]) { ++bad_out; if (first < 0) { first = (int)k; } }
        if (hidx[k] != href_idx[k]) { ++bad_idx; if (first < 0) { first = (int)k; } }
    }
    printf("VERIFY  out(int64) mismatches=%d/%zu   idx(int32) mismatches=%d/%zu  %s\n",
           bad_out, hout.size(), bad_idx, hidx.size(),
           (bad_out == 0 && bad_idx == 0) ? "PASS" : "FAIL");
    if (bad_out || bad_idx) {
        printf("  first bad slot = %d\n  got out:", first);
        for (int k = 0; k < K; ++k) { printf(" %lld", (long long)hout[first / K * K + k]); }
        printf("\n  ref out:");
        for (int k = 0; k < K; ++k) { printf(" %lld", (long long)href_out[first / K * K + k]); }
        printf("\n  got idx:");
        for (int k = 0; k < K; ++k) { printf(" %d", hidx[first / K * K + k]); }
        printf("\n  ref idx:");
        for (int k = 0; k < K; ++k) { printf(" %d", href_idx[first / K * K + k]); }
        printf("\n");
        return 3;
    }

    aclrtEvent e0 = nullptr, e1 = nullptr;
    CK(aclrtCreateEvent(&e0));
    CK(aclrtCreateEvent(&e1));
    std::vector<double> kern, wall, enq;
    for (int it = 0; it < WARM + REPS; ++it) {
        CK(aclrtSynchronizeStream(stream));
        CK(aclrtRecordEvent(e0, stream));
        auto t0 = std::chrono::steady_clock::now();
        CK(aclnnRadiusProbe(ws, wsSize, exec, stream));
        auto t1 = std::chrono::steady_clock::now();
        CK(aclrtRecordEvent(e1, stream));
        CK(aclrtSynchronizeStream(stream));
        auto t2 = std::chrono::steady_clock::now();
        float ms = 0.0f;
        CK(aclrtEventElapsedTime(&ms, e0, e1));
        if (it >= WARM) {
            kern.push_back((double)ms * 1000.0);
            wall.push_back(us_since(t0, t2));
            enq.push_back(us_since(t0, t1));
        }
    }
    printf("TIMING  warmup=%d reps=%d\n", WARM, REPS);
    printf("  timed: kernel = aclrtEvent pair around aclnnRadiusProbe + sync (device timeline)\n");
    printf("         wall   = steady_clock around launch + aclrtSynchronizeStream\n");
    printf("         enqueue= steady_clock around the host aclnn call only\n");
    stat("kernel_us (device events)", kern);
    stat("wall_us (launch+sync)", wall);
    stat("enqueue_us (host call)", enq);

    aclDestroyTensor(tq); aclDestroyTensor(tx); aclDestroyTensor(to); aclDestroyTensor(ti);
    if (ws) { aclrtFree(ws); }
    aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
    aclrtFree(dq); aclrtFree(dx); aclrtFree(dout); aclrtFree(dix);
    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
EOF

echo
echo "===== 3. compile ====="
g++ -O2 -std=c++17 $H/driver.cpp -o $H/driver \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "g++ done (binary $(stat -c %s $H/driver 2>/dev/null || echo NONE) B)"

echo
echo "===== 4. RUN ====="
LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
    $H/driver $H 50
echo "----- driver rc=$? -----"
