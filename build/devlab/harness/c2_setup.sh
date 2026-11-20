#!/bin/bash
# c2 — build the MULTI-BATCH acl-only driver (c2/c8 run the seg = per-query scalar chain,
#       which no existing driver can reach: they all pass ptr_x=[0,n] i.e. bx=1).
#   oracle_c2.py : multi-batch wrap oracle (v313 semantics) + adaptive r (keeps |d2-r2| far)
#   driver3      : <m> <K> <n> <D> <r> <bx> <by> <reps> <bindir> <fp32|fp16>
set +e
V=/workspace/dsh/variants/v373-ntab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$V/install/vendors/customize
S=/workspace/dsh/c2
mkdir -p $S
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "===== 0. install dir ====="
cat $V/MD5.txt
ls -l $I/op_api/lib/libcust_opapi.so $I/op_api/include/aclnn_radius.h 2>&1

echo
echo "===== 1. oracle_c2.py (multi-batch, v313 wrap semantics) ====="
cat > $S/oracle_c2.py <<'PYEOF'
import sys, numpy as np
m, K, n, D = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
r_in = float(sys.argv[5]); bx, by = int(sys.argv[6]), int(sys.argv[7])
outdir, dt = sys.argv[8], sys.argv[9]
npdt = np.float16 if dt == "fp16" else np.float32
rs = np.random.RandomState(20261120)
L = 10.0
x = (rs.rand(n, D).astype(np.float32) * L).astype(npdt)
y = (rs.rand(m, D).astype(np.float32) * L).astype(npdt)
xf = x.astype(np.float32); yf = y.astype(np.float32)

# acc[i,j] = sum_d (x[j,d]-y[i,d])^2, accumulated in fp32 exactly like the kernel order
acc = np.zeros((m, n), np.float32)
for i in range(m):
    d = xf - yf[i]
    a = np.zeros(n, np.float32)
    for q in range(D):
        a = (a + (d[:, q] * d[:, q]).astype(np.float32)).astype(np.float32)
    acc[i] = a

if r_in > 0:
    r = r_in
else:
    # target 1.5*K hits on average; then slide r on a 0.01 grid to maximise the margin
    r0 = float(np.sqrt(1.5 * K * L * L / (np.pi * max(n, 1))))
    grid = np.arange(max(0.30, r0 - 0.45), r0 + 0.46, 0.01)
    marg = np.array([np.min(np.abs(acc - np.float32(np.float32(g) ** 2))) for g in grid])
    r = float(grid[int(np.argmax(marg))])
r2 = np.float32(np.float32(r) * np.float32(r))

# ---- ptr arrays: evenly split, both sides monotone and ending on n / m ----
px = np.array([round(b * n / bx) for b in range(bx + 1)], np.int64)
py = np.array([round(b * m / by) for b in range(by + 1)], np.int64)
px[bx] = n; py[by] = m

out = np.full((2, m * K), -1, np.int64)
filled = 0; fullq = 0
for i in range(m):
    hit = acc[i] <= r2
    gl = np.nonzero(hit)[0]
    b = int(np.searchsorted(py, i, side="right")) - 1
    b = min(b, by - 1)
    if bx > 1 and b < bx:
        xb, xbe = int(px[b]), int(px[b + 1])
    else:
        xb, xbe = int(px[bx - 1]), int(px[bx])
    c = int(hit[xb:xbe].sum()) if xbe > xb else 0
    h = min(c, K)
    head = gl[:h]
    # tail: wrap starting at xbe -> [xbe,n) then [0,xb)
    tail = np.concatenate([np.nonzero(hit[xbe:])[0] + xbe, np.nonzero(hit[:xb])[0]])
    tail = tail[:max(0, K - h)]
    idx = np.concatenate([head, tail])
    out[0, i * K:i * K + len(idx)] = i
    out[1, i * K:i * K + len(idx)] = idx
    filled += len(idx); fullq += int(len(idx) == K)

x.tofile(outdir + "/x.bin"); y.tofile(outdir + "/y.bin")
px.tofile(outdir + "/ptrx.bin"); py.tofile(outdir + "/ptry.bin")
out.tofile(outdir + "/ref.bin")
open(outdir + "/r.txt", "w").write("%.4f\n" % r)
mm = np.min(np.abs(acc - r2))
print("ORACLE dt=%s m=%d K=%d n=%d D=%d bx=%d by=%d r=%.4f margin=%.2e filled=%d/%d full=%d/%d"
      % (dt, m, K, n, D, bx, by, r, mm, filled, m * K, fullq, m))
PYEOF

echo
echo "===== 2. driver3.cpp (multi-batch) ====="
cat > $S/driver3.cpp <<'CPPEOF'
#include <cstdio>
#include <cstdlib>
#include <cstring>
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
    fclose(f); return v;
}

