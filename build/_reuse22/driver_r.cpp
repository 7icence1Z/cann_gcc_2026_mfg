// driver_r.cpp —— 复用/缓存量化专用真机驱动（9 参 API，与 build/devlab/a2/driver2.cpp 同源）
//
// 目的（dot H2「复用/缓存」的判别实验）：同一二进制、同一 fixture、同一进程内，
//   ① 冷启第 1 次调用
//   ② 热调 2..1+reps 次（逐次读数）
//   ③ 换输入地址（新 GM 缓冲 + 新 executor）
//   ④ 换输出地址（同上）
//   ⑤ 回到旧地址（测 TLB/缓存保留）
//   ⑥ 换 shape（新 n + 新 fixture + 新 executor）
//   ⑦ 回到原 shape（测 tiling/编译缓存）
// 每次调用同时给三种口径：wall（含 host 发射 + 同步）、sync 段、device event 段。
//
// 用法：driver_r <mode> <m> <K> <n> <D> <r> <reps> <bindir> <fp32|fp16> [bx] [by] [n2] [bindir2]
//   [r2] [fx2]  : 相位 F 换 shape 用的 r（缺省 = r；两个 fixture 密度不同，必须各给各的 r）
//   mode = cold : 只做相位 A（冷启一次）—— 用来确认"新进程第一次调用"的可复现性
//   地址正确性证明：相位 C 的计时结束后，故意扰动 x2 再跑一次，输出必须变 ⇒ exec2 真的读 x2
//   （否则"换地址"是假实验：executor 可能还指着旧地址）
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

static double us_since(std::chrono::steady_clock::time_point a,
                       std::chrono::steady_clock::time_point b) {
    return std::chrono::duration<double, std::micro>(b - a).count();
}

struct Times {
    double wall_nosync, sync_only, wall_sync, dev;
    int rc;
};

static Times timed_call(void* ws, uint64_t wsSize, aclOpExecutor* exec, aclrtStream stream,
                        aclrtEvent e0, aclrtEvent e1) {
    Times t{0, 0, 0, 0, 0};
    aclrtRecordEvent(e0, stream);
    auto a = std::chrono::steady_clock::now();
    t.rc = (int)aclnnRadius(ws, wsSize, exec, stream);
    auto b = std::chrono::steady_clock::now();
    aclrtRecordEvent(e1, stream);
    aclrtSynchronizeStream(stream);
    auto c = std::chrono::steady_clock::now();
    aclrtSynchronizeEvent(e1);
    float ms = 0.f;
    aclrtEventElapsedTime(&ms, e0, e1);
    t.wall_nosync = us_since(a, b);
    t.sync_only   = us_since(b, c);
    t.wall_sync   = us_since(a, c);
    t.dev         = (double)ms * 1000.0;
    return t;
}

static void dev_fill(void* buf, size_t bytes, unsigned char pat) {
    std::vector<char> v(bytes, (char)pat);
    aclrtMemcpy(buf, bytes, v.data(), bytes, ACL_MEMCPY_HOST_TO_DEVICE);
}
static std::vector<char> dev_read(void* buf, size_t bytes) {
    std::vector<char> v(bytes);
    aclrtMemcpy(v.data(), bytes, buf, bytes, ACL_MEMCPY_DEVICE_TO_HOST);
    return v;
}
static int ndiff(const std::vector<char>& a, const std::vector<char>& b) {
    int d = 0;
    for (size_t i = 0; i < a.size() && i < b.size(); ++i) if (a[i] != b[i]) ++d;
    return d;
}

static void report(const char* phase, int k, const Times& t) {
    printf("PHASE %s k=%d rc=%d wall_nosync=%.3f sync_only=%.3f wall_sync=%.3f dev=%.3f\n",
           phase, k, t.rc, t.wall_nosync, t.sync_only, t.wall_sync, t.dev);
    fflush(stdout);
}

struct Args {
    long m, K, n, D, bx, by, n2;
    double r, r2;
    int reps;
    const char* bindir;
    const char* bindir2;
    bool h16;
};

static std::vector<int64_t> i64vec(const std::vector<char>& b) {
    std::vector<int64_t> v(b.size() / 8);
    if (!v.empty()) memcpy(v.data(), b.data(), v.size() * 8);
    return v;
}

