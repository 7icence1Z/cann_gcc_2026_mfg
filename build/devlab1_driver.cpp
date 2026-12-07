// devlab1_driver.cpp — driver3 的测量副本，唯一改动：out 缓冲多分配 8 KB，
// 用于读回 kernel 写出的每核决策槽（[devlab1] P0 探针，见 build/devlab1_prep.py）。
// 计时口径与 driver3 完全一致（5 次 warm-up + reps 次 event 计时）。
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <vector>
#include <algorithm>
#include <fstream>
#include <iterator>
#include <dlfcn.h>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

static std::vector<char> slurp(const char* p) {
    std::ifstream in(p, std::ios::binary);
    if (!in) { fprintf(stderr, "MISSING %s\n", p); exit(9); }
    std::vector<char> v((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    return v;
}

int main(int argc, char** argv)
{
    if (argc < 9) { printf("usage: devlab1_driver m K n D r reps bindir fp32|fp16 [ignSame]\n"); return 2; }
    long m = atol(argv[1]), K = atol(argv[2]), n = atol(argv[3]), D = atol(argv[4]);
    double r = atof(argv[5]);
    int reps = atoi(argv[6]);
    const char* bindir = argv[7];
    bool h16 = (strcmp(argv[8], "fp16") == 0);
    bool ign = (argc > 9) && (atoi(argv[9]) != 0);
    aclDataType adt = h16 ? ACL_FLOAT16 : ACL_FLOAT;

    Dl_info di;
    const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=devlab1p0\n");
    printf("LIB aclnnRadius from %s\n", solib);
    printf("shape m=%ld K=%ld n=%ld D=%ld r=%g reps=%d dtype=%s ign=%d\n",
           m, K, n, D, r, reps, argv[8], (int)ign);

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
    if (rc == 0) rc = (int)aclrtMalloc(&dout, bref.size() + 8192, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMemcpy(dx, bx.size(), bx.data(), bx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dy, by.size(), by.data(), by.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpx, bpx.size(), bpx.data(), bpx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpy, bpy.size(), bpy.data(), bpy.size(), ACL_MEMCPY_HOST_TO_DEVICE);

    long np = (long)bpx.size() / 8;
    long nq = (long)bpy.size() / 8;
    int64_t xd[2] = {n, D}, xs[2] = {D, 1};
    int64_t yd[2] = {m, D}, ys[2] = {D, 1};
    int64_t pd[1] = {np}, ps[1] = {1};
    int64_t qd[1] = {nq}, qs[1] = {1};
    int64_t od[1] = {2 * m * K}, os[1] = {1};
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    if (rc == 0) {
        tx  = aclCreateTensor(xd, 2, adt, xs, 0, ACL_FORMAT_ND, xd, 2, dx);
        ty  = aclCreateTensor(yd, 2, adt, ys, 0, ACL_FORMAT_ND, yd, 2, dy);
        tpx = aclCreateTensor(pd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pd, 1, dpx);
        tpy = aclCreateTensor(qd, 1, ACL_INT64, qs, 0, ACL_FORMAT_ND, qd, 1, dpy);
        to  = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, dout);
        if (!tx || !ty || !tpx || !tpy || !to) rc = -1;
    }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, ign, to, &wsSize, &exec);
    void* ws = nullptr;
    if (rc == 0 && wsSize > 0) rc = (int)aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclSetAclOpExecutorRepeatable(exec);
    printf("ws_bytes=%llu nb_x=%ld nb_y=%ld\n", (unsigned long long)wsSize, np - 1, nq - 1);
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
            (void)0;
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
    // ===== [devlab1] 读回每核决策槽 =====
    if (call_rc == 0) {
        std::vector<char> dbgbuf(8192);
        if (aclrtMemcpy(dbgbuf.data(), dbgbuf.size(), (char*)dout + bref.size(), dbgbuf.size(),
                        ACL_MEMCPY_DEVICE_TO_HOST) == 0) {
            const int32_t* d = (const int32_t*)dbgbuf.data();
            long ncore = 0, sum_nq = 0, nok = 0, nhit = 0, nst[12] = {0};
            int32_t bn_d = d[6];
            if (bn_d < 1 || bn_d > 1024) bn_d = 0;
            for (int c = 0; c < (int)bn_d; ++c) {
                int32_t st = d[c * 8 + 0];
                if (st < 0 || st > 11) st = 0;
                ++ncore;
                nst[st]++;
                if (st != 0) {                  // 0 = 走到厚路径，nq 槽未写
                    sum_nq += d[c * 8 + 1];
                    if (d[c * 8 + 4] == 1) ++nok;
                    if (d[c * 8 + 5] == 1) ++nhit;
                }
            }
            printf("DBGSUM bn=%d cores=%ld sumnq=%ld okEnt=%ld hit=%ld", (int)bn_d, ncore, sum_nq, nok, nhit);
            for (int s = 0; s < 12; ++s) if (nst[s]) printf(" st%d=%ld", s, nst[s]);
            printf("\n");
            printf("DBGPERM");
            for (int c = 0; c < (int)ncore && c < 48; ++c)
                printf(" %d:%d/%d", c, d[c * 8 + 0], d[c * 8 + 1]);
            printf("\n");
        }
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
