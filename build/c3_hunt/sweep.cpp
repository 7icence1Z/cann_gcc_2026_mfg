// sweep.cpp —— **多形状、单进程、单安装树** 的 radius 计时扫描器（c3_hunt 专用仪器）
//
// 为什么要它：c3 的形状（m/n/K）本身未知，要用真机读数反查 ⇒ 需要几十个形状的 µs。
//   逐 fixture 上传 + 逐次起进程（driver3 的路子）每格要 10~20 s 的 I/O，且跨进程有会话漂移；
//   这里把**一套数据**（x2/x3 × fp32/fp16 + y）常驻 device，按形状表切片复用，
//   形状只体现在 tiling 与 r 上 ⇒ 一次 run 扫完 36 个形状，全部同进程、零上传、零漂移。
//
//   语义**不做门禁**（这是性能剖面）：数据是均匀随机 [0,1)，r 由生成器按目标命中数给出。
//   若给了 ref 就顺手比一下（默认不给 ⇒ 跳过）。
//
//   usage: sweep <shapes.txt> <datadir> [refdir]
//   shapes.txt 每行（'\t' 分隔，'#' 开头是注释）：
//       name  m  K  n  D  dtype  r  reps
//   datadir 里：x2f32.bin x2f16.bin x3f32.bin x3f16.bin y2f32.bin y2f16.bin y3f32.bin y3f16.bin
//   每个 .bin 都是**满长度**（NMAX*D 或 MMAX*D 个元素），按 shape 取前缀。
//   打印：SWEEP <name> ... median=<>us min=<>us mean=<>us   （device event，逐形状）
//   末尾打印 ALLDONE（若某形状 rc!=0 打印 SWEEPFAIL <name> rc=）
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <chrono>
#include <vector>
#include <string>
#include <algorithm>
#include <dlfcn.h>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

static const long NMAX = 65536;
static const long MMAX = 8192;
static const long KMAX = 128;

static std::vector<char> slurp(const char* p)
{
    FILE* f = fopen(p, "rb");
    if (!f) { fprintf(stderr, "MISSING %s\n", p); exit(9); }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    std::vector<char> v((size_t)n);
    if (fread(v.data(), 1, (size_t)n, f) != (size_t)n) exit(9);
    fclose(f);
    return v;
}

struct Shape {
    std::string name;
    long m, K, n, D;
    std::string dtype;
    double r;
    int reps;
};

static void* up(const char* path, size_t want)
{
    std::vector<char> h = slurp(path);
    if (want == 0) want = h.size();
    void* d = nullptr;
    int rc = aclrtMalloc(&d, want, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc != 0) { printf("MALLOC FAIL %s rc=%d\n", path, rc); exit(9); }
    aclrtMemset(d, want, 0, want);          // device 内存只能走 aclrtMemset（host memset 会段错误）
    size_t cpy = h.size() < want ? h.size() : want;
    if (cpy) aclrtMemcpy(d, want, h.data(), cpy, ACL_MEMCPY_HOST_TO_DEVICE);
    return d;
}