// 一轮 phase：建 buf + tensor + executor，量 first + warm 若干，最后可验证
struct Cell {
    aclTensor *tx, *ty, *tpx, *tpy, *to;
    aclOpExecutor* exec;
    uint64_t wsSize;
    void* ws;
    aclTensor* txp;  // 扰动用的 x2 视图（只相位 C 用）
};

int main(int argc, char** argv)
{
    if (argc < 10) {
        printf("usage: driver_r <seq|cold> m K n D r reps bindir fp32|fp16 [bx] [by] [n2] [bindir2] [r2]\n");
        return 2;
    }
    bool seqmode = (strcmp(argv[1], "seq") == 0);
    Args A{};
    A.m = atol(argv[2]); A.K = atol(argv[3]); A.n = atol(argv[4]); A.D = atol(argv[5]);
    A.r = atof(argv[6]);  A.reps = atoi(argv[7]);
    A.bindir = argv[8];
    A.h16 = (strcmp(argv[9], "fp16") == 0);
    A.bx = (argc > 10) ? atol(argv[10]) : 1;
    A.by = (argc > 11) ? atol(argv[11]) : 1;
    A.n2 = (argc > 12) ? atol(argv[12]) : 0;
    A.bindir2 = (argc > 13) ? argv[13] : nullptr;
    A.r2 = (argc > 14) ? atof(argv[14]) : A.r;
    if (A.bx < 1) A.bx = 1;
    if (A.by < 1) A.by = 1;
    const size_t elem = A.h16 ? 2 : 4;
    aclDataType adt = A.h16 ? ACL_FLOAT16 : ACL_FLOAT;

    Dl_info di;
    const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=%s MD5=%s\n", getenv("VAR_NAME") ? getenv("VAR_NAME") : "?",
           getenv("VAR_MD5") ? getenv("VAR_MD5") : "?");
    printf("LIB aclnnRadius from %s\n", solib);
    printf("shape m=%ld K=%ld n=%ld D=%ld r=%g r2=%g reps=%d dtype=%s bx=%ld by=%ld n2=%ld\n",
           A.m, A.K, A.n, A.D, A.r, A.r2, A.reps, argv[9], A.bx, A.by, A.n2);

    char p[512];
    snprintf(p, sizeof p, "%s/x.bin", A.bindir);    std::vector<char> bx = slurp(p);
    snprintf(p, sizeof p, "%s/y.bin", A.bindir);    std::vector<char> by = slurp(p);
    snprintf(p, sizeof p, "%s/ptrx.bin", A.bindir); std::vector<char> bpx = slurp(p);
    snprintf(p, sizeof p, "%s/ptry.bin", A.bindir); std::vector<char> bpy = slurp(p);
    snprintf(p, sizeof p, "%s/ref.bin", A.bindir);  std::vector<char> bref = slurp(p);
    std::vector<char> bx2, bpx2, bref2;
    if (A.n2 > 0 && A.bindir2) {
        snprintf(p, sizeof p, "%s/x.bin", A.bindir2);    bx2 = slurp(p);
        snprintf(p, sizeof p, "%s/ptrx.bin", A.bindir2); bpx2 = slurp(p);
        snprintf(p, sizeof p, "%s/ref.bin", A.bindir2);  bref2 = slurp(p);
    }

    int rc = (int)aclInit(nullptr);
    if (rc == 0) rc = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (rc == 0) rc = (int)aclrtCreateStream(&stream);
    aclrtEvent e0 = nullptr, e1 = nullptr;
    if (rc == 0) rc = (int)aclrtCreateEvent(&e0);
    if (rc == 0) rc = (int)aclrtCreateEvent(&e1);

    // ---- 地址组 1（相位 A/B） ----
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
    printf("DEV x1=%p y=%p px=%p py=%p out1=%p sizes x=%zu y=%zu ref=%zu\n",
           dx, dy, dpx, dpy, dout, bx.size(), by.size(), bref.size());

    int64_t xd[2] = {A.n, A.D}, xs[2] = {A.D, 1};
    int64_t yd[2] = {A.m, A.D}, ys[2] = {A.D, 1};
    int64_t pd[1] = {A.bx + 1}, ps[1] = {1};
    int64_t qd[1] = {A.by + 1};
    int64_t od[1] = {2 * A.m * A.K}, os[1] = {1};
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    if (rc == 0) {
        tx  = aclCreateTensor(xd, 2, adt, xs, 0, ACL_FORMAT_ND, xd, 2, dx);
        ty  = aclCreateTensor(yd, 2, adt, ys, 0, ACL_FORMAT_ND, yd, 2, dy);
        tpx = aclCreateTensor(pd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pd, 1, dpx);
        tpy = aclCreateTensor(qd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, qd, 1, dpy);
        to  = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, dout);
        if (!tx || !ty || !tpx || !tpy || !to) rc = -1;
    }
    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, A.r, A.K, false, to, &wsSize, &exec);
    void* ws = nullptr;
    if (rc == 0 && wsSize > 0) rc = (int)aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclSetAclOpExecutorRepeatable(exec);
    printf("WS size=%llu (0 == 无 GM workspace)\n", (unsigned long long)wsSize);
    if (rc != 0) { printf("INIT rc=%d\n", rc); return 1; }

    // 验证工具：把 dev 缓冲拉回来跟 ref 比
    auto verify = [&](void* dev, const std::vector<char>& ref, const char* tag) {
        std::vector<char> got(ref.size());
        int mr = (int)aclrtMemcpy(got.data(), ref.size(), dev, ref.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr != 0) { printf("VERIFY %s memcpy_rc=%d\n", tag, mr); return -1; }
        int bad = 0;
        for (size_t i = 0; i < ref.size(); ++i) if (got[i] != ref[i]) ++bad;
        printf("VERIFY %s mismatches=%d/%zu\n", tag, bad, ref.size());
        return bad;
    };

    // ---- 相位 A：冷启第 1 次 ----
    Times tA = timed_call(ws, wsSize, exec, stream, e0, e1);
    report("A_cold_x1_o1", 1, tA);
    if (tA.rc != 0) { printf("PHASE_A_FAIL rc=%d\n", tA.rc); return 1; }
    verify(dout, bref, "A_out1");
    if (!seqmode) { printf("DONE cold\n"); return 0; }

    // ---- 相位 B：热调 ----
    std::vector<double> warm, warm_dev;
    for (int k = 2; k <= 1 + A.reps; ++k) {
        Times t = timed_call(ws, wsSize, exec, stream, e0, e1);
        report("B_warm_x1_o1", k, t);
        if (t.rc != 0) { printf("PHASE_B_FAIL k=%d rc=%d\n", k, t.rc); return 1; }
        warm.push_back(t.wall_sync);
        warm_dev.push_back(t.dev);
    }
    verify(dout, bref, "B_out1");
    // ---- 证明 1：原地把 x1 改成 0x7f（= 巨大坐标），不换 executor ⇒ 输出必须变
    //      （变 ⇒ executor 每次读的是该地址的当前内容，不存在"host 侧把 x 复制走"的假热态）
    {
        std::vector<char> prev = dev_read(dout, bref.size());
        dev_fill(dx, bx.size(), 0x7f);
        Times t = timed_call(ws, wsSize, exec, stream, e0, e1);
        report("P1_fill_x1", 0, t);
        printf("ADDRPROOF1 x1 filled in place => out1 diff=%d/%zu (must > 0)\n",
               ndiff(dev_read(dout, bref.size()), prev), prev.size());
        aclrtMemcpy(dx, bx.size(), bx.data(), bx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
        Times t2 = timed_call(ws, wsSize, exec, stream, e0, e1);
        report("P1_restore", 0, t2);
        printf("ADDRPROOF1 x1 restored => out1 diff=%d (must == 0)\n",
               ndiff(dev_read(dout, bref.size()), prev));
    }
    for (int idx : {1, 9, 49}) {
        if ((int)warm.size() > idx) {
            printf("WARMPICK call=%d wall_sync=%.3f dev=%.3f\n", idx + 2, warm[idx], warm_dev[idx]);
        }
    }
    {
        std::vector<double> s = warm;
        std::sort(s.begin(), s.end());
        double sum = 0; for (double v : s) sum += v;
        printf("WARMSUM n=%zu wall_median=%.3f wall_min=%.3f wall_mean=%.3f wall_sum=%.3f\n",
               s.size(), s[s.size()/2], s[0], sum / s.size(), sum);
        std::sort(warm_dev.begin(), warm_dev.end());
        printf("WARMSUM_DEV n=%zu dev_median=%.3f dev_min=%.3f\n",
               warm_dev.size(), warm_dev[warm_dev.size()/2], warm_dev[0]);
    }

    // ---- 相位 C：换输入地址（新 x 缓冲 + 新 executor；输出仍是 out1） ----
    void* dx2 = nullptr;
    if (rc == 0) rc = (int)aclrtMalloc(&dx2, bx.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMemcpy(dx2, bx.size(), bx.data(), bx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    aclTensor* tx2 = nullptr;
    if (rc == 0) tx2 = aclCreateTensor(xd, 2, adt, xs, 0, ACL_FORMAT_ND, xd, 2, dx2);
    aclOpExecutor* exec2 = nullptr;
    uint64_t wsSize2 = 0;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx2, ty, tpx, tpy, A.r, A.K, false, to, &wsSize2, &exec2);
    if (rc == 0) rc = (int)aclSetAclOpExecutorRepeatable(exec2);
    printf("DEV x2=%p (dx1=%p) ws2=%llu\n", dx2, dx, (unsigned long long)wsSize2);
    if (rc != 0) { printf("C_SETUP rc=%d\n", rc); return 1; }
    for (int k = 1; k <= 4; ++k) {
        Times t = timed_call(ws, wsSize, exec2, stream, e0, e1);
        report("C_newin_x2_o1", k, t);
        if (t.rc != 0) { printf("PHASE_C_FAIL k=%d rc=%d\n", k, t.rc); return 1; }
    }
    verify(dout, bref, "C_out1");
    // ---- 证明 2：原地把 x2（exec2 的输入）改花 ⇒ 输出必须变 ⇒ 相位 C 真的连到了新地址
    {
        std::vector<char> prev = dev_read(dout, bref.size());
        dev_fill(dx2, bx.size(), 0x7f);
        Times tp = timed_call(ws, wsSize, exec2, stream, e0, e1);
        report("P2_fill_x2", 0, tp);
        printf("ADDRPROOF2 x2 filled in place => out1 diff=%d/%zu (must > 0)\n",
               ndiff(dev_read(dout, bref.size()), prev), prev.size());
        aclrtMemcpy(dx2, bx.size(), bx.data(), bx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
        Times tr = timed_call(ws, wsSize, exec2, stream, e0, e1);
        report("P2_restore_x2", 0, tr);
        printf("ADDRPROOF2 x2 restored => out1 diff=%d (must == 0)\n",
               ndiff(dev_read(dout, bref.size()), prev));
    }
    // 复原 out1（用 exec2 + 原 x2）以便后续相位可验证
    {
        Times t = timed_call(ws, wsSize, exec2, stream, e0, e1);
        report("C_restore", 0, t);
        verify(dout, bref, "C_restored_out1");
    }

    // ---- 相位 D：换输出地址（x2 保持，输出换成 out2） ----
    void* dout2 = nullptr;
    if (rc == 0) rc = (int)aclrtMalloc(&dout2, bref.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    aclTensor* to2 = nullptr;
    if (rc == 0) to2 = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, dout2);
    aclOpExecutor* exec3 = nullptr;
    uint64_t wsSize3 = 0;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx2, ty, tpx, tpy, A.r, A.K, false, to2, &wsSize3, &exec3);
    if (rc == 0) rc = (int)aclSetAclOpExecutorRepeatable(exec3);
    printf("DEV out2=%p (out1=%p)\n", dout2, dout);
    if (rc != 0) { printf("D_SETUP rc=%d\n", rc); return 1; }
    for (int k = 1; k <= 4; ++k) {
        Times t = timed_call(ws, wsSize, exec3, stream, e0, e1);
        report("D_newout_x2_o2", k, t);
        if (t.rc != 0) { printf("PHASE_D_FAIL k=%d rc=%d\n", k, t.rc); return 1; }
    }
    verify(dout2, bref, "D_out2");
    // ---- 证明 3：把 out2 先填花，再跑 exec3 ⇒ out2 必须被写回 ref ⇒ 新输出地址真的生效
    {
        dev_fill(dout2, bref.size(), 0x7f);
        Times t = timed_call(ws, wsSize, exec3, stream, e0, e1);
        report("P3_fill_out2", 0, t);
        verify(dout2, bref, "ADDRPROOF3_out2_rewritten");
    }
    verify(dout, bref, "D_out1_untouched");

    // ---- 相位 E：回到地址组 1（x1 + out1，exec1） —— 测保留 ----
    printf("DEV spacer gap: x1=%p x2=%p out1=%p out2=%p\n", dx, dx2, dout, dout2);
    for (int k = 1; k <= 4; ++k) {
        Times t = timed_call(ws, wsSize, exec, stream, e0, e1);
        report("E_revisit_x1_o1", k, t);
        if (t.rc != 0) { printf("PHASE_E_FAIL k=%d rc=%d\n", k, t.rc); return 1; }
    }
    verify(dout, bref, "E_out1");

    // ---- 相位 F：换 shape（n2 + 新 fixture + 新 executor） ----
    if (A.n2 > 0 && A.bindir2) {
        int64_t xd2[2] = {A.n2, A.D};
        void *dx3 = nullptr, *dpx3 = nullptr, *dout3 = nullptr;
        if (rc == 0) rc = (int)aclrtMalloc(&dx3, bx2.size(), ACL_MEM_MALLOC_HUGE_FIRST);
        if (rc == 0) rc = (int)aclrtMalloc(&dpx3, bpx2.size(), ACL_MEM_MALLOC_HUGE_FIRST);
        if (rc == 0) rc = (int)aclrtMalloc(&dout3, bref2.size(), ACL_MEM_MALLOC_HUGE_FIRST);
        if (rc == 0) rc = (int)aclrtMemcpy(dx3, bx2.size(), bx2.data(), bx2.size(), ACL_MEMCPY_HOST_TO_DEVICE);
        if (rc == 0) rc = (int)aclrtMemcpy(dpx3, bpx2.size(), bpx2.data(), bpx2.size(), ACL_MEMCPY_HOST_TO_DEVICE);
        int64_t pd2[1] = {A.bx + 1}, od2[1] = {2 * A.m * A.K};
        aclTensor *tx3 = nullptr, *tpx3 = nullptr, *to3 = nullptr;
        if (rc == 0) {
            tx3  = aclCreateTensor(xd2, 2, adt, xs, 0, ACL_FORMAT_ND, xd2, 2, dx3);
            tpx3 = aclCreateTensor(pd2, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pd2, 1, dpx3);
            to3  = aclCreateTensor(od2, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od2, 1, dout3);
            if (!tx3 || !tpx3 || !to3) rc = -1;
        }
        aclOpExecutor* exec4 = nullptr;
        uint64_t wsSize4 = 0;
        if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx3, ty, tpx3, tpy, A.r2, A.K, false, to3, &wsSize4, &exec4);
        if (rc == 0) rc = (int)aclSetAclOpExecutorRepeatable(exec4);
        printf("DEV newshape x3=%p px3=%p out3=%p n2=%ld ws4=%llu\n",
               dx3, dpx3, dout3, A.n2, (unsigned long long)wsSize4);
        if (rc == 0) {
            for (int k = 1; k <= 5; ++k) {
                Times t = timed_call(ws, wsSize4, exec4, stream, e0, e1);
                report("F_newshape_n2", k, t);
                if (t.rc != 0) { printf("PHASE_F_FAIL k=%d rc=%d\n", k, t.rc); break; }
            }
            verify(dout3, bref2, "F_out3");
            {   // 形状证明：F 的输出必须与 shape1 的输出不同，否则说明 shape 没切换
                std::vector<char> o1s = dev_read(dout, bref.size());
                std::vector<char> o3s = dev_read(dout3, bref2.size());
                printf("SHAPEPROOF out3 vs out1 diff=%d/%zu (n2=%ld vs n=%ld)\n",
                       ndiff(o3s, o1s), o3s.size(), A.n2, A.n);
            }
        } else {
            printf("F_SETUP rc=%d\n", rc);
        }
        // 相位 G：回到原 shape（exec1）
        for (int k = 1; k <= 2; ++k) {
            Times t = timed_call(ws, wsSize, exec, stream, e0, e1);
            report("G_backshape_n1", k, t);
        }
        verify(dout, bref, "G_out1");
    }

    // 收尾
    const char* ob = getenv("OUTBIN");
    if (ob) {
        std::vector<char> got(bref.size());
        if (aclrtMemcpy(got.data(), bref.size(), dout, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST) == 0) {
            FILE* f = fopen(ob, "wb");
            if (f) { fwrite(got.data(), 1, got.size(), f); fclose(f); }
        }
    }
    printf("DONE seq\n");
    aclrtDestroyEvent(e1);
    aclrtDestroyEvent(e0);
    if (stream) aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
