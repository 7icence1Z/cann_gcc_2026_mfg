// driver_bd — blockIdx 覆盖实验专用驱动（**只测测量用**）。
//
// 为什么不用 driver3：
//   ① driver3 不预填输出，读回时"没被写过的格子"是上次残留 / 未定义 ⇒ 数不出"哪些块没跑"；
//   ② driver3 只在 bad<10 时打印 got，最多 10 个值 ⇒ 48/40 个格子数不过来。
// 本驱动：**每次发射前把输出 GM 整块 memset 成 -1**，发射一次，读回并逐格打印。
//
//   usage: driver_bd <m> <K> <reps>
//   输出：每轮一行  RUN r=<r> slots=<n>
//                      SLOT <i> <v>            （v = -1 表示该 blockIdx 没跑过）
//                      COVER r=<r> written=<w>/<slots> distinct_bid=<d> blocknum=<bn>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <vector>
#include <dlfcn.h>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

int main(int argc, char **argv)
{
    if (argc < 4) { printf("usage: driver_bd <m> <K> <reps>\n"); return 2; }
    const long m = atol(argv[1]);
    const long K = atol(argv[2]);
    const int reps = atoi(argv[3]);

    Dl_info di;
    const char *solib = "?";
    if (dladdr((void *)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("LIB aclnnRadius from %s\n", solib);
    printf("shape m=%ld K=%ld slots=%ld dtype=fp32\n", m, K, 2 * m * K);

    int rc = (int)aclInit(nullptr);
    if (rc == 0) rc = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (rc == 0) rc = (int)aclrtCreateStream(&stream);

    const size_t bytes_x = 1 * 1 * sizeof(float);          // n=1, D=1
    const size_t bytes_y = (size_t)m * 1 * sizeof(float);  // m 个查询
    const size_t bytes_p = 2 * sizeof(int64_t);
    const size_t slots = (size_t)(2 * m * K);
    const size_t bytes_o = slots * sizeof(int64_t);

    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr;
    if (rc == 0) rc = (int)aclrtMalloc(&dx, bytes_x, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dy, bytes_y, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpx, bytes_p, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpy, bytes_p, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dout, bytes_o, ACL_MEM_MALLOC_HUGE_FIRST);

    std::vector<float> hx(1, 0.0f);
    std::vector<float> hy((size_t)m, 0.0f);
    int64_t hpx[2] = {0, 1};
    int64_t hpy[2] = {0, m};

    if (rc == 0) rc = (int)aclrtMemcpy(dx, bytes_x, hx.data(), bytes_x, ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dy, bytes_y, hy.data(), bytes_y, ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpx, bytes_p, hpx, bytes_p, ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpy, bytes_p, hpy, bytes_p, ACL_MEMCPY_HOST_TO_DEVICE);

    int64_t xd[2] = {1, 1}, xs[2] = {1, 1};
    int64_t yd[2] = {m, 1}, ys[2] = {1, 1};
    int64_t pdx[1] = {2}, pdy[1] = {2}, ps[1] = {1};
    int64_t od[1] = {(int64_t)slots}, os[1] = {1};
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    if (rc == 0) {
        tx  = aclCreateTensor(xd, 2, ACL_FLOAT, xs, 0, ACL_FORMAT_ND, xd, 2, dx);
        ty  = aclCreateTensor(yd, 2, ACL_FLOAT, ys, 0, ACL_FORMAT_ND, yd, 2, dy);
        tpx = aclCreateTensor(pdx, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdx, 1, dpx);
        tpy = aclCreateTensor(pdy, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdy, 1, dpy);
        to  = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, dout);
        if (!tx || !ty || !tpx || !tpy || !to) rc = -1;
    }

    uint64_t wsSize = 0;
    aclOpExecutor *exec = nullptr;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, 0.5f, K, false, to, &wsSize, &exec);
    void *ws = nullptr;
    if (rc == 0 && wsSize > 0) rc = (int)aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclSetAclOpExecutorRepeatable(exec);
    printf("SETUP rc=%d wsSize=%llu\n", rc, (unsigned long long)wsSize);
    if (rc != 0) { printf("MSG: %s\n", aclGetRecentErrMsg()); return 1; }

    std::vector<int64_t> host(slots, 0);
    for (int r = 0; r < reps; ++r) {
        // 关键：每次发射前把输出整块填 -1 ⇒ "没被写过的格子" = 没跑过的 blockIdx
        int mr = (int)aclrtMemset(dout, bytes_o, 0xFF, bytes_o);
        int rr = (int)aclnnRadius(ws, wsSize, exec, stream);
        if (rr == 0) rr = (int)aclrtSynchronizeStream(stream);
        int cr = -1;
        if (rr == 0) cr = (int)aclrtMemcpy(host.data(), bytes_o, dout, bytes_o, ACL_MEMCPY_DEVICE_TO_HOST);
        printf("RUN r=%d memset=%d launch=%d copy=%d\n", r, mr, rr, cr);
        if (mr != 0 || rr != 0 || cr != 0) {
            const char *msg = aclGetRecentErrMsg();
            printf("MSG: %s\n", msg ? msg : "(null)");
            break;
        }
        long written = 0, distinct = 0;
        long bn_seen = -1;
        long first_bid = -1;
        for (size_t i = 0; i < slots; ++i) {
            printf("SLOT %zu %lld\n", i, (long long)host[i]);
            if (host[i] != -1) {
                ++distinct;
                if (first_bid < 0) { first_bid = (long)i; }
                long v = (long)host[i];
                if (bn_seen < 0 && v >= 1000) { bn_seen = v / 1000; }
            }
        }
        for (size_t i = 0; i < slots && i < 62; ++i) {
            if (host[i] != -1) { ++written; }
        }
        printf("COVER r=%d written=%ld/62 distinct_bid=%ld blocknum=%ld host_req=%lld host_aiv=%lld\n",
               r, written, distinct, bn_seen,
               (long long)host[62], (long long)host[63]);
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
    return 0;
}
