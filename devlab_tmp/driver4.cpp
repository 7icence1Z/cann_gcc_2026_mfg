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

// driver4 = driver3 + per-row diagnostics + optional sentinel prefill of the output.
int main(int argc, char** argv)
{
    if (argc < 9) { printf("usage: driver4 m K n D r reps bindir fp32|fp16 [ignSame] [sentinel]\n"); return 2; }
    long m = atol(argv[1]), K = atol(argv[2]), n = atol(argv[3]), D = atol(argv[4]);
    double r = atof(argv[5]);
    int reps = atoi(argv[6]);
    const char* bindir = argv[7];
    bool h16 = (strcmp(argv[8], "fp16") == 0);
    bool ign = (argc > 9) && (atoi(argv[9]) != 0);
    bool sent = (argc > 10) && (atoi(argv[10]) != 0);
    aclDataType adt = h16 ? ACL_FLOAT16 : ACL_FLOAT;

    Dl_info di;
    const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=driver4\nLIB aclnnRadius from %s\n", solib);
    printf("shape m=%ld K=%ld n=%ld D=%ld r=%g reps=%d dtype=%s ign=%d sent=%d\n",
           m, K, n, D, r, reps, argv[8], (int)ign, (int)sent);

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
    if (call_rc == 0 && sent) {
        int mr = (int)aclrtMemset(dout, bref.size(), 0x5A, bref.size());
        printf("SENTINEL memset rc=%d\n", mr);
        if (mr == 0) call_rc = (int)aclnnRadius(ws, wsSize, exec, stream);
        if (call_rc == 0) call_rc = (int)aclrtSynchronizeStream(stream);
    }
    int bad = -1, ncmp = 0;
    if (call_rc == 0) {
        std::vector<char> got(bref.size());
        int mr = (int)aclrtMemcpy(got.data(), bref.size(), dout, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr == 0) {
            const int64_t* g = (const int64_t*)got.data();
            const int64_t* e = (const int64_t*)bref.data();
            ncmp = (int)(bref.size() / 8); bad = 0;
            const int64_t SENT = 0x5A5A5A5A5A5A5A5ALL;
            long nsent = 0, rowsbad = 0, kLo = (K < 1 ? 1 : K);
            long kindId = 0, kindZero = 0, kindNeg = 0, kindOth = 0, kindSent = 0;
            long printed = 0;
            // plane 0 = row ids, plane 1 = point ids
            for (long qi = 0; qi < m; ++qi) {
                long base = qi * kLo;               // row-id plane
                long base1 = (m + qi) * kLo;        // point-id plane
                long kg = 0, kr = 0, rb = 0, fb = -1;
                long gv = 0, wv = 0;
                for (long s = 0; s < kLo; ++s) {
                    long gi = g[base + s], ei = e[base + s];
                    long gj = g[base1 + s], ej = e[base1 + s];
                    if (gi != -1) ++kg;
                    if (ei != -1) ++kr;
                    if (gi == SENT) ++nsent;
                    if (gj == SENT) ++nsent;
                    if (gi != ei || gj != ej) {
                        if (fb < 0) { fb = s; gv = gi; wv = ei; }
                        ++rb;
                    }
                }
                if (rb) {
                    ++rowsbad; bad += (int)rb;
                    if (gv == qi) ++kindId;
                    else if (gv == 0) ++kindZero;
                    else if (gv == -1) ++kindNeg;
                    else if (gv == SENT) ++kindSent;
                    else ++kindOth;
                    if (printed < 40) {
                        ++printed;
                        printf("ROW r=%ld kg=%ld kr=%ld nbad=%ld firstbad=%ld g=%ld w=%ld\n",
                               qi, kg, kr, rb, fb, gv, wv);
                    }
                }
            }
            int mi = 0;
            for (int i = 0; i < ncmp && mi < 10; ++i) if (g[i] != e[i]) {
                printf("MM i=%d slot=%d row=%d got=%lld want=%lld\n",
                       i, i % (int)(K), (i / (int)(K)) >= (int)m ? 1 : 0,
                       (long long)g[i], (long long)e[i]);
                ++mi;
            }
            // per-slot pid dump for the first rows: does the true hit set appear at all?
            for (long qi = 0; qi < m && qi < 12; ++qi) {
                long base = qi * kLo, base1 = (m + qi) * kLo;
                long ng = 0, nr = 0, same = 0, inter = 0;
                for (long s = 0; s < kLo; ++s) {
                    if (g[base + s] != -1) ++ng;
                    if (e[base + s] != -1) ++nr;
                }
                printf("P r=%ld ng=%ld nr=%ld | g:", qi, ng, nr);
                for (long s = 0; s < kLo && s < 20; ++s) printf(" %ld", (long)g[base1 + s]);
                printf(" | e:");
                for (long s = 0; s < kLo && s < 20; ++s) printf(" %ld", (long)e[base1 + s]);
                printf("\n");
                // order-preserving prefix match on the pid plane
                for (long s = 0; s < kLo; ++s) {
                    if (g[base1 + s] != -1 && g[base1 + s] == e[base1 + s]) ++same;
                }
                // intersection of the two pid sets
                for (long s = 0; s < kLo; ++s) {
                    if (g[base1 + s] == -1) continue;
                    for (long t = 0; t < kLo; ++t)
                        if (e[base1 + t] == g[base1 + s]) { ++inter; break; }
                }
                printf("Q r=%ld sameSlot=%ld inter=%ld\n", qi, same, inter);
                if (qi == 0) {
                    printf("D0p:");
                    for (long s = 20; s < kLo && s < 64; ++s) printf(" %ld", (long)g[base1 + s]);
                    printf("\nD0r:");
                    for (long s = 20; s < kLo && s < 64; ++s) printf(" %ld", (long)g[base + s]);
                    printf("\n");
                }
            }
            // geometric audit: are the kernel's reported points really within r of the true query?
            if (!h16 && D >= 2) {
                const float* X = (const float*)bx.data();
                const float* Y = (const float*)by.data();
                const long npt = (long)(bx.size() / (sizeof(float) * D));
                const long nqt = (long)(by.size() / (sizeof(float) * D));
                for (long qi = 0; qi < nqt && qi < 6; ++qi) {
                    const float qx = Y[qi * D + 0], qy = Y[qi * D + 1];
                    long ng = 0, inr = 0, nref = 0, refinr = 0;
                    double dmax = -1.0, d0 = -1.0;
                    for (long s = 0; s < kLo; ++s) {
                        long p1v = (long)g[(m + qi) * kLo + s];
                        if (p1v >= 0 && p1v < npt) {
                            ++ng;
                            double dx = (double)X[p1v * D + 0] - qx, dy = (double)X[p1v * D + 1] - qy;
                            double d = dx * dx + dy * dy;
                            if (s == 0) d0 = d;
                            if (d > dmax) dmax = d;
                            if (d <= (double)r * (double)r) ++inr;
                        }
                        long p2v = (long)e[(m + qi) * kLo + s];
                        if (p2v >= 0 && p2v < npt) {
                            ++nref;
                            double ex = (double)X[p2v * D + 0] - qx, ey = (double)X[p2v * D + 1] - qy;
                            if (ex * ex + ey * ey <= (double)r * (double)r) ++refinr;
                        }
                    }
                    printf("GEO r=%ld ng=%ld inR=%ld nr=%ld refR=%ld d0=%.6f dMax=%.6f r2=%.6f\n",
                           qi, ng, inr, nref, refinr, d0, dmax, (double)r * (double)r);
                }
            }
            printf("STAT rowsbad=%ld kinds id=%ld zero=%ld neg=%ld sent=%ld other=%ld sentinel_slots=%ld\n",
                   rowsbad, kindId, kindZero, kindNeg, kindSent, kindOth, nsent);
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
