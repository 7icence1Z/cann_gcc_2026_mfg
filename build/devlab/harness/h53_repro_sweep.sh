#!/bin/bash
# h53 — Phase A/B sweep. One process per parameter combo; prints a compact table.
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
B=/workspace/dsh/builds/harness-repro
I=$B/install/vendors/customize
H=/workspace/dsh/harness/repro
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
        case 0: return "SUCCESS";
        case 1: return "INVALID_PARAM";
        case 2: return "UNINITIALIZE";
        case 507011: return "RT_DEVICE_TASK_ABORT";
        case 507015: return "RT_MEMORY_OPERATE_FAILED";
        case 507018: return "RT_AICORE_TIMEOUT";
        case 507035: return "RT_DEVICE_MEM_ERROR";
        case 507053: return "RT_AICORE_EXCEPTION";
        case 507057: return "RT_AIVECTOR_EXCEPTION";
        default: return "";
    }
}

int main(int argc, char** argv)
{
    int mode  = (argc > 1) ? atoi(argv[1]) : 0;
    int ntab  = (argc > 2) ? atoi(argv[2]) : 2048;
    int uoff  = (argc > 3) ? atoi(argv[3]) : 64;
    int padkb = (argc > 4) ? atoi(argv[4]) : 0;
    int bdim  = (argc > 5) ? atoi(argv[5]) : 1;
    int pre   = (argc > 6) ? atoi(argv[6]) : 0;
    const char* what = "init";
    int r = 0;

    r = (int)aclInit(nullptr);
    if (r == 0) { r = (int)aclrtSetDevice(0); }
    aclrtStream stream = nullptr;
    if (r == 0) { r = (int)aclrtCreateStream(&stream); }

    size_t xb = (size_t)ntab * 4;
    size_t d0 = (size_t)mode + 1, d1 = (size_t)uoff / 64 + 1, d2 = (size_t)padkb + 1;
    size_t d3 = (size_t)bdim, d4 = (size_t)pre + 1;
    size_t pn = d0 * d1 * d2 * d3 * d4, pb = pn * 4;
    std::vector<float>   hx(ntab, 1.0f);
    std::vector<int32_t> hp(pn, 0);
    std::vector<int32_t> hy(ntab, 777);
    void *dx = nullptr, *dp = nullptr, *dy = nullptr;
    if (r == 0) { r = (int)aclrtMalloc(&dx, xb, ACL_MEM_MALLOC_HUGE_FIRST); }
    if (r == 0) { r = (int)aclrtMalloc(&dp, pb, ACL_MEM_MALLOC_HUGE_FIRST); }
    if (r == 0) { r = (int)aclrtMalloc(&dy, xb, ACL_MEM_MALLOC_HUGE_FIRST); }
    if (r == 0) { r = (int)aclrtMemcpy(dx, xb, hx.data(), xb, ACL_MEMCPY_HOST_TO_DEVICE); }
    if (r == 0) { r = (int)aclrtMemcpy(dp, pb, hp.data(), pb, ACL_MEMCPY_HOST_TO_DEVICE); }
    if (r == 0) { r = (int)aclrtMemcpy(dy, xb, hy.data(), xb, ACL_MEMCPY_HOST_TO_DEVICE); }

    int64_t xd[1] = {ntab}, xs[1] = {1};
    int64_t pd[5] = {(int64_t)d0, (int64_t)d1, (int64_t)d2, (int64_t)d3, (int64_t)d4};
    int64_t ps[5] = {pd[1]*pd[2]*pd[3]*pd[4], pd[2]*pd[3]*pd[4], pd[3]*pd[4], pd[4], 1};
    aclTensor* tx = nullptr; aclTensor* tp = nullptr; aclTensor* ty = nullptr;
    if (r == 0) {
        tx = aclCreateTensor(xd, 1, ACL_FLOAT, xs, 0, ACL_FORMAT_ND, xd, 1, dx);
        tp = aclCreateTensor(pd, 5, ACL_INT32, ps, 0, ACL_FORMAT_ND, pd, 5, dp);
        ty = aclCreateTensor(xd, 1, ACL_INT32, xs, 0, ACL_FORMAT_ND, xd, 1, dy);
        if (!tx || !tp || !ty) { r = -1; what = "aclCreateTensor"; }
    }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    if (r == 0) { what = "GetWorkspaceSize"; r = (int)aclnnTableProbeGetWorkspaceSize(tx, tp, ty, &wsSize, &exec); }
    void* ws = nullptr;
    if (r == 0 && wsSize > 0) { r = (int)aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST); }
    if (r == 0) { what = "launch(host)"; r = (int)aclnnTableProbe(ws, wsSize, exec, stream); }
    if (r == 0) { what = "sync";        r = (int)aclrtSynchronizeStream(stream); }

    int bad = -1;
    if (r == 0) {
        r = (int)aclrtMemcpy(hy.data(), xb, dy, xb, ACL_MEMCPY_DEVICE_TO_HOST);
        if (r == 0) {
            bad = 0;
            int want0 = (mode == 3) ? 0 : 1;   // mode3 Duplicate -> zeros
            for (int i = 0; i < ntab; ++i) {
                int want = (mode == 3) ? 0 : i;
                (void)want0;
                if (hy[i] != want) { ++bad; }
            }
        } else { what = "D2H"; }
    }
    const char* msg = (r != 0) ? aclGetRecentErrMsg() : "";
    printf("RESULT mode=%d ntab=%-5d uoff=%-6d padkb=%-4d bdim=%-3d pre=%d  rc=%-7d %-24s at=%-16s %s\n",
           mode, ntab, uoff, padkb, bdim, pre, r, NM(r), what,
           (r == 0) ? ((bad == 0) ? "verify=PASS" : "verify=FAIL") : "");
    if (r != 0 && msg && msg[0]) {
        char clean[400]; int j = 0;
        for (int i = 0; msg[i] && j < 380; ++i) { char c = msg[i]; clean[j++] = (c=='\n'||c=='\r') ? ' ' : c; }
        clean[j] = 0;
        printf("       MSG: %s\n", clean);
    }
    if (ty) aclDestroyTensor(ty);
    if (tp) aclDestroyTensor(tp);
    if (tx) aclDestroyTensor(tx);
    if (ws) aclrtFree(ws);
    if (dx) aclrtFree(dx);
    if (dp) aclrtFree(dp);
    if (dy) aclrtFree(dy);
    if (stream) aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return (r == 0 && bad == 0) ? 0 : 1;
}
EOF