int main(int argc, char** argv)
{
    setvbuf(stdout, nullptr, _IOLBF, 0);
    if (argc < 3) { printf("usage: sweep <shapes.txt> <datadir> [refdir]\n"); return 2; }
    const char* shp = argv[1];
    const char* dat = argv[2];
    const char* ref = (argc > 3) ? argv[3] : nullptr;

    std::vector<Shape> ss;
    {
        FILE* f = fopen(shp, "r");
        if (!f) { printf("MISSING %s\n", shp); return 2; }
        char line[1024];
        while (fgets(line, sizeof line, f)) {
            if (line[0] == '#' || line[0] == '\n' || line[0] == 0) continue;
            Shape s;
            char nm[128]; char dt[32];
            if (sscanf(line, "%127s %ld %ld %ld %ld %31s %lf %d", nm, &s.m, &s.K, &s.n, &s.D, dt, &s.r, &s.reps) != 8) continue;
            s.name = nm; s.dtype = dt;
            ss.push_back(s);
        }
        fclose(f);
    }
    if (ss.empty()) { printf("NO SHAPES\n"); return 2; }
    printf("SHAPES n=%d\n", (int)ss.size());

    int rc = (int)aclInit(nullptr);
    if (rc == 0) rc = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (rc == 0) rc = (int)aclrtCreateStream(&stream);
    if (rc != 0) { printf("ACL INIT FAIL rc=%d\n", rc); return 9; }

    char p[1024];
    // 满长度 data（每格取前缀）
    snprintf(p, sizeof p, "%s/x2f32.bin", dat); void* X2F = up(p, (size_t)NMAX * 2 * 4);
    snprintf(p, sizeof p, "%s/x2f16.bin", dat); void* X2H = up(p, (size_t)NMAX * 2 * 2);
    snprintf(p, sizeof p, "%s/x3f32.bin", dat); void* X3F = up(p, (size_t)NMAX * 3 * 4);
    snprintf(p, sizeof p, "%s/x3f16.bin", dat); void* X3H = up(p, (size_t)NMAX * 3 * 2);
    snprintf(p, sizeof p, "%s/y2f32.bin", dat); void* Y2F = up(p, (size_t)MMAX * 2 * 4);
    snprintf(p, sizeof p, "%s/y2f16.bin", dat); void* Y2H = up(p, (size_t)MMAX * 2 * 2);
    snprintf(p, sizeof p, "%s/y3f32.bin", dat); void* Y3F = up(p, (size_t)MMAX * 3 * 4);
    snprintf(p, sizeof p, "%s/y3f16.bin", dat); void* Y3H = up(p, (size_t)MMAX * 3 * 2);
    void* PX = nullptr; void* PY = nullptr;
    aclrtMalloc(&PX, 16 * 8, ACL_MEM_MALLOC_HUGE_FIRST);
    aclrtMalloc(&PY, 16 * 8, ACL_MEM_MALLOC_HUGE_FIRST);
    void* DOUT = nullptr;
    aclrtMalloc(&DOUT, (size_t)2 * MMAX * KMAX * 8, ACL_MEM_MALLOC_HUGE_FIRST);

    const Dl_info* dummy = nullptr; (void)dummy;
    Dl_info di;
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) printf("LIB aclnnRadius from %s\n", di.dli_fname);

    for (size_t si = 0; si < ss.size(); ++si) {
        const Shape& s = ss[si];
        printf(">>> %s m=%ld K=%ld n=%ld D=%ld %s r=%g\n", s.name.c_str(), s.m, s.K, s.n, s.D, s.dtype.c_str(), s.r);
        if (s.n > NMAX || s.m > MMAX || s.K > KMAX) { printf("SWEEPFAIL %s rc=TOOBIG\n", s.name.c_str()); continue; }
        bool h16 = (s.dtype == "fp16");
        aclDataType adt = h16 ? ACL_FLOAT16 : ACL_FLOAT;
        void* dx = (s.D == 2) ? (h16 ? X2H : X2F) : (h16 ? X3H : X3F);
        void* dy = (s.D == 2) ? (h16 ? Y2H : Y2F) : (h16 ? Y3H : Y3F);

        int64_t hx[2]; hx[0] = 0; hx[1] = s.n;
        int64_t hy[2]; hy[0] = 0; hy[1] = s.m;
        aclrtMemcpy(PX, 16, hx, 16, ACL_MEMCPY_HOST_TO_DEVICE);
        aclrtMemcpy(PY, 16, hy, 16, ACL_MEMCPY_HOST_TO_DEVICE);

        int64_t xd[2] = {s.n, s.D}, xs[2] = {s.D, 1};
        int64_t yd[2] = {s.m, s.D}, ys[2] = {s.D, 1};
        int64_t pdx[1] = {2}, ps[1] = {1};
        int64_t od[1] = {2 * s.m * s.K}, os[1] = {1};
        aclTensor* tx = aclCreateTensor(xd, 2, adt, xs, 0, ACL_FORMAT_ND, xd, 2, dx);
        aclTensor* ty = aclCreateTensor(yd, 2, adt, ys, 0, ACL_FORMAT_ND, yd, 2, dy);
        aclTensor* tp = aclCreateTensor(pdx, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdx, 1, PX);
        aclTensor* tq = aclCreateTensor(pdx, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdx, 1, PY);
        aclTensor* to = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, DOUT);

        uint64_t wsSize = 0;
        aclOpExecutor* exec = nullptr;
        int r0 = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tp, tq, s.r, s.K, false, to, &wsSize, &exec);
        void* ws = nullptr;
        if (r0 == 0 && wsSize > 0) aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST);
        if (r0 == 0) r0 = (int)aclSetAclOpExecutorRepeatable(exec);
        int cr = r0;
        if (cr == 0) {
            for (int i = 0; i < 5; ++i) cr = (int)aclnnRadius(ws, wsSize, exec, stream);
            if (cr == 0) cr = (int)aclrtSynchronizeStream(stream);
        }
        std::vector<float> ms;
        if (cr == 0) {
            aclrtEvent e0 = nullptr, e1 = nullptr;
            aclrtCreateEvent(&e0); aclrtCreateEvent(&e1);
            for (int i = 0; i < s.reps; ++i) {
                aclrtRecordEvent(e0, stream);
                int rr = (int)aclnnRadius(ws, wsSize, exec, stream);
                aclrtRecordEvent(e1, stream);
                if (rr != 0) { cr = rr; break; }
                aclrtSynchronizeEvent(e1);
                float v = 0.f; aclrtEventElapsedTime(&v, e0, e1);
                ms.push_back(v);
            }
            aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
        }
        if (cr != 0) {
            printf("SWEEPFAIL %s rc=%d\n", s.name.c_str(), cr);
            const char* msg = aclGetRecentErrMsg();
            if (msg && msg[0]) printf("  MSG %.300s\n", msg);
        } else if (!ms.empty()) {
            std::sort(ms.begin(), ms.end());
            double sum = 0; for (float v : ms) sum += v;
            printf("SWEEP %-22s m=%-6ld K=%-3ld n=%-6ld D=%ld %-4s r=%.6f reps=%-3d median=%9.3f min=%9.3f mean=%9.3f\n",
                   s.name.c_str(), s.m, s.K, s.n, s.D, s.dtype.c_str(), s.r, (int)ms.size(),
                   ms[ms.size() / 2] * 1000.0, ms[0] * 1000.0, sum / ms.size() * 1000.0);
        }
        fflush(stdout);
        if (ref) {
            // 只抽样比对（性能剖面不做语义门禁）；给了 refdir 才比
            long ncmp = 2 * s.m * s.K;
            std::vector<int64_t> got((size_t)ncmp);
            snprintf(p, sizeof p, "%s/%s.bin", ref, s.name.c_str());
            FILE* f = fopen(p, "rb");
            if (f) {
                std::vector<int64_t> want((size_t)ncmp);
                size_t rd = fread(want.data(), 8, (size_t)ncmp, f); fclose(f);
                if ((long)rd == ncmp) {
                    aclrtMemcpy(got.data(), (size_t)ncmp * 8, DOUT, (size_t)ncmp * 8, ACL_MEMCPY_DEVICE_TO_HOST);
                    long bad = 0;
                    for (long i = 0; i < ncmp; ++i) if (got[(size_t)i] != want[(size_t)i]) ++bad;
                    printf("  VCHK %s bad=%ld/%ld\n", s.name.c_str(), bad, ncmp);
                }
            }
        }
        if (tx) aclDestroyTensor(tx); if (ty) aclDestroyTensor(ty);
        if (tp) aclDestroyTensor(tp); if (tq) aclDestroyTensor(tq); if (to) aclDestroyTensor(to);
        if (ws) aclrtFree(ws);
    }
    printf("ALLDONE\n");
    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
