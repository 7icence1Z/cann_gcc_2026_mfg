// driver4 —— **同一进程、固定顺序**跑两个 radius 形状（本任务第 3 步的仪器）。
//
// 为什么需要它（`driver3` 做不到）：
//   第 3 步要回答「前一个 case 的核数会不会影响后一个 case」，所以两个形状必须在
//   **同一个进程、同一块 device、同一条 stream、按固定顺序（A 完成后再跑 B）** 里量。
//   每个形状在 `aclnnRadiusGetWorkspaceSize` 之前单独 `setenv("RADIUS_RDIM", ...)`
//   ⇒ 同一进程里两格可以用**不同**的 blockDim（host tiling 每次调用都重读环境变量）。
//
//   usage: driver4 <dirA> <rdimA> <dirB> <rdimB> <reps> [outA] [outB]
//     <dir>  = 夹具目录（meta.txt + x.bin y.bin ptrx.bin ptry.bin ref.bin，driver3 同款）
//     <rdim> = 该形状的 RADIUS_RDIM；0 ⇒ 不设环境变量（= 原规则 min(AIV 核数, m)）
//     reps   = 计时重复次数（每个形状先 5 次热身，不计时）
//
//   输出（每行都带 tag，便于脚本 grep）：
//     CASE tag=A ... SHAPE m=.. K=.. n=.. D=.. bx=.. by=.. r=.. dtype=..
//     TIMING tag=A rdim=.. n=.. median_us=.. min_us=.. mean_us=.. max_us=..
//     RUN tag=A rc=.. verify=.. mismatches=../..
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdlib>
#include <chrono>
#include <vector>
#include <algorithm>
#include <dlfcn.h>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

static std::vector<char> slurp(const char* p) {
    FILE* f = fopen(p, "rb");
    if (!f) {
        fprintf(stderr, "MISSING %s\n", p);
        exit(9);
    }
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    std::vector<char> v(n);
    if (fread(v.data(), 1, n, f) != (size_t)n) exit(9);
    fclose(f);
    return v;
}

struct Fx {
    long m = 0, K = 0, n = 0, D = 0, bx = 1, by = 1;
    double r = 0.0;
    bool h16 = false;
    aclDataType adt = ACL_FLOAT;
    std::vector<char> x, y, px, py, ref;
};

static int load_fx(const char* dir, Fx& f) {
    char p[512];
    snprintf(p, sizeof p, "%s/meta.txt", dir);
    std::vector<char> bmeta = slurp(p);
    bmeta.push_back(0);
    char dts[32] = {0};
    if (sscanf(bmeta.data(), "%ld %ld %ld %ld %ld %ld %lf %31s",
               &f.m, &f.K, &f.n, &f.D, &f.bx, &f.by, &f.r, dts) != 8) {
        printf("BAD meta %s\n", dir);
        return 2;
    }
    f.h16 = (strcmp(dts, "fp16") == 0);
    f.adt = f.h16 ? ACL_FLOAT16 : ACL_FLOAT;
    snprintf(p, sizeof p, "%s/x.bin", dir);    f.x = slurp(p);
    snprintf(p, sizeof p, "%s/y.bin", dir);    f.y = slurp(p);
    snprintf(p, sizeof p, "%s/ptrx.bin", dir); f.px = slurp(p);
    snprintf(p, sizeof p, "%s/ptry.bin", dir); f.py = slurp(p);
    snprintf(p, sizeof p, "%s/ref.bin", dir);  f.ref = slurp(p);
    return 0;
}

