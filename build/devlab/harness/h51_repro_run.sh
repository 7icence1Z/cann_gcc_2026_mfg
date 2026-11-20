#!/bin/bash
# h51 — Phase A run: one arm per process, print the exact acl return code of every step.
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
B=/workspace/dsh/builds/harness-repro
I=$B/install/vendors/customize
H=/workspace/dsh/harness/repro
mkdir -p $H
source $I/bin/set_env.bash

cat > $H/driver.cpp <<'EOF'
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_table_probe.h"

static const char* NM(int r) {
    switch (r) {
        case 0: return "ACL_SUCCESS";
        case 1: return "ACL_ERROR_INVALID_PARAM";
        case 2: return "ACL_ERROR_UNINITIALIZE";
        case 507000: return "ACL_ERROR_RT_PARAM_INVALID";
        case 507011: return "ACL_ERROR_RT_DEVICE_TASK_ABORT";
        case 507013: return "ACL_ERROR_RT_OVER_FLOW";
        case 507015: return "ACL_ERROR_RT_MEMORY_OPERATE_FAILED";
        case 507018: return "ACL_ERROR_RT_AICORE_TIMEOUT";
        case 507035: return "ACL_ERROR_RT_DEVICE_MEM_ERROR";
        case 507053: return "ACL_ERROR_RT_AICORE_EXCEPTION";
        case 507057: return "ACL_ERROR_RT_AIVECTOR_EXCEPTION";
        default: return "";
    }
}
#define STEP(label, expr) do { int _r = (int)(expr); \
    printf("  %-34s rc=%-8d %s\n", label, _r, NM(_r)); \
    if (_r != 0) { printf("  MSG: %s\n", aclGetRecentErrMsg()); return _r; } } while (0)

int main(int argc, char** argv)
{
    int mode  = (argc > 1) ? atoi(argv[1]) : 0;
    int ntab  = (argc > 2) ? atoi(argv[2]) : 2048;
    int uoff  = (argc > 3) ? atoi(argv[3]) : 64;
    int padkb = (argc > 4) ? atoi(argv[4]) : 0;
    printf("ARM mode=%d ntab=%d uoff=%d padkb=%d\n", mode, ntab, uoff, padkb);

    STEP("aclInit", aclInit(nullptr));
    STEP("aclrtSetDevice(0)", aclrtSetDevice(0));
    aclrtStream stream = nullptr;
    STEP("aclrtCreateStream", aclrtCreateStream(&stream));

    size_t xb = (size_t)ntab * 4, yb = (size_t)ntab * 4;
    size_t d1 = (size_t)uoff / 64 + 1, d2 = (size_t)padkb + 1;
    size_t pb = (size_t)(mode + 1) * d1 * d2 * 4;
    std::vector<float>   hx(ntab, 1.0f);
    std::vector<int32_t> hp((size_t)(mode + 1) * d1 * d2, 0);
    std::vector<int32_t> hy(ntab, 777);

    void *dx = nullptr, *dp = nullptr, *dy = nullptr;
    STEP("aclrtMalloc x", aclrtMalloc(&dx, xb, ACL_MEM_MALLOC_HUGE_FIRST));
    STEP("aclrtMalloc prm", aclrtMalloc(&dp, pb, ACL_MEM_MALLOC_HUGE_FIRST));
    STEP("aclrtMalloc y", aclrtMalloc(&dy, yb, ACL_MEM_MALLOC_HUGE_FIRST));
    STEP("memcpy x H2D", aclrtMemcpy(dx, xb, hx.data(), xb, ACL_MEMCPY_HOST_TO_DEVICE));
    STEP("memcpy prm H2D", aclrtMemcpy(dp, pb, hp.data(), pb, ACL_MEMCPY_HOST_TO_DEVICE));
    STEP("memcpy y H2D", aclrtMemcpy(dy, yb, hy.data(), yb, ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t xd[1] = {ntab}, xs[1] = {1};
    int64_t pd[3] = {mode + 1, (int64_t)d1, (int64_t)d2};
    int64_t ps[3] = {pd[1] * pd[2], pd[2], 1};
    int64_t yd[1] = {ntab}, ys[1] = {1};
    aclTensor* tx = aclCreateTensor(xd, 1, ACL_FLOAT, xs, 0, ACL_FORMAT_ND, xd, 1, dx);
    aclTensor* tp = aclCreateTensor(pd, 3, ACL_INT32, ps, 0, ACL_FORMAT_ND, pd, 3, dp);
    aclTensor* ty = aclCreateTensor(yd, 1, ACL_INT32, ys, 0, ACL_FORMAT_ND, yd, 1, dy);
    printf("  %-34s %s\n", "aclCreateTensor", (tx && tp && ty) ? "ok" : "NULL");

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    STEP("aclnnTableProbeGetWorkspaceSize",
         aclnnTableProbeGetWorkspaceSize(tx, tp, ty, &wsSize, &exec));
    void* ws = nullptr;
    if (wsSize > 0) { STEP("aclrtMalloc ws", aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST)); }

    printf("  --- launch ---\n");
    STEP("aclnnTableProbe (host launch)", aclnnTableProbe(ws, wsSize, exec, stream));
    printf("  --- sync (this is where a device RE surfaces) ---\n");
    STEP("aclrtSynchronizeStream", aclrtSynchronizeStream(stream));

    STEP("memcpy y D2H", aclrtMemcpy(hy.data(), yb, dy, yb, ACL_MEMCPY_DEVICE_TO_HOST));
    printf("  y[0..7] =");
    for (int i = 0; i < 8 && i < ntab; ++i) { printf(" %d", hy[i]); }
    printf("   y[%d] = %d\n", ntab - 1, hy[ntab - 1]);
    int bad = 0, first = -1;
    if (mode == 0 || mode == 1 || mode == 2) {
        for (int i = 0; i < ntab; ++i) { if (hy[i] != i) { ++bad; if (first < 0) { first = i; } } }
    } else {
        for (int i = 0; i < ntab; ++i) { if (hy[i] != 0) { ++bad; if (first < 0) { first = i; } } }
    }
    printf("  VERIFY mismatches=%d/%d %s\n", bad, ntab,
           bad == 0 ? "PASS" : (first >= 0 ? "FAIL" : "?"));

    aclDestroyTensor(tx); aclDestroyTensor(tp); aclDestroyTensor(ty);
    if (ws) { aclrtFree(ws); }
    aclrtFree(dx); aclrtFree(dp); aclrtFree(dy);
    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
EOF

echo "===== compile driver ====="
g++ -O2 -std=c++17 $H/driver.cpp -o $H/driver \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "binary $(stat -c %s $H/driver 2>/dev/null || echo NONE) B"

RUN() {
  echo
  echo "########## $* ##########"
  LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
  ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
      $H/driver "$@"
  echo "  [process exit=$?]"
}

echo
echo "=========================================================="
echo " PHASE A: control (scalar SetValue) vs treatment (CreateVecIndex)"
echo "=========================================================="
RUN 0 2048 64 0
RUN 1 2048 64 0
