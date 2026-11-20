#!/bin/bash
# h70 — one shared acl-only driver (fp32 + fp16) + one dtype-aware numpy oracle,
#       so every variant is measured by the SAME binary.
#   run:  LD_LIBRARY_PATH=<variant>/install/vendors/customize/op_api/lib:$AH/lib64 \
#         ASCEND_CUSTOM_OPP_PATH=<variant>/install/vendors/customize \
#         driver2 <m> <K> <n> <D> <r> <reps> <bindir> <fp32|fp16>
# The driver intentionally has NO rpath to any variant: whatever the runtime finds
# through LD_LIBRARY_PATH / ASCEND_CUSTOM_OPP_PATH is what runs.  It prints the md5 of
# the .so that actually provided aclnnRadius so a cross-variant mix-up cannot hide.
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
LINKLIB=/workspace/dsh/variants/v373-ntab/install/vendors/customize/op_api/lib
mkdir -p $S
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "===== 1. oracle3.py ====="
cat > $S/oracle3.py <<'EOF'
import sys, numpy as np
m, K, n, D, r = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
outdir, dt = sys.argv[6], sys.argv[7]
npdt = np.float16 if dt == "fp16" else np.float32
rs = np.random.RandomState(20261120)
x = (rs.rand(n, D).astype(np.float32) * 10.0).astype(npdt)
y = (rs.rand(m, D).astype(np.float32) * 10.0).astype(npdt)
xf = x.astype(np.float32); yf = y.astype(np.float32)
r2 = np.float32(np.float32(r) * np.float32(r))
# pick r on a grid that keeps every |d2 - r2| far above the fp32 rounding floor
grid = np.arange(max(0.5, r - 1.0), r + 1.01, 0.02)
allacc = []
for i in range(m):
    d = xf - yf[i]
    acc = np.zeros(n, np.float32)
    for j in range(D):
        acc = (acc + (d[:, j] * d[:, j]).astype(np.float32)).astype(np.float32)
    allacc.append(acc)
mins = [np.min(np.abs(a - (g * g).astype(np.float32))) for g in grid for a in allacc]
mins = np.array(mins).reshape(len(grid), m)
marg = mins.min(axis=1)
best = int(np.argmax(marg))
r = float(grid[best]); r2 = np.float32(np.float32(r) * np.float32(r))
out = np.full((2, m * K), -1, np.int64)
filled = full = 0
for i in range(m):
    h = np.nonzero(allacc[i] <= r2)[0][:K]
    filled += len(h); full += int(len(h) == K)
    out[0, i * K:i * K + len(h)] = i
    out[1, i * K:i * K + len(h)] = h
x.tofile(outdir + "/x.bin"); y.tofile(outdir + "/y.bin")
np.array([0, n], np.int64).tofile(outdir + "/ptrx.bin")
np.array([0, m], np.int64).tofile(outdir + "/ptry.bin")
out.tofile(outdir + "/ref.bin")
open(outdir + "/r.txt", "w").write("%.4f\n" % r)
print("ORACLE dt=%s m=%d K=%d n=%d D=%d r=%.3f margin=%.2e filled=%d/%d full_queries=%d"
      % (dt, m, K, n, D, r, marg[best], filled, m * K, full))
EOF

echo
echo "===== 2. driver2.cpp ====="
cat > $S/driver2.cpp <<'EOF'
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <vector>
#include <algorithm>
#include <dlfcn.h>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

static std::vector<char> slurp(const char* p) {
    FILE* f = fopen(p, "rb");
    if (!f) { fprintf(stderr, "MISSING %s\n", p); exit(9); }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    std::vector<char> v(n);
    if (fread(v.data(), 1, n, f) != (size_t)n) exit(9);
    fclose(f);
    return v;
}

