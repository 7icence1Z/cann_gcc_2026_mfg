// driver_split.cpp -- 9-param (v511/v545 host md5 8C80F94C...) aclnn host/device split.
//
// 目的：把判题报的 time_us 拆成四段，**同一 rep 内配对**：
//   host   = aclnnRadiusGetWorkspaceSize 墙钟（纯 host：tiling + executor 构造）
//   launch = aclnnRadius 入队墙钟（纯 host；入队前 stream 已空）
//   sync   = aclrtSynchronizeStream 墙钟（含等设备）
//   dev    = 内核前后 device event 间隔（e0 在 aclnnRadius 之前、e1 之后入同一 stream）
//   total  = 一个 rep 从 GetWS 之前到 sync 返回之后的墙钟（判题口径的近似）
// 另加标定：ev floor（空事件对）、idle sync、GetWS 200 次微基准、20 次纯入队、30 内核批量 device。
//
// usage: driver_split m K n D r reps bindir fp32|fp16
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <vector>
#include <algorithm>
#include <dlfcn.h>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

static double now_us()
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e6 + (double)ts.tv_nsec / 1e3;
}

static double median(std::vector<double> v)
{
    if (v.empty()) return -1.0;
    std::sort(v.begin(), v.end());
    size_t n = v.size();
    return (n & 1) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

static std::vector<char> slurp(const char *p)
{
    FILE *f = fopen(p, "rb");
    if (!f) { fprintf(stderr, "MISSING %s\n", p); exit(9); }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    std::vector<char> v(n);
    if (fread(v.data(), 1, n, f) != (size_t)n) exit(9);
    fclose(f);
    return v;
}

int main(int argc, char **argv)
{
    if (argc < 9) {
        printf("usage: driver_split m K n D r reps bindir fp32|fp16\n");
        return 2;
    }
    long m = atol(argv[1]), K = atol(argv[2]), n = atol(argv[3]), D = atol(argv[4]);
    double r = atof(argv[5]);
    int reps = atoi(argv[6]);
    const char *bindir = argv[7];
    bool h16 = (strcmp(argv[8], "fp16") == 0);
    aclDataType adt = h16 ? ACL_FLOAT16 : ACL_FLOAT;

    Dl_info di;
    const char *solib = "?";
    if (dladdr((void *)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=%s MD5=%s\n", getenv("VAR_NAME") ? getenv("VAR_NAME") : "?",
           getenv("VAR_MD5") ? getenv("VAR_MD5") : "?");
    printf("LIB aclnnRadius from %s\n", solib);
    printf("SHAPE m=%ld K=%ld n=%ld D=%ld r=%g reps=%d dtype=%s\n",
           m, K, n, D, r, reps, argv[8]);

    char p[512];
    std::vector<char> bx, by, bpx, bpy, bref;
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

    aclrtEvent e0 = nullptr, e1 = nullptr;
    if (rc == 0) { aclrtCreateEvent(&e0); aclrtCreateEvent(&e1); }

    // ---------- 冷启动：本进程第一次 GetWS + 第一次 launch/sync ----------
    uint64_t wsSize = 0;
    aclOpExecutor *exec = nullptr;
    double c0 = now_us();
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, false, to, &wsSize, &exec);
    double c1 = now_us();
    if (rc == 0) rc = (int)aclSetAclOpExecutorRepeatable(exec);
    aclrtRecordEvent(e0, stream);
    double c2 = now_us();
    if (rc == 0) rc = (int)aclnnRadius(nullptr, wsSize, exec, stream);   // wsSize==0 => nullptr 合法
    double c3 = now_us();
    aclrtRecordEvent(e1, stream);
    double c4 = now_us();
    if (rc == 0) rc = (int)aclrtSynchronizeStream(stream);
    double c5 = now_us();
    float cms = 0.f;
    if (rc == 0) aclrtEventElapsedTime(&cms, e0, e1);
    printf("COLD host=%.3f launch=%.3f sync=%.3f dev=%.3f total=%.3f ws=%llu\n",
           c1 - c0, c3 - c2, c5 - c4, (double)cms * 1000.0, c5 - c0,
           (unsigned long long)wsSize);

    // ---------- 预热 ----------
    int call_rc = rc;
    if (rc == 0) {
        for (int i = 0; i < 5; ++i) call_rc = (int)aclnnRadius(nullptr, wsSize, exec, stream);
        if (call_rc == 0) call_rc = (int)aclrtSynchronizeStream(stream);
    }

    // ---------- 配对计时 ----------
    std::vector<double> vh, vl, vs, vd, vt, vnet;
    if (call_rc == 0) {
        for (int i = 0; i < reps; ++i) {
            double t0 = now_us();
            uint64_t w2 = 0;
            aclOpExecutor *e2 = nullptr;
            int r1 = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, false, to, &w2, &e2);
            double t1 = now_us();
            aclrtRecordEvent(e0, stream);
            double t2 = now_us();
            int r2 = (int)aclnnRadius(nullptr, wsSize, exec, stream);
            double t3 = now_us();
            aclrtRecordEvent(e1, stream);
            double t4 = now_us();
            int r3 = (int)aclrtSynchronizeStream(stream);
            double t5 = now_us();
            float ms = 0.f;
            int r4 = (int)aclrtEventElapsedTime(&ms, e0, e1);
            if (r1 || r2 || r3 || r4) { printf("ERR rep=%d r=%d/%d/%d/%d\n", i, r1, r2, r3, r4); break; }
            (void)e2;   // 不销毁：进程短命，避免依赖 aclDestroyAclOpExecutor 的声明
            vh.push_back(t1 - t0);
            vl.push_back(t3 - t2);
            vs.push_back(t5 - t4);
            vd.push_back((double)ms * 1000.0);
            vt.push_back(t5 - t0);
            vnet.push_back((t5 - t0) - (double)ms * 1000.0);
            printf("SPLIT rep=%d host=%.3f launch=%.3f sync=%.3f dev=%.3f total=%.3f net=%.3f\n",
                   i, t1 - t0, t3 - t2, t5 - t4, (double)ms * 1000.0, t5 - t0,
                   (t5 - t0) - (double)ms * 1000.0);
        }
    }

    // ---------- 校验 ----------
    int bad = -1, ncmp = 0;
    if (call_rc == 0) {
        aclrtSynchronizeStream(stream);
        std::vector<char> got(bref.size());
        int mr = (int)aclrtMemcpy(got.data(), bref.size(), dout, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr == 0) {
            const int64_t *g = (const int64_t *)got.data();
            const int64_t *e = (const int64_t *)bref.data();
            ncmp = (int)(bref.size() / 8); bad = 0;
            for (int i = 0; i < ncmp; ++i) if (g[i] != e[i]) {
                if (bad < 5) printf("MM i=%d slot=%d got=%lld want=%lld\n",
                                    i, i % (int)K, (long long)g[i], (long long)e[i]);
                ++bad;
            }
            const char *ob = getenv("OUTBIN");
            if (ob) { FILE *f = fopen(ob, "wb"); if (f) { fwrite(got.data(), 1, got.size(), f); fclose(f); } }
        } else call_rc = mr;
    }

    // ---------- 标定（放在计时之后，避免污染 EB 窗口） ----------
    std::vector<double> v_evfloor, v_idlesync, v_enq;
    double ws200 = -1.0;
    if (call_rc == 0) {
        for (int i = 0; i < 30; ++i) {
            aclrtRecordEvent(e0, stream); aclrtRecordEvent(e1, stream);
            aclrtSynchronizeStream(stream);
            float ms = 0.f; aclrtEventElapsedTime(&ms, e0, e1);
            v_evfloor.push_back((double)ms * 1000.0);
        }
        for (int i = 0; i < 30; ++i) {
            double a = now_us(); aclrtSynchronizeStream(stream); v_idlesync.push_back(now_us() - a);
        }
        for (int i = 0; i < 20; ++i) {
            double a = now_us(); aclnnRadius(nullptr, wsSize, exec, stream); v_enq.push_back(now_us() - a);
        }
        aclrtSynchronizeStream(stream);
        {
            const int TN = 200;
            double a = now_us();
            for (int z = 0; z < TN; ++z) {
                uint64_t w2 = 0; aclOpExecutor *e2 = nullptr;
                (void)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, false, to, &w2, &e2);
                (void)e2;
            }
            ws200 = (now_us() - a) / (double)TN;
        }
        // 30 个内核一个事件窗：e1-e0 覆盖 30 次执行 => 摊薄 event 固定开销
        {
            const int BN = 30;
            aclrtRecordEvent(e0, stream);
            for (int i = 0; i < BN; ++i) aclnnRadius(nullptr, wsSize, exec, stream);
            aclrtRecordEvent(e1, stream);
            aclrtSynchronizeStream(stream);
            float ms = 0.f; aclrtEventElapsedTime(&ms, e0, e1);
            printf("DEV_BATCH n=%d per_us=%.3f\n", BN, (double)ms * 1000.0 / BN);
        }
    }

    printf("RUN rc=%d verify=%s mismatches=%d/%d\n", call_rc,
           (call_rc == 0 ? (bad == 0 ? "PASS" : "FAIL") : "SKIP"), bad, ncmp);
    if (call_rc != 0) {
        const char *msg = aclGetRecentErrMsg();
        if (msg && msg[0]) printf("MSG: %.400s\n", msg);
    }
    if (!vt.empty()) {
        printf("MED host=%.3f launch=%.3f sync=%.3f dev=%.3f net=%.3f total=%.3f n=%d\n",
               median(vh), median(vl), median(vs), median(vd), median(vnet), median(vt), (int)vt.size());
        printf("SUM host+launch+sync=%.3f  total=%.3f  dev/total=%.1f%%\n",
               median(vh) + median(vl) + median(vs), median(vt),
               100.0 * median(vd) / (median(vt) > 0 ? median(vt) : 1));
    }
    printf("CAL evfloor=%.3f idlesync=%.3f enqonly=%.3f ws200=%.3f\n",
           median(v_evfloor), median(v_idlesync), median(v_enq), ws200);

    if (e0) aclrtDestroyEvent(e0);
    if (e1) aclrtDestroyEvent(e1);
    if (to) aclDestroyTensor(to);
    if (tpy) aclDestroyTensor(tpy);
    if (tpx) aclDestroyTensor(tpx);
    if (ty) aclDestroyTensor(ty);
    if (tx) aclDestroyTensor(tx);
    if (dx) aclrtFree(dx); if (dy) aclrtFree(dy);
    if (dpx) aclrtFree(dpx); if (dpy) aclrtFree(dpy); if (dout) aclrtFree(dout);
    if (stream) aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return (call_rc == 0 && bad == 0) ? 0 : 1;
}