// 跑一个形状：先按 rdim 设好环境变量，再建 executor（⇒ host tiling 读到的就是 rdim），
// 热身 5 次后计时 reps 次（device event，逐次读数）。
static int run_one(const char* dir, const char* tag, int rdim, int reps, const char* outbin,
                   aclrtStream stream) {
    Fx f;
    if (load_fx(dir, f) != 0) return 2;
    if (rdim > 0) {
        char buf[32];
        snprintf(buf, sizeof buf, "%d", rdim);
        setenv("RADIUS_RDIM", buf, 1);
    } else {
        unsetenv("RADIUS_RDIM");
    }
    printf("CASE tag=%s rdim=%d dir=%s SHAPE m=%ld K=%ld n=%ld D=%ld bx=%ld by=%ld r=%g dtype=%s\n",
           tag, rdim, dir, f.m, f.K, f.n, f.D, f.bx, f.by, f.r, f.h16 ? "fp16" : "fp32");
    fflush(stdout);

    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr;
    int rc = (int)aclrtMalloc(&dx, f.x.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dy, f.y.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpx, f.px.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpy, f.py.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dout, f.ref.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMemcpy(dx, f.x.size(), f.x.data(), f.x.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dy, f.y.size(), f.y.data(), f.y.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpx, f.px.size(), f.px.data(), f.px.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpy, f.py.size(), f.py.data(), f.py.size(), ACL_MEMCPY_HOST_TO_DEVICE);

    int64_t xd[2] = {f.n, f.D}, xs[2] = {f.D, 1};
    int64_t yd[2] = {f.m, f.D}, ys[2] = {f.D, 1};
    int64_t pdx[1] = {(int64_t)(f.px.size() / 8)};
    int64_t pdy[1] = {(int64_t)(f.py.size() / 8)};
    int64_t ps[1] = {1};
    int64_t od[1] = {2 * f.m * f.K}, os[1] = {1};
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    if (rc == 0) {
        tx  = aclCreateTensor(xd, 2, f.adt, xs, 0, ACL_FORMAT_ND, xd, 2, dx);
        ty  = aclCreateTensor(yd, 2, f.adt, ys, 0, ACL_FORMAT_ND, yd, 2, dy);
        tpx = aclCreateTensor(pdx, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdx, 1, dpx);
        tpy = aclCreateTensor(pdy, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdy, 1, dpy);
        to  = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, dout);
        if (!tx || !ty || !tpx || !tpy || !to) rc = -1;
    }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, (float)f.r, f.K, false,
                                                       to, &wsSize, &exec);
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
        aclrtCreateEvent(&e0);
        aclrtCreateEvent(&e1);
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
        aclrtDestroyEvent(e0);
        aclrtDestroyEvent(e1);
    }
    int bad = -1, ncmp = 0;
    if (call_rc == 0) {
        std::vector<char> got(f.ref.size());
        int mr = (int)aclrtMemcpy(got.data(), f.ref.size(), dout, f.ref.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr == 0) {
            const int64_t* g = (const int64_t*)got.data();
            const int64_t* e = (const int64_t*)f.ref.data();
            ncmp = (int)(f.ref.size() / 8);
            bad = 0;
            for (int i = 0; i < ncmp; ++i) {
                if (g[i] != e[i]) {
                    if (bad < 10) printf("MM tag=%s i=%d row=%d slot=%d got=%lld want=%lld\n",
                                         tag, i, (i / (int)(f.m * f.K)), i % (int)f.K,
                                         (long long)g[i], (long long)e[i]);
                    ++bad;
                }
            }
            if (outbin) {
                FILE* fp = fopen(outbin, "wb");
                if (fp) { fwrite(got.data(), 1, got.size(), fp); fclose(fp); }
            }
        } else call_rc = mr;
    }
    printf("RUN tag=%s rc=%d verify=%s mismatches=%d/%d\n", tag, call_rc,
           (call_rc == 0 ? (bad == 0 ? "PASS" : "FAIL") : "SKIP"), bad, ncmp);
    if (call_rc != 0) {
        const char* msg = aclGetRecentErrMsg();
        if (msg && msg[0]) printf("MSG: %.400s\n", msg);
    }
    if (!ms_list.empty()) {
        std::sort(ms_list.begin(), ms_list.end());
        double sum = 0; for (float v : ms_list) sum += v;
        printf("TIMING tag=%s rdim=%d n=%d median_us=%.3f min_us=%.3f mean_us=%.3f max_us=%.3f\n",
               tag, rdim, (int)ms_list.size(), ms_list[ms_list.size()/2]*1000.0,
               ms_list[0]*1000.0, sum/ms_list.size()*1000.0, ms_list.back()*1000.0);
    }
    fflush(stdout);

    if (to) aclDestroyTensor(to);
    if (tpy) aclDestroyTensor(tpy);
    if (tpx) aclDestroyTensor(tpx);
    if (ty) aclDestroyTensor(ty);
    if (tx) aclDestroyTensor(tx);
    if (ws) aclrtFree(ws);
    if (dx) aclrtFree(dx); if (dy) aclrtFree(dy);
    if (dpx) aclrtFree(dpx); if (dpy) aclrtFree(dpy); if (dout) aclrtFree(dout);
    return call_rc;
}

int main(int argc, char** argv)
{
    if (argc < 6) {
        printf("usage: driver4 <dirA> <rdimA> <dirB> <rdimB> <reps> [outA] [outB]\n");
        return 2;
    }
    const char* dirA = argv[1];
    int rdimA = atoi(argv[2]);
    const char* dirB = argv[3];
    int rdimB = atoi(argv[4]);
    int reps = atoi(argv[5]);
    const char* outA = (argc > 6 && argv[6][0]) ? argv[6] : nullptr;
    const char* outB = (argc > 7 && argv[7][0]) ? argv[7] : nullptr;

    Dl_info di;
    const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=%s MD5=%s\n", getenv("VAR_NAME") ? getenv("VAR_NAME") : "?",
           getenv("VAR_MD5") ? getenv("VAR_MD5") : "?");
    printf("LIB aclnnRadius from %s\n", solib);
    printf("ORDER A(tag=A rdim=%d) then B(tag=B rdim=%d) reps=%d\n", rdimA, rdimB, reps);

    int rc = (int)aclInit(nullptr);
    if (rc == 0) rc = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (rc == 0) rc = (int)aclrtCreateStream(&stream);
    if (rc != 0) {
        printf("INIT FAIL rc=%d\n", rc);
        return 3;
    }
    int r1 = run_one(dirA, "A", rdimA, reps, outA, stream);
    int r2 = run_one(dirB, "B", rdimB, reps, outB, stream);
    printf("DONE rcA=%d rcB=%d\n", r1, r2);
    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return (r1 == 0 && r2 == 0) ? 0 : 1;
}
