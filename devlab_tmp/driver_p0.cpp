// driver_p0.cpp -- driver3 + optional non-64B-aligned output base + ptr H2D sanity.
// usage: driver_p0 m K n D r reps bindir fp32|fp16 [ignSame] [out_off_bytes]
// out_off_bytes shifts the out tensor base by that many bytes (multiple of 8) to
// exercise the kernel's absolute-cache-line partition slow path.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <cstdint>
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
    if (argc < 9) { printf("usage: driver_p0 m K n D r reps bindir fp32|fp16 [ignSame] [out_off]\n"); return 2; }
    long m = atol(argv[1]), K = atol(argv[2]), n = atol(argv[3]), D = atol(argv[4]);
    double r = atof(argv[5]);
    int reps = atoi(argv[6]);
    const char* bindir = argv[7];
    bool h16 = (strcmp(argv[8], "fp16") == 0);
    bool ign = (argc > 9) && (atoi(argv[9]) != 0);
    long out_off = (argc > 10) ? atol(argv[10]) : 0;
    aclDataType adt = h16 ? ACL_FLOAT16 : ACL_FLOAT;

    Dl_info di;
    const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=driver_p0\n");
    printf("LIB aclnnRadius from %s\n", solib);
    printf("shape m=%ld K=%ld n=%ld D=%ld r=%g reps=%d dtype=%s ign=%d out_off=%ld\n",
           m, K, n, D, r, reps, argv[8], (int)ign, out_off);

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
    size_t out_bytes = bref.size() + 8192u + (size_t)out_off;
    if (rc == 0) rc = (int)aclrtMalloc(&dout, out_bytes, ACL_MEM_MALLOC_HUGE_FIRST);
    char* outp = (char*)dout + out_off;
    if (rc == 0) rc = (int)aclrtMemcpy(dx, bx.size(), bx.data(), bx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dy, by.size(), by.data(), by.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpx, bpx.size(), bpx.data(), bpx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpy, bpy.size(), bpy.data(), bpy.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    printf("OUT_BASE_ALIGN=%d\n", (int)((uintptr_t)outp & 63));

    // H2D sanity: read ptr buffers back and compare with the source bytes.
    int ptr_ok = -1;
    if (rc == 0) {
        std::vector<char> gpx(bpx.size()), gpy(bpy.size());
        int a = (int)aclrtMemcpy(gpx.data(), gpx.size(), dpx, gpx.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        int b = (int)aclrtMemcpy(gpy.data(), gpy.size(), dpy, gpy.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        ptr_ok = (a == 0 && b == 0 && gpx == bpx && gpy == bpy) ? 1 : 0;
    }
    printf("PTR_H2D_CHECK=%d\n", ptr_ok);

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
        to  = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, outp);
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
        int mr = (int)aclrtMemcpy(got.data(), bref.size(), outp, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr == 0) {
            const int64_t* g = (const int64_t*)got.data();
            const int64_t* e = (const int64_t*)bref.data();
            ncmp = (int)(bref.size() / 8); bad = 0;
            for (int i = 0; i < ncmp; ++i) if (g[i] != e[i]) {
                if (bad < 10) printf("MM i=%d slot=%d got=%lld want=%lld\n",
                                     i, (int)(i % (int)K), (long long)g[i], (long long)e[i]);
                ++bad;
            }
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