echo "===== compile ====="
g++ -O2 -std=c++17 $H/driver.cpp -o $H/driver \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "binary $(stat -c %s $H/driver 2>/dev/null || echo NONE) B"

R() {
  LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
  ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
      timeout 180 $H/driver "$@" 2>&1 | grep -E 'RESULT|MSG'
  if [ $? -ne 0 ]; then echo "RESULT $* -> TIMEOUT/none"; fi
}

echo
echo "===== S1: primitive x pipeline (ntab=2048, uoff=64, padkb=0, bdim=1) ====="
for m in 0 1 2 3; do R $m 2048 64 0 1 0; done

echo
echo "===== S2: blockDim (the real kernel uses 20 AIC) ====="
for b in 1 2 20 40; do R 0 2048 64 0 $b 0; done
for b in 1 2 20 40; do R 1 2048 64 0 $b 0; done

echo
echo "===== S3: UB fill level (pad allocated before the table buffer) ====="
for p in 0 32 64 128 160; do R 0 2048 64 $p 20 0; done
for p in 0 32 64 128 160; do R 1 2048 64 $p 20 0; done

echo
echo "===== S4: preceding scalar table fill (real prologue does this) ====="
for m in 0 1; do R $m 2048 64 0 20 1; done

echo
echo "===== S5: table length ====="
for n in 8 64 256 1024 2048; do R 1 $n 64 0 20 0; done

echo
echo "===== S6: slot byte offset inside the buffer ====="
for u in 0 64 256 1024 4096 57344; do R 1 2048 $u 0 20 0; done

echo
echo "END OF SWEEP"
