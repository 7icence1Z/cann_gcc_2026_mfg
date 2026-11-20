#!/bin/bash
# h62 — build the acl-only driver for the REAL Radius kernel, then run ONE shape.
#   argv: <variant-dir> <m> <K> <n> <D> <r> [reps]
# Oracle: numpy, independent of the kernel (writes inputs + reference as .bin).
set +e
V=${1:-/workspace/dsh/variants/v373-ntab}; shift
M=${1:-20}; KK=${2:-16}; NN=${3:-2048}; DD=${4:-2}; RR=${5:-2.0}; REPS=${6:-30}
NAME=$(basename "$V")
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$V/install/vendors/customize
H=$V/run
mkdir -p $H
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I:${ASCEND_CUSTOM_OPP_PATH}
echo "  ASCEND_CUSTOM_OPP_PATH=$ASCEND_CUSTOM_OPP_PATH"
echo "  set_env.bash says: $(cat $I/bin/set_env.bash 2>/dev/null | tr '\n' ';' | head -c 300)"

echo "===== 0. build state ====="
grep -c . $V/logs/build.log 2>/dev/null | sed 's/^/  build.log lines: /'
grep -E 'BUILD_RC=|error:|Error ' $V/logs/build.log 2>/dev/null | head -8
ls $V/logs/build.done 2>/dev/null && echo "  build.done present"
ls $I/op_api/lib/libcust_opapi.so 2>/dev/null || echo "  !! libcust_opapi.so NOT installed yet"

echo
echo "===== 1. numpy oracle -> .bin ====="
cat > $H/oracle.py <<'EOF'
import sys, numpy as np
m, K, n, D, r = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
outdir = sys.argv[6]
rs = np.random.RandomState(20261120)
x = (rs.rand(n, D).astype(np.float32) * 10.0).astype(np.float32)
y = (rs.rand(m, D).astype(np.float32) * 10.0).astype(np.float32)
d2all = ((x[None, :, :].astype(np.float64) - y[:, None, :].astype(np.float64)) ** 2).sum(2)
r2 = np.float64(r) * np.float64(r)
border = int((np.abs(d2all - r2) < 1e-4).sum())
out = np.full((2, m * K), -1, np.int64)
nempty = 0
for i in range(m):
    hits = np.nonzero(d2all[i] <= r2)[0][:K]
    if len(hits) == 0:
        nempty += 1
    out[0, i * K:i * K + len(hits)] = i
    out[1, i * K:i * K + len(hits)] = hits
x.tofile(outdir + "/x.bin"); y.tofile(outdir + "/y.bin")
np.array([0, n], np.int64).tofile(outdir + "/ptrx.bin")
np.array([0, m], np.int64).tofile(outdir + "/ptry.bin")
out.tofile(outdir + "/ref.bin")
print("ORACLE m=%d K=%d n=%d D=%d r=%g  filled_slots=%d/%d empty_queries=%d borderline_d2=%d"
      % (m, K, n, D, r, int((out[0] >= 0).sum()), m * K, nempty, border))
EOF
/usr/local/python3.12.16/bin/python3 $H/oracle.py $M $KK $NN $DD $RR $H 2>&1 | tail -3
echo "bins: $(ls -l $H/*.bin 2>/dev/null | wc -l)"

echo
echo "===== 2. compile driver ====="
cat > $H/driver.cpp <<'EOF'
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <vector>
#include <algorithm>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

static const char* NM(int r) {
    switch (r) {
        case 0: return "SUCCESS";
        case 507015: return "RT_MEMORY_OPERATE_FAILED";
        case 507018: return "RT_AICORE_TIMEOUT";
        case 507035: return "RT_DEVICE_MEM_ERROR";
        case 507053: return "RT_AICORE_EXCEPTION";
        case 507057: return "RT_AIVECTOR_EXCEPTION";
        default: return "";
    }
}
static std::vector<char> slurp(const char* p) {
    std::vector<char> v;
    FILE* f = fopen(p, "rb");
    if (!f) { perror(p); exit(9); }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    v.resize(n);
    if (fread(v.data(), 1, n, f) != (size_t)n) { perror("fread"); exit(9); }
    fclose(f);
    return v;
}

