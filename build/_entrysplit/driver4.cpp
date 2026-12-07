// driver4 — 9-param (no diag) `radius` real-machine driver, MULTI-FIXTURE + FOUR timing boundaries.
//   usage: driver4 <dir1[,dir2,...]> <reps> [rounds] [nh]
//   Every round re-allocates every fixture's device buffers (=> new addresses) and measures the
//   whole fixture list back to back, so the arms are INTERLEAVED (machine drift hits all arms).
//   Boundaries per fixture per round:
//     T_COLD  first-ever call of that executor, host wall + sync
//     T_HOT   per-call host wall + sync for calls 1..nh (#1 = cold), plus binned profile
//     T_EVT   device event pair around each call (kernel-only incl. dispatch)
//     T_WSYNC per-call host wall + explicit aclrtSynchronizeStream
//     T_ENQ   enqueue-only wall (no per-call sync) + drain + throughput (back-to-back floor)
//     T_READ  per-call sync + D2H of the whole output (end-to-end visible)
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <vector>
#include <string>
#include <algorithm>
#include <dlfcn.h>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

static std::vector<char> slurp(const std::string& p) {
    FILE* f = fopen(p.c_str(), "rb");
    if (!f) { fprintf(stderr, "MISSING %s\n", p.c_str()); exit(9); }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    std::vector<char> v(n);
    if (fread(v.data(), 1, n, f) != (size_t)n) exit(9);
    fclose(f);
    return v;
}
static double nowus() {
    using namespace std::chrono;
    return duration<double, std::micro>(steady_clock::now().time_since_epoch()).count();
}
static double med(std::vector<double> v) {
    if (v.empty()) return -1.0;
    std::sort(v.begin(), v.end());
    return v[v.size() / 2];
}
static double mn(std::vector<double> v) {
    if (v.empty()) return -1.0;
    return *std::min_element(v.begin(), v.end());
}

struct Bufs {
    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr, *ws = nullptr;
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    aclOpExecutor* exec = nullptr;
    uint64_t wssz = 0;
};

struct Fx {
    std::string dir, tag;
    long m = 0, K = 0, n = 0, D = 0, bx = 1, by = 1;
    double r = 0.0;
    bool h16 = false;
    aclDataType adt = ACL_FLOAT;
    std::vector<char> bxs, bys, bpx, bpy, bref, got;
    int64_t xd[2], xs[2], yd[2], ys[2], pdx[1], pdy[1], ps[1], od[1], os[1];
};