int main(int argc, char** argv)
{
    if (argc < 9) { printf("usage: driver2 m K n D r reps bindir fp32|fp16\n"); return 2; }
    long m = atol(argv[1]), K = atol(argv[2]), n = atol(argv[3]), D = atol(argv[4]);
    double r = atof(argv[5]);
    int reps = atoi(argv[6]);
    const char* bindir = argv[7];
    bool h16 = (strcmp(argv[8], "fp16") == 0);
    aclDataType adt = h16 ? ACL_FLOAT16 : ACL_FLOAT;

    Dl_info di;
    const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=%s MD5=%s\n", getenv("VAR_NAME") ? getenv("VAR_NAME") : "?",
           getenv("VAR_MD5") ? getenv("VAR_MD5") : "?");
    printf("LIB aclnnRadius from %s\n", solib);
    printf("shape m=%ld K=%ld n=%ld D=%ld r=%g reps=%d dtype=%s\n", m, K, n, D, r, reps, argv[8]);

    char p[512]; std::vector<char> bx, by, bpx, bpy, bref;
    snprintf(p, sizeof p, "%s/x.bin", bindir);    bx  = slurp(p);
    snprintf(p, sizeof p, "%s/y.bin", bindir);    by  = slurp(p);
    snprintf(p, sizeof p, "%s/ptrx.bin", bindir); bpx = slurp(p);
    snprintf(p, sizeof p, "%s/ptry.bin", bindir); bpy = slurp(p);
    snprintf(p, sizeof p, "%s/ref.bin", bindir);  bref = slurp(p);

    int rc = (int)aclInit(nullptr);
    if (rc == 0) rc = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (rc == 0) rc = (int)aclrtCreateStream(&stream);
    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr;
    if (rc == 0) rc = (int)aclrtMalloc(&dx, bx.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dy, by.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpx, bpx.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpy, bpy.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dout, bref.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMemcpy(dx, bx.size(), bx.data(), bx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dy, by.size(), by.data(), by.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpx, bpx.size(), bpx.data(), bpx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpy, bpy.size(), bpy.data(), bpy.size(), ACL_MEMCPY_HOST_TO_DEVICE);

    int64_t xd[2] = {n, D}, xs[2] = {D, 1};
    int64_t yd[2] = {m, D}, ys[2] = {D, 1};
    int64_t pd[1] = {2}, ps[1] = {1};
    int64_t od[1] = {2 * m * K}, os[1] = {1};
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    if (rc == 0) {
        tx  = aclCreateTensor(xd, 2, adt, xs, 0, ACL_FORMAT_ND, xd, 2, dx);
        ty  = aclCreateTensor(yd, 2, adt, ys, 0, ACL_FORMAT_ND, yd, 2, dy);
        tpx = aclCreateTensor(pd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pd, 1, dpx);
        tpy = aclCreateTensor(pd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pd, 1, dpy);
        to  = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, dout);
        if (!tx || !ty || !tpx || !tpy || !to) rc = -1;
    }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, false, to, &wsSize, &exec);
    void* ws = nullptr;
    if (rc == 0 && wsSize > 0) rc = (int)aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclSetAclOpExecutorRepeatable(exec);
    int call_rc = rc;
    if (rc == 0) {
        for (int i = 0; i < 5; ++i) call_rc = (int)aclnnRadius(ws, wsSize, exec, stream);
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
        std::vector<char> got(bref.size());
        int mr = (int)aclrtMemcpy(got.data(), bref.size(), dout, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr == 0) {
            const int64_t* g = (const int64_t*)got.data();
            const int64_t* e = (const int64_t*)bref.data();
            ncmp = (int)(bref.size() / 8); bad = 0;
            for (int i = 0; i < ncmp; ++i) if (g[i] != e[i]) {
                if (bad < 10) printf("MM i=%d slot=%d row=%d got=%lld want=%lld\n",
                                     i, i % (int)(K), (i / (int)(K)) >= (int)m ? 1 : 0,
                                     (long long)g[i], (long long)e[i]);
                ++bad;
            }
            const char* ob = getenv("OUTBIN");
            if (ob) { FILE* f = fopen(ob, "wb"); if (f) { fwrite(got.data(), 1, got.size(), f); fclose(f); } }
        } else call_rc = mr;
    }
    printf("RUN rc=%d verify=%s mismatches=%d/%d\n", call_rc,
           (call_rc == 0 ? (bad == 0 ? "PASS" : "FAIL") : "SKIP"), bad, ncmp);
    if (call_rc != 0) {
        const char* msg = aclGetRecentErrMsg();
        if (msg && msg[0]) { printf("MSG: %.400s\n", msg); }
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
    if (dx) aclrtFree(dx); if (dy) aclrtFree(dy);
    if (dpx) aclrtFree(dpx); if (dpy) aclrtFree(dpy); if (dout) aclrtFree(dout);
    if (stream) aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return (call_rc == 0 && bad == 0) ? 0 : 1;
}
EOF

echo
echo "===== 3. compile (no rpath: the runtime chooses the variant) ====="
g++ -O2 -std=c++17 $S/driver2.cpp -o $S/driver2 \
    -I$AH/include -I$LINKLIB/../include \
    -L$LINKLIB -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl -ldl 2>&1 | head -20
ls -l $S/driver2 && echo "OK"
