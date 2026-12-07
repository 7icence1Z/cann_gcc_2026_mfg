#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <algorithm>
#include <chrono>
#include "acl/acl.h"
#if __has_include("aclnn/acl_meta.h")
#include "aclnn/acl_meta.h"
#elif __has_include("aclnn/aclnn_base.h")
#include "aclnn/aclnn_base.h"
#else
#include "aclnn_util.h"
#endif
#include "aclnn_radius_cost.h"
#include <string>

#define CK(expr) do { int _r = (int)(expr); if (_r != 0) { \
    printf("FAIL %s -> %d  msg=%s\n", #expr, _r, aclGetRecentErrMsg()); return 2; } } while (0)

template <typename T>
static void rd(const char* p, std::vector<T>& v, size_t c)
{
    v.resize(c);
    FILE* f = fopen(p, "rb");
    if (!f) { printf("cannot open %s\n", p); exit(2); }
    size_t g = fread(v.data(), sizeof(T), c, f);
    fclose(f);
    if (g != c) { printf("short read %s %zu/%zu\n", p, g, c); exit(2); }
}
static double med(std::vector<double>& v)
{ std::sort(v.begin(), v.end()); return v[v.size() / 2]; }

int main(int argc, char** argv)
{
    const char* dir = (argc > 1) ? argv[1] : ".";
    const int REPS = (argc > 2) ? atoi(argv[2]) : 21;
    const int WARM = 3;
    char p[2048];
    int m = 0, K = 0, n = 0, nR = 0;
    snprintf(p, sizeof(p), "%s/meta.txt", dir);
    FILE* mf = fopen(p, "r");
    if (!mf) { printf("no meta\n"); return 2; }
    if (fscanf(mf, "%d %d %d %d", &m, &K, &n, &nR) != 4) { return 2; }
    fclose(mf);
    printf("PROBE m=%d K=%d n=%d nR=%d\n", m, K, n, nR);

    std::vector<float> hx, hq;
    rd((std::string(dir) + "/x.bin").c_str(), hx, (size_t)n * 2);
    rd((std::string(dir) + "/q.bin").c_str(), hq, (size_t)m * 2);

    CK(aclInit(nullptr));
    {
        int ok = -1;
        const int cand[8] = {0, 1, 2, 3, 4, 5, 6, 7};
        for (int i = 0; i < 8 && ok < 0; ++i) { if (aclrtSetDevice(cand[i]) == 0) { ok = cand[i]; } }
        if (ok < 0) { printf("no usable device\n"); return 3; }
        printf("DEVICE=%d\n", ok);
    }
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));
    void *dx = nullptr, *dq = nullptr, *dp = nullptr, *do0 = nullptr, *do1 = nullptr;
    CK(aclrtMalloc(&dx, (size_t)n * 8, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dq, (size_t)m * 8, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dp, 4096, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&do0, (size_t)m * K * 8, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&do1, (size_t)m * K * 4, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMemcpy(dx, (size_t)n * 8, hx.data(), (size_t)n * 8, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dq, (size_t)m * 8, hq.data(), (size_t)m * 8, ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t xd[1] = {(int64_t)n * 2};
    int64_t qd[1] = {(int64_t)m * 2};
    int64_t od[2] = {(int64_t)m, (int64_t)K};
    int64_t os[2] = {(int64_t)K, 1};
    aclTensor* tx = aclCreateTensor(xd, 1, ACL_FLOAT, nullptr, 0, ACL_FORMAT_ND, xd, 1, dx);
    aclTensor* tq = aclCreateTensor(qd, 1, ACL_FLOAT, nullptr, 0, ACL_FORMAT_ND, qd, 1, dq);
    aclTensor* to0 = aclCreateTensor(od, 2, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 2, do0);
    aclTensor* to1 = aclCreateTensor(od, 2, ACL_INT32, os, 0, ACL_FORMAT_ND, od, 2, do1);

    printf("%-5s %-5s %-6s %10s %10s %8s  %s\n", "ridx", "r", "mode", "median_us", "min_us", "verify", "note");
    std::vector<int64_t> got0((size_t)m * K), ref0;
    std::vector<int32_t> got1((size_t)m * K);

    for (int ri = 0; ri < nR; ++ri) {
        const int MODES[3] = {0, 20, 22};
        for (int mi = 0; mi < 3; ++mi) {
        const int mode = MODES[mi];
        if (mode >= 20 && ri > 0) { continue; }   // 宽度扫描只在 r=0.002/0.004（无查询顶满 ⇒ 无早退，各臂处理同样多块）
            int64_t prmd[2] = {ri + 1, mode + 1};
            int64_t prms[2] = {2, 1};
            CK(aclrtMemcpy(dp, 16, prmd, 16, ACL_MEMCPY_HOST_TO_DEVICE));
            aclTensor* tp = aclCreateTensor(prmd, 2, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, prmd, 2, dp);
            uint64_t ws = 0;
            aclOpExecutor* ex = nullptr;
            int rc = (int)aclnnRadiusCostGetWorkspaceSize(tx, tq, tp, to0, to1, &ws, &ex);
            if (rc != 0) { printf("  ridx=%d mode=%d GetWorkspaceSize rc=%d msg=%s\n", ri, mode, rc, aclGetRecentErrMsg()); return 4; }
            void* wsm = nullptr;
            if (ws > 0) { CK(aclrtMalloc(&wsm, ws, ACL_MEM_MALLOC_HUGE_FIRST)); }
            CK(aclSetAclOpExecutorRepeatable(ex));

            int rc2 = (int)aclnnRadiusCost(wsm, ws, ex, stream);
            int rc3 = (int)aclrtSynchronizeStream(stream);
            if (rc2 != 0 || rc3 != 0) {
                printf("%-5d %-5s %-6d %10s %10s  %s  rc=%d/%d %s\n", ri, "-", mode,
                       "CRASH", "CRASH", "RE", rc2, rc3, aclGetRecentErrMsg());
                return 5;
            }
            const char* ver = "-";
            if (mode == 20 || mode == 22) {
                CK(aclrtMemcpy(got0.data(), (size_t)m * K * 8, do0, (size_t)m * K * 8, ACL_MEMCPY_DEVICE_TO_HOST));
                const int bs = (mode == 22) ? 2100 : 0;
                const long SL[12] = {0, 1, 2, 7, 8, 9, 15, 16, 31, 32, 255, 256};
                std::vector<int64_t> raw;
                for (int t = 0; t < 12; ++t) { raw.push_back(got0[(size_t)(bs + SL[t])]); }
                // 去重 + 位置反查：值 v 应在槽 256*(v%8) + v/8
                std::vector<char> seen(4096, 0);
                long distinct = 0, inrange = 0, posok = 0;
                for (long sl2 = 0; sl2 < 2048; ++sl2) {
                    const int64_t v = got0[(size_t)(bs + sl2)];
                    if (v >= 0 && v < 4096 && !seen[(size_t)v]) { seen[(size_t)v] = 1; ++distinct; }
                    if (v >= 0 && v < 2048) {
                        ++inrange;
                        if ((256 * (v % 8) + v / 8) == sl2) { ++posok; }
                    }
                }
                long posof[4] = {-1, -1, -1, -1};
                for (long sl2 = 0; sl2 < 2048; ++sl2) {
                    const int64_t v = got0[(size_t)(bs + sl2)];
                    if (v >= 0 && v < 4) { posof[v] = sl2; }
                }
                printf("%-5d %-5s %-6d %10s %10s  LAYOUT  distinct=%ld inrange=%ld posok=%ld p0=%ld p1=%ld p2=%ld p3=%ld\n",
                       ri, "-", mode, "-", "-", distinct, inrange, posok, posof[0], posof[1], posof[2], posof[3]);
                printf("      raw[s=0,1,2,7,8,9,15,16,31,32,255,256] = %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\n",
                       (long long)raw[0], (long long)raw[1], (long long)raw[2], (long long)raw[3],
                       (long long)raw[4], (long long)raw[5], (long long)raw[6], (long long)raw[7],
                       (long long)raw[8], (long long)raw[9], (long long)raw[10], (long long)raw[11]);
                printf("      mask0 popcnt: 2048lane=%lld  64lane=%lld  (期望 256 / 8)\n",
                       (long long)got0[2100], (long long)got0[2101]);
                printf("      覆盖律 calCount=64/256/1024/2048 -> %lld %lld %lld %lld  (期望 8 32 128 256)\n",
                       (long long)got0[2110], (long long)got0[2111],
                       (long long)got0[2112], (long long)got0[2113]);
                printf("      al=%lld nvu=%lld\n", (long long)got0[2130], (long long)got0[2131]);
                printf("      md: sum=%lld c0=%lld c1=%lld c7=%lld  md[64]=%lld md[1999]=%lld  (期望 7168 256 256 256 0 7)\n",
                       (long long)got0[2120], (long long)got0[2121], (long long)got0[2122],
                       (long long)got0[2123], (long long)got0[2124], (long long)got0[2125]);
                printf("      [容量 2048 后] pref 应约为 0 256 512 1024 1280 1536 1792 2048\n");
                printf("      pref[0..8] = %lld %lld %lld %lld %lld %lld %lld %lld %lld\n",
                       (long long)got0[(size_t)(bs + 2048)], (long long)got0[(size_t)(bs + 2049)],
                       (long long)got0[(size_t)(bs + 2050)], (long long)got0[(size_t)(bs + 2051)],
                       (long long)got0[(size_t)(bs + 2052)], (long long)got0[(size_t)(bs + 2053)],
                       (long long)got0[(size_t)(bs + 2054)], (long long)got0[(size_t)(bs + 2055)],
                       (long long)got0[(size_t)(bs + 2056)]);
                ver = "LAYOUT";
            }
            if (mode == 0 || mode == 3 || mode == 5) {
                CK(aclrtMemcpy(got0.data(), (size_t)m * K * 8, do0, (size_t)m * K * 8, ACL_MEMCPY_DEVICE_TO_HOST));
                CK(aclrtMemcpy(got1.data(), (size_t)m * K * 4, do1, (size_t)m * K * 4, ACL_MEMCPY_DEVICE_TO_HOST));
                char nm[512];
                snprintf(nm, sizeof(nm), "%s/ref_%d.bin", dir, ri);
                rd(nm, ref0, (size_t)m * K);
                long bad = 0, firstbad = -1;
                for (size_t i = 0; i < got0.size(); ++i) {
                    if (got0[i] != ref0[i] || (long long)got1[i] != ref0[i]) {
                        if (firstbad < 0) { firstbad = (long)i; }
                        ++bad;
                    }
                }
                if (bad == 0) { ver = "BITEXACT"; }
                else {
                    printf("%-5d %-5s %-6d %10s %10s  %s  bad=%ld first@%ld got=%lld/%d ref=%lld\n",
                           ri, "-", mode, "-", "-", "MISMATCH", bad, firstbad,
                           (long long)got0[(size_t)firstbad], (int)got1[(size_t)firstbad],
                           (long long)ref0[(size_t)firstbad]);
                    ver = "MISMATCH";
                }
                if (ri == 1 && mode == 0) {
                    printf("  slots got0/got1/ref0:");
                    for (int s = 0; s < 6; ++s) {
                        printf(" %lld|%d|%lld", (long long)got0[(size_t)s], (int)got1[(size_t)s],
                               (long long)ref0[(size_t)s]);
                    }
                    printf("\n");
                }
            }
            std::vector<double> ts;
            aclrtEvent e0 = nullptr, e1 = nullptr;
            CK(aclrtCreateEvent(&e0)); CK(aclrtCreateEvent(&e1));
            for (int it = 0; it < WARM + REPS; ++it) {
                CK(aclrtSynchronizeStream(stream));
                CK(aclrtRecordEvent(e0, stream));
                CK(aclnnRadiusCost(wsm, ws, ex, stream));
                CK(aclrtRecordEvent(e1, stream));
                CK(aclrtSynchronizeStream(stream));
                float ms = 0.0f;
                CK(aclrtEventElapsedTime(&ms, e0, e1));
                if (it >= WARM) { ts.push_back((double)ms * 1000.0); }
            }
            printf("%-5d %-5s %-6d %10.3f %10.3f  %s\n", ri, "-", mode, med(ts),
                   *std::min_element(ts.begin(), ts.end()), ver);
            aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
            aclDestroyTensor(tp);
            if (wsm) { aclrtFree(wsm); }
            aclDestroyAclOpExecutor(ex);
        }
        fflush(stdout);
    }
    printf("----- done -----\n");
    return 0;
}
