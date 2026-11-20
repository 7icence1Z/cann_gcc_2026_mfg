#!/bin/bash
# 26 — Stage 2+3: run the AddCustom aclnn op on the 910B3, verify against a
# numpy-equivalent reference, and time it (device events + host wall + enqueue).
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
B=/workspace/dsh/builds/harness-addcustom
I=$B/install/vendors/customize
H=/workspace/dsh/harness/addcustom
mkdir -p $H
source $I/bin/set_env.bash

echo "===== 1. generated aclnn header ====="
cat $I/op_api/include/aclnn_add_custom.h

echo
echo "===== 2. driver source ====="
cat > $H/driver.cpp <<'EOF'
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <algorithm>
#include <chrono>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_add_custom.h"

#define CK(expr) do { int _r = (int)(expr); if (_r != 0) { \
    printf("FAIL %s -> %d  msg=%s\n", #expr, _r, aclGetRecentErrMsg()); return 2; } } while (0)

static double us_since(std::chrono::steady_clock::time_point a, std::chrono::steady_clock::time_point b)
{
    return std::chrono::duration<double, std::micro>(b - a).count();
}
static void stat(const char* tag, std::vector<double>& v)
{
    std::sort(v.begin(), v.end());
    double mn = v.front(), md = v[v.size() / 2], sum = 0;
    for (double x : v) { sum += x; }
    printf("  %-26s median=%8.3f us  min=%8.3f us  mean=%8.3f us  (n=%zu)\n",
           tag, md, mn, sum / v.size(), v.size());
}

int main(int argc, char** argv)
{
    int N = (argc > 1) ? atoi(argv[1]) : 1024;
    int REPS = (argc > 2) ? atoi(argv[2]) : 50;
    const int WARM = 5;
    size_t bytes = (size_t)N * sizeof(float);

    CK(aclInit(nullptr));
    CK(aclrtSetDevice(0));
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));

    void *dx1 = nullptr, *dx2 = nullptr, *dy = nullptr;
    CK(aclrtMalloc(&dx1, bytes, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dx2, bytes, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dy, bytes, ACL_MEM_MALLOC_HUGE_FIRST));

    std::vector<float> h1(N), h2(N), ref(N), got(N);
    for (int i = 0; i < N; ++i) {
        h1[i] = (float)i * 1.5f - 7.0f;
        h2[i] = 2.0f - (float)i * 0.25f;
        ref[i] = h1[i] + h2[i];
    }
    CK(aclrtMemcpy(dx1, bytes, h1.data(), bytes, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dx2, bytes, h2.data(), bytes, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dy, bytes, h2.data(), bytes, ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t dims[1] = {N};
    int64_t strides[1] = {1};
    aclTensor* t1 = aclCreateTensor(dims, 1, ACL_FLOAT, strides, 0, ACL_FORMAT_ND, dims, 1, dx1);
    aclTensor* t2 = aclCreateTensor(dims, 1, ACL_FLOAT, strides, 0, ACL_FORMAT_ND, dims, 1, dx2);
    aclTensor* ty = aclCreateTensor(dims, 1, ACL_FLOAT, strides, 0, ACL_FORMAT_ND, dims, 1, dy);
    if (!t1 || !t2 || !ty) { printf("FAIL aclCreateTensor\n"); return 2; }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    CK(aclnnAddCustomGetWorkspaceSize(t1, t2, ty, &wsSize, &exec));
    void* ws = nullptr;
    if (wsSize > 0) { CK(aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST)); }
    printf("  workspace = %llu B\n", (unsigned long long)wsSize);
    CK(aclSetAclOpExecutorRepeatable(exec));

    CK(aclnnAddCustom(ws, wsSize, exec, stream));
    CK(aclrtSynchronizeStream(stream));
    CK(aclrtMemcpy(got.data(), bytes, dy, bytes, ACL_MEMCPY_DEVICE_TO_HOST));
    double maxerr = 0;
    for (int i = 0; i < N; ++i) { maxerr = std::max(maxerr, (double)std::fabs(got[i] - ref[i])); }
    printf("VERIFY  N=%d  max_abs_err=%.6g  %s\n", N, maxerr, (maxerr == 0.0) ? "BITEXACT-PASS" : "DIFF");
    if (maxerr != 0.0) {
        printf("  got[0..3]=%.4f %.4f %.4f %.4f  ref[0..3]=%.4f %.4f %.4f %.4f\n",
               got[0], got[1], got[2], got[3], ref[0], ref[1], ref[2], ref[3]);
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
        CK(aclnnAddCustom(ws, wsSize, exec, stream));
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
    printf("TIMING  N=%d  warmup=%d  reps=%d\n", N, WARM, REPS);
    printf("  what is timed:\n");
    printf("    kernel = aclrtEvent pair around aclnnAddCustom + sync  (device timeline)\n");
    printf("    wall   = steady_clock around launch + aclrtSynchronizeStream\n");
    printf("    enqueue= steady_clock around the aclnnAddCustom host call only\n");
    stat("kernel_us (device events)", kern);
    stat("wall_us (launch+sync)", wall);
    stat("enqueue_us (host call)", enq);

    CK(aclDestroyTensor(t1)); CK(aclDestroyTensor(t2)); CK(aclDestroyTensor(ty));
    if (ws) { aclrtFree(ws); }
    aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
    aclrtFree(dx1); aclrtFree(dx2); aclrtFree(dy);
    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
EOF
wc -l $H/driver.cpp

echo
echo "===== 3. compile with g++ ====="
g++ -O2 -std=c++17 $H/driver.cpp -o $H/driver \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "g++ rc=$?  (binary $(stat -c %s $H/driver 2>/dev/null || echo NONE) B)"

echo
echo "===== 4. RUN ====="
LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
    $H/driver 1024 50
echo "----- driver rc=$? -----"