int main(int argc, char** argv)
{
    if (argc < 8) { printf("usage: driver m K n D r reps bindir\n"); return 2; }
    int64_t m = atoll(argv[1]), K = atoll(argv[2]), n = atoll(argv[3]), D = atoll(argv[4]);
    double  r = atof(argv[5]);
    int     reps = atoi(argv[6]);
    const char* bindir = argv[7];
    printf("VARIANT=%s MD5=%s\n", getenv("VAR_NAME") ? getenv("VAR_NAME") : "?",
           getenv("VAR_MD5") ? getenv("VAR_MD5") : "?");
    printf("shape m=%ld K=%ld n=%ld D=%ld r=%g reps=%d dtype=fp32\n",
           (long)m, (long)K, (long)n, (long)D, r, reps);

    char p[512]; std::vector<char> bx, by, bpx, bpy, bref;
    snprintf(p, sizeof p, "%s/x.bin", bindir);    bx  = slurp(p);
    snprintf(p, sizeof p, "%s/y.bin", bindir);    by  = slurp(p);
    snprintf(p, sizeof p, "%s/ptrx.bin", bindir); bpx = slurp(p);
    snprintf(p, sizeof p, "%s/ptry.bin", bindir); bpy = slurp(p);
    snprintf(p, sizeof p, "%s/ref.bin", bindir);  bref = slurp(p);

    int r0 = (int)aclInit(nullptr);
    if (r0 == 0) r0 = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (r0 == 0) r0 = (int)aclrtCreateStream(&stream);

    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr;
    size_t sx = bx.size(), sy = by.size(), spx = bpx.size(), spy = bpy.size(), sout = bref.size();
    if (r0 == 0) r0 = (int)aclrtMalloc(&dx, sx, ACL_MEM_MALLOC_HUGE_FIRST);
    if (r0 == 0) r0 = (int)aclrtMalloc(&dy, sy, ACL_MEM_MALLOC_HUGE_FIRST);
    if (r0 == 0) r0 = (int)aclrtMalloc(&dpx, spx, ACL_MEM_MALLOC_HUGE_FIRST);
    if (r0 == 0) r0 = (int)aclrtMalloc(&dpy, spy, ACL_MEM_MALLOC_HUGE_FIRST);
    if (r0 == 0) r0 = (int)aclrtMalloc(&dout, sout, ACL_MEM_MALLOC_HUGE_FIRST);
    if (r0 == 0) r0 = (int)aclrtMemcpy(dx, sx, bx.data(), sx, ACL_MEMCPY_HOST_TO_DEVICE);
    if (r0 == 0) r0 = (int)aclrtMemcpy(dy, sy, by.data(), sy, ACL_MEMCPY_HOST_TO_DEVICE);
    if (r0 == 0) r0 = (int)aclrtMemcpy(dpx, spx, bpx.data(), spx, ACL_MEMCPY_HOST_TO_DEVICE);
    if (r0 == 0) r0 = (int)aclrtMemcpy(dpy, spy, bpy.data(), spy, ACL_MEMCPY_HOST_TO_DEVICE);

    int64_t xd[2] = {n, D}, xs[2] = {D, 1};
    int64_t yd[2] = {m, D}, ys[2] = {D, 1};
    int64_t pd[1] = {2},   ps[1] = {1};
    int64_t od[1] = {2 * m * K}, os[1] = {1};
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    if (r0 == 0) {
        tx  = aclCreateTensor(xd, 2, ACL_FLOAT,  xs, 0, ACL_FORMAT_ND, xd, 2, dx);
        ty  = aclCreateTensor(yd, 2, ACL_FLOAT,  ys, 0, ACL_FORMAT_ND, yd, 2, dy);
        tpx = aclCreateTensor(pd, 1, ACL_INT64,  ps, 0, ACL_FORMAT_ND, pd, 1, dpx);
        tpy = aclCreateTensor(pd, 1, ACL_INT64,  ps, 0, ACL_FORMAT_ND, pd, 1, dpy);
        to  = aclCreateTensor(od, 1, ACL_INT64,  os, 0, ACL_FORMAT_ND, od, 1, dout);
        if (!tx || !ty || !tpx || !tpy || !to) { r0 = -1; }
    }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    int rc = r0;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, false, to, &wsSize, &exec);
    void* ws = nullptr;
    if (rc == 0 && wsSize > 0) rc = (int)aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclSetAclOpExecutorRepeatable(exec);

    int call_rc = 0;
    if (rc == 0) {
        for (int i = 0; i < 5; ++i) { call_rc = (int)aclnnRadius(ws, wsSize, exec, stream); }
        if (call_rc == 0) call_rc = (int)aclrtSynchronizeStream(stream);
    }
    std::vector<float> ms_list;
    if (call_rc == 0) {
        aclrtEvent e0 = nullptr, e1 = nullptr;
        aclrtCreateEvent(&e0); aclrtCreateEvent(&e1);
        for (int i = 0; i < reps; ++i) {
            aclrtRecordEvent(e0, stream);
            int rr = (int)aclnnRadius(ws, wsSize, exec, stream);
            aclrtRecordEvent(e1, stream);
            if (rr != 0) { call_rc = rr; break; }
            aclrtSynchronizeEvent(e1);
            float ms = 0.f;
            aclrtEventElapsedTime(&ms, e0, e1);
            ms_list.push_back(ms);
        }
        aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
    }

    int bad = -1, ncmp = 0;
    if (call_rc == 0) {
        std::vector<char> got(sout);
        int mr = (int)aclrtMemcpy(got.data(), sout, dout, sout, ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr == 0) {
            const int64_t* g = (const int64_t*)got.data();
            const int64_t* e = (const int64_t*)bref.data();
            ncmp = (int)(sout / 8);
            bad = 0;
            for (int i = 0; i < ncmp; ++i) if (g[i] != e[i]) ++bad;
        } else { call_rc = mr; }
    }
    printf("RUN rc=%d %s verify=%s mismatches=%d/%d\n", call_rc, NM(call_rc),
           (call_rc == 0 ? (bad == 0 ? "PASS" : "FAIL") : "SKIP"), bad, ncmp);
    if (call_rc != 0) {
        const char* msg = aclGetRecentErrMsg();
        if (msg && msg[0]) printf("MSG: %s\n", msg);
    }
    if (!ms_list.empty()) {
        std::sort(ms_list.begin(), ms_list.end());
        double sum = 0; for (float v : ms_list) sum += v;
        printf("TIMING n=%d kernel_us median=%.3f min=%.3f mean=%.3f max=%.3f\n",
               (int)ms_list.size(), ms_list[ms_list.size()/2]*1000.0, ms_list[0]*1000.0,
               sum/ms_list.size()*1000.0, ms_list.back()*1000.0);
    }
    if (to) aclDestroyTensor(to);
    if (tpy) aclDestroyTensor(tpy);
    if (tpx) aclDestroyTensor(tpx);
    if (ty) aclDestroyTensor(ty);
    if (tx) aclDestroyTensor(tx);
    if (ws) aclrtFree(ws);
    if (dx) aclrtFree(dx);
    if (dy) aclrtFree(dy);
    if (dpx) aclrtFree(dpx);
    if (dpy) aclrtFree(dpy);
    if (dout) aclrtFree(dout);
    if (stream) aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return (call_rc == 0 && bad == 0) ? 0 : 1;
}
EOF
g++ -O2 -std=c++17 $H/driver.cpp -o $H/driver \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -15
echo "binary $(stat -c %s $H/driver 2>/dev/null || echo NONE) B"

echo
echo "===== 3. one run ====="
MD5=$(cut -d' ' -f1 $V/MD5.txt)
VAR_NAME=$NAME VAR_MD5=$MD5 \
LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
  timeout 240 $H/driver $M $KK $NN $DD $RR $REPS $H 2>&1 | grep -Ev '^$'
echo "[exit=$?]"