int main(int argc, char** argv)
{
    if (argc < 3) { printf("usage: driver4 <dir1[,dir2..]> <reps> [rounds] [nh]\n"); return 2; }
    int reps = atoi(argv[2]);
    int rounds = (argc > 3) ? atoi(argv[3]) : 2;
    int nh = (argc > 4) ? atoi(argv[4]) : 60;
    if (reps < 1) reps = 30;
    if (rounds < 1) rounds = 1;
    if (nh < 5) nh = 60;

    std::vector<Fx> fxs;
    {
        std::string all(argv[1]);
        size_t p0 = 0;
        while (p0 <= all.size()) {
            size_t c = all.find(',', p0);
            if (c == std::string::npos) c = all.size();
            std::string d = all.substr(p0, c - p0);
            if (!d.empty()) {
                Fx f;
                f.dir = d;
                size_t sl = d.find_last_of('/');
                f.tag = (sl == std::string::npos) ? d : d.substr(sl + 1);
                fxs.push_back(f);
            }
            if (c == all.size()) break;
            p0 = c + 1;
        }
    }
    if (fxs.empty()) { printf("no fixture\n"); return 2; }

    Dl_info di;
    const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=%s MD5=%s\n", getenv("VAR_NAME") ? getenv("VAR_NAME") : "?",
           getenv("VAR_MD5") ? getenv("VAR_MD5") : "?");
    printf("LIB aclnnRadius from %s\n", solib);
    printf("BATCH nfx=%d reps=%d rounds=%d nh=%d\n", (int)fxs.size(), reps, rounds, nh);

    for (size_t i = 0; i < fxs.size(); ++i) {
        Fx& f = fxs[i];
        std::vector<char> bm = slurp(f.dir + "/meta.txt");
        bm.push_back(0);
        char dts[32] = {0};
        if (sscanf(bm.data(), "%ld %ld %ld %ld %ld %ld %lf %31s", &f.m, &f.K, &f.n, &f.D,
                   &f.bx, &f.by, &f.r, dts) != 8) { printf("BAD meta %s\n", f.dir.c_str()); return 2; }
        f.h16 = (strcmp(dts, "fp16") == 0);
        f.adt = f.h16 ? ACL_FLOAT16 : ACL_FLOAT;
        f.bxs = slurp(f.dir + "/x.bin");
        f.bys = slurp(f.dir + "/y.bin");
        f.bpx = slurp(f.dir + "/ptrx.bin");
        f.bpy = slurp(f.dir + "/ptry.bin");
        f.bref = slurp(f.dir + "/ref.bin");
        f.got.assign(f.bref.size(), 0);
        f.xd[0] = f.n; f.xd[1] = f.D; f.xs[0] = f.D; f.xs[1] = 1;
        f.yd[0] = f.m; f.yd[1] = f.D; f.ys[0] = f.D; f.ys[1] = 1;
        f.pdx[0] = (int64_t)(f.bpx.size() / 8);
        f.pdy[0] = (int64_t)(f.bpy.size() / 8);
        f.ps[0] = 1;
        f.od[0] = 2 * f.m * f.K; f.os[0] = 1;
        printf("FX %s m=%ld K=%ld n=%ld D=%ld bx=%ld by=%ld r=%g dtype=%s x=%zu y=%zu out=%zu\n",
               f.tag.c_str(), f.m, f.K, f.n, f.D, f.bx, f.by, f.r, dts,
               f.bxs.size(), f.bys.size(), f.bref.size());
    }
    fflush(stdout);

    int rc = (int)aclInit(nullptr);
    if (rc == 0) rc = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (rc == 0) rc = (int)aclrtCreateStream(&stream);
    if (rc != 0) { printf("INIT rc=%d\n", rc); return 3; }

    auto mk = [&](Fx& f, Bufs& b) -> int {
        int r2 = 0;
        r2 = (int)aclrtMalloc(&b.dx, f.bxs.size(), ACL_MEM_MALLOC_HUGE_FIRST);
        if (r2 == 0) r2 = (int)aclrtMalloc(&b.dy, f.bys.size(), ACL_MEM_MALLOC_HUGE_FIRST);
        if (r2 == 0) r2 = (int)aclrtMalloc(&b.dpx, f.bpx.size(), ACL_MEM_MALLOC_HUGE_FIRST);
        if (r2 == 0) r2 = (int)aclrtMalloc(&b.dpy, f.bpy.size(), ACL_MEM_MALLOC_HUGE_FIRST);
        if (r2 == 0) r2 = (int)aclrtMalloc(&b.dout, f.bref.size(), ACL_MEM_MALLOC_HUGE_FIRST);
        if (r2 == 0) r2 = (int)aclrtMemcpy(b.dx, f.bxs.size(), f.bxs.data(), f.bxs.size(), ACL_MEMCPY_HOST_TO_DEVICE);
        if (r2 == 0) r2 = (int)aclrtMemcpy(b.dy, f.bys.size(), f.bys.data(), f.bys.size(), ACL_MEMCPY_HOST_TO_DEVICE);
        if (r2 == 0) r2 = (int)aclrtMemcpy(b.dpx, f.bpx.size(), f.bpx.data(), f.bpx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
        if (r2 == 0) r2 = (int)aclrtMemcpy(b.dpy, f.bpy.size(), f.bpy.data(), f.bpy.size(), ACL_MEMCPY_HOST_TO_DEVICE);
        if (r2 == 0) r2 = (int)aclrtMemset(b.dout, f.bref.size(), 0, f.bref.size());
        if (r2 != 0) return r2;
        b.tx  = aclCreateTensor(f.xd, 2, f.adt, f.xs, 0, ACL_FORMAT_ND, f.xd, 2, b.dx);
        b.ty  = aclCreateTensor(f.yd, 2, f.adt, f.ys, 0, ACL_FORMAT_ND, f.yd, 2, b.dy);
        b.tpx = aclCreateTensor(f.pdx, 1, ACL_INT64, f.ps, 0, ACL_FORMAT_ND, f.pdx, 1, b.dpx);
        b.tpy = aclCreateTensor(f.pdy, 1, ACL_INT64, f.ps, 0, ACL_FORMAT_ND, f.pdy, 1, b.dpy);
        b.to  = aclCreateTensor(f.od, 1, ACL_INT64, f.os, 0, ACL_FORMAT_ND, f.od, 1, b.dout);
        if (!b.tx || !b.ty || !b.tpx || !b.tpy || !b.to) return -1;
        r2 = (int)aclnnRadiusGetWorkspaceSize(b.tx, b.ty, b.tpx, b.tpy, f.r, f.K, false, b.to, &b.wssz, &b.exec);
        if (r2 != 0) return r2;
        if (b.wssz > 0) { r2 = (int)aclrtMalloc(&b.ws, b.wssz, ACL_MEM_MALLOC_HUGE_FIRST); if (r2 != 0) return r2; }
        return (int)aclSetAclOpExecutorRepeatable(b.exec);
    };

    auto verify = [&](Fx& f, Bufs& b) {
        int mr = (int)aclrtMemcpy(f.got.data(), f.got.size(), b.dout, f.got.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr != 0) { printf("VERIFY %s rc=%d\n", f.tag.c_str(), mr); return; }
        const int64_t* g = (const int64_t*)f.got.data();
        const int64_t* e = (const int64_t*)f.bref.data();
        int ncmp = (int)(f.bref.size() / 8), bad = 0;
        for (int i = 0; i < ncmp; ++i) if (g[i] != e[i]) ++bad;
        printf("VERIFY %s verify=%s mismatches=%d/%d\n", f.tag.c_str(), bad == 0 ? "PASS" : "FAIL", bad, ncmp);
    };

    auto measure = [&](Fx& f, Bufs& b) -> int {
        double t0, t1, t2;
        std::vector<double> hot;
        int hrc = 0;
        for (int i = 0; i < nh; ++i) {
            t0 = nowus();
            hrc = (int)aclnnRadius(b.ws, b.wssz, b.exec, stream);
            if (hrc == 0) hrc = (int)aclrtSynchronizeStream(stream);
            t1 = nowus();
            if (hrc != 0) break;
            hot.push_back(t1 - t0);
        }
        if (hrc != 0) { printf("MEAS %s FAILED rc=%d (hot)\n", f.tag.c_str(), hrc); return hrc; }
        printf("T_COLD %s us=%.3f\n", f.tag.c_str(), hot[0]);
        printf("T_HOT %s c1=%.3f c2=%.3f c5=%.3f c10=%.3f c30=%.3f c%03d=%.3f med=%.3f min=%.3f\n",
               f.tag.c_str(), hot[0], hot[1], hot[4], hot[9], hot[std::min(29, nh - 1)],
               nh, hot[nh - 1], med(hot), mn(hot));

        aclrtEvent e0 = nullptr, e1 = nullptr;
        aclrtCreateEvent(&e0); aclrtCreateEvent(&e1);
        std::vector<double> ev;
        for (int i = 0; i < reps; ++i) {
            aclrtRecordEvent(e0, stream);
            int rr = (int)aclnnRadius(b.ws, b.wssz, b.exec, stream);
            aclrtRecordEvent(e1, stream);
            if (rr != 0) { printf("MEAS %s FAILED rc=%d (evt)\n", f.tag.c_str(), rr); aclrtDestroyEvent(e0); aclrtDestroyEvent(e1); return rr; }
            aclrtSynchronizeEvent(e1);
            float ms = 0.f;
            aclrtEventElapsedTime(&ms, e0, e1);
            ev.push_back(ms * 1000.0);
        }
        aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
        printf("T_EVT %s med=%.3f min=%.3f max=%.3f\n", f.tag.c_str(), med(ev), mn(ev),
               *std::max_element(ev.begin(), ev.end()));

        std::vector<double> wv;
        for (int i = 0; i < reps; ++i) {
            t0 = nowus();
            int rr = (int)aclnnRadius(b.ws, b.wssz, b.exec, stream);
            if (rr == 0) rr = (int)aclrtSynchronizeStream(stream);
            t1 = nowus();
            if (rr != 0) return rr;
            wv.push_back(t1 - t0);
        }
        printf("T_WSYNC %s med=%.3f min=%.3f\n", f.tag.c_str(), med(wv), mn(wv));

        aclrtSynchronizeStream(stream);
        t0 = nowus();
        for (int i = 0; i < reps; ++i) {
            int rr = (int)aclnnRadius(b.ws, b.wssz, b.exec, stream);
            if (rr != 0) return rr;
        }
        t1 = nowus();
        aclrtSynchronizeStream(stream);
        t2 = nowus();
        printf("T_ENQ %s enq_us=%.3f drain_us=%.3f thr_us=%.3f\n", f.tag.c_str(),
               (t1 - t0) / reps, (t2 - t1) / reps, (t2 - t0) / reps);

        std::vector<double> rd;
        for (int i = 0; i < reps; ++i) {
            t0 = nowus();
            int rr = (int)aclnnRadius(b.ws, b.wssz, b.exec, stream);
            if (rr == 0) rr = (int)aclrtSynchronizeStream(stream);
            if (rr == 0) rr = (int)aclrtMemcpy(f.got.data(), f.got.size(), b.dout, f.got.size(), ACL_MEMCPY_DEVICE_TO_HOST);
            t1 = nowus();
            if (rr != 0) return rr;
            rd.push_back(t1 - t0);
        }
        printf("T_READ %s med=%.3f min=%.3f\n", f.tag.c_str(), med(rd), mn(rd));
        return 0;
    };

    for (int k = 0; k < rounds; ++k) {
        printf("ROUND %d\n", k + 1);
        fflush(stdout);
        for (size_t i = 0; i < fxs.size(); ++i) {
            Fx& f = fxs[i];
            Bufs b;
            int mr = mk(f, b);
            if (mr != 0) { printf("MKBUF %s FAILED rc=%d\n", f.tag.c_str(), mr); return 4; }
            printf("ADDR %s dx=%p dout=%p ws=%llu\n", f.tag.c_str(), b.dx, b.dout, (unsigned long long)b.wssz);
            int q = measure(f, b);
            verify(f, b);
            fflush(stdout);
            if (q != 0) return 5;
            if (b.to) aclDestroyTensor(b.to);
            if (b.ty) aclDestroyTensor(b.ty);
            if (b.tx) aclDestroyTensor(b.tx);
            if (b.tpx) aclDestroyTensor(b.tpx);
            if (b.tpy) aclDestroyTensor(b.tpy);
            if (b.ws) aclrtFree(b.ws);
            if (b.dx) aclrtFree(b.dx);
            if (b.dy) aclrtFree(b.dy);
            if (b.dpx) aclrtFree(b.dpx);
            if (b.dpy) aclrtFree(b.dpy);
            if (b.dout) aclrtFree(b.dout);
        }
    }
    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