int main(int argc, char** argv)
{
    if (argc < 11) { printf("usage: driver3 m K n D r bx by reps bindir fp32|fp16\n"); return 2; }
    long m = atol(argv[1]), K = atol(argv[2]), n = atol(argv[3]), D = atol(argv[4]);
    double r = atof(argv[5]);
    long bx = atol(argv[6]), by = atol(argv[7]);
    int reps = atoi(argv[8]);
    const char* bindir = argv[9];
    bool h16 = (strcmp(argv[10], "fp16") == 0);
    aclDataType adt = h16 ? ACL_FLOAT16 : ACL_FLOAT;
    long rx = bx + 1, ry = by + 1;

    Dl_info di; const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=%s MD5=%s\n", getenv("VAR_NAME") ? getenv("VAR_NAME") : "?",
           getenv("VAR_MD5") ? getenv("VAR_MD5") : "?");
    printf("LIB aclnnRadius from %s\n", solib);
    printf("shape m=%ld K=%ld n=%ld D=%ld r=%g bx=%ld by=%ld reps=%d dtype=%s\n",
           m, K, n, D, r, bx, by, reps, argv[10]);

    char p[512]; std::vector<char> bx_, by_, bpx, bpy, bref;
    snprintf(p, sizeof p, "%s/x.bin", bindir);     bx_ = slurp(p);
    snprintf(p, sizeof p, "%s/y.bin", bindir);     by_ = slurp(p);
    snprintf(p, sizeof p, "%s/ptrx.bin", bindir);  bpx = slurp(p);
    snprintf(p, sizeof p, "%s/ptry.bin", bindir);  bpy = slurp(p);
    snprintf(p, sizeof p, "%s/ref.bin", bindir);   bref = slurp(p);
    if ((long)bpx.size() != rx * 8 || (long)bpy.size() != ry * 8) {
        printf("BADPTR sizes %zu %zu want %ld %ld\n", bpx.size(), bpy.size(), rx * 8, ry * 8);
        return 3;
    }

    int rc = (int)aclInit(nullptr);
    if (rc == 0) rc = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (rc == 0) rc = (int)aclrtCreateStream(&stream);
    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr;
    if (rc == 0) rc = (int)aclrtMalloc(&dx, bx_.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dy, by_.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpx, bpx.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpy, bpy.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dout, bref.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMemcpy(dx, bx_.size(), bx_.data(), bx_.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dy, by_.size(), by_.data(), by_.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpx, bpx.size(), bpx.data(), bpx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpy, bpy.size(), bpy.data(), bpy.size(), ACL_MEMCPY_HOST_TO_DEVICE);

    int64_t xd[2] = {n, D}, xs[2] = {D, 1};
    int64_t yd[2] = {m, D}, ys[2] = {D, 1};
    int64_t pdx[1] = {rx}, pdy[1] = {ry}, ps[1] = {1};
    int64_t od[1] = {2 * m * K}, os[1] = {1};
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    if (rc == 0) {
        tx  = aclCreateTensor(xd, 2, adt, xs, 0, ACL_FORMAT_ND, xd, 2, dx);
        ty  = aclCreateTensor(yd, 2, adt, ys, 0, ACL_FORMAT_ND, yd, 2, dy);
        tpx = aclCreateTensor(pdx, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdx, 1, dpx);
        tpy = aclCreateTensor(pdy, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdy, 1, dpy);
        to  = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, dout);
        if (!tx || !ty || !tpx || !tpy || !to) rc = -1;
    }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, (float)r, K, false, to, &wsSize, &exec);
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
    int bad = -1, ncmp = 0; long filled = -1, empty = -1;
    if (call_rc == 0) {
        std::vector<char> got(bref.size());
        int mr = (int)aclrtMemcpy(got.data(), bref.size(), dout, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr == 0) {
            const int64_t* g = (const int64_t*)got.data();
            const int64_t* e = (const int64_t*)bref.data();
            ncmp = (int)(bref.size() / 8); bad = 0;
            for (int i = 0; i < ncmp; ++i) if (g[i] != e[i]) ++bad;
            filled = 0;
            for (long q = 0; q < m; ++q)
                for (long s = 0; s < K; ++s) if (g[q * K + s] >= 0) ++filled;
            empty = m * K - filled;
        } else call_rc = mr;
    }
    printf("RUN rc=%d verify=%s mismatches=%d/%d\n", call_rc,
           (call_rc == 0 ? (bad == 0 ? "PASS" : "FAIL") : "SKIP"), bad, ncmp);
    if (filled >= 0) printf("OUTSTAT filled=%ld empty=%ld slots=%ld fill_rate=%.4f\n",
                            filled, empty, m * K, (double)filled / (double)(m * K));
    if (bad > 0) {
        const int64_t* g = nullptr; const int64_t* e2 = nullptr;
        (void)g; (void)e2;
        printf("FAILHEAD (first mismatching positions printed by shell if needed)\n");
    }
    if (call_rc != 0) {
        const char* msg = aclGetRecentErrMsg();
        if (msg && msg[0]) printf("MSG: %.400s\n", msg);
    }
    if (!ms_list.empty()) {
        std::sort(ms_list.begin(), ms_list.end());
        double sum = 0; for (float v : ms_list) sum += v;
        printf("TIMING n=%d kernel_us median=%.3f min=%.3f mean=%.3f max=%.3f\n",
               (int)ms_list.size(), ms_list[ms_list.size()/2]*1000.0, ms_list[0]*1000.0,
               sum/ms_list.size()*1000.0, ms_list.back()*1000.0);
    }
    if (to) aclDestroyTensor(to); if (tpy) aclDestroyTensor(tpy);
    if (tpx) aclDestroyTensor(tpx); if (ty) aclDestroyTensor(ty);
    if (tx) aclDestroyTensor(tx);
    if (ws) aclrtFree(ws);
    if (dx) aclrtFree(dx); if (dy) aclrtFree(dy);
    if (dpx) aclrtFree(dpx); if (dpy) aclrtFree(dpy); if (dout) aclrtFree(dout);
    if (stream) aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return (call_rc == 0 && bad == 0) ? 0 : 1;
}
CPPEOF

echo
echo "===== 3. compile driver3 ====="
source $I/bin/set_env.bash 2>/dev/null
g++ -O2 -std=c++17 $S/driver3.cpp -o $S/driver3 \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl -ldl 2>&1 | head -20
ls -l $S/driver3 && echo COMPILED
