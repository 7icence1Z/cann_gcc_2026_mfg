// driver3 — 9 参（无 diag）`radius` 真机驱动，**多批 + 两种 dtype**。
//   driver2 只会造 `px=[0,n]`（单批）；c2 是 bx>1、c8 是 bx=1∧by>1 ⇒ 必须支持真多批。
//   usage: driver3 <bindir> <reps>
//   <bindir>/meta.txt 一行：  m K n D bx by r dtype     （dtype = fp32 | fp16）
//   <bindir>/ 里还有 x.bin y.bin ptrx.bin ptry.bin ref.bin（dtype 与 meta 一致；ptr = int64）
//   输出：VARIANT/MD5、LIB、shape、RUN rc/verify/mismatches、TIMING；OUTBIN 环境变量存在时落盘。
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

int main(int argc, char** argv)
{
    if (argc < 3) { printf("usage: driver3 <bindir> <reps>\n"); return 2; }
    const char* bindir = argv[1];
    int reps = atoi(argv[2]);

    char p[512];
    snprintf(p, sizeof p, "%s/meta.txt", bindir);
    {
        FILE* f = fopen(p, "r");
        if (!f) { printf("MISSING meta.txt\n"); return 2; }
        fclose(f);
    }
    std::vector<char> bmeta = slurp(p);
    bmeta.push_back(0);
    long m = 0, K = 0, n = 0, D = 0, bxn = 1, byn = 1;
    double r = 0.0;
    char dts[32] = {0};
    if (sscanf(bmeta.data(), "%ld %ld %ld %ld %ld %ld %lf %31s", &m, &K, &n, &D, &bxn, &byn, &r, dts) != 8) {
        printf("BAD meta\n");
        return 2;
    }
    bool h16 = (strcmp(dts, "fp16") == 0);
    aclDataType adt = h16 ? ACL_FLOAT16 : ACL_FLOAT;

    Dl_info di;
    const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=%s MD5=%s\n", getenv("VAR_NAME") ? getenv("VAR_NAME") : "?",
           getenv("VAR_MD5") ? getenv("VAR_MD5") : "?");
    printf("LIB aclnnRadius from %s\n", solib);
    printf("shape m=%ld K=%ld n=%ld D=%ld bx=%ld by=%ld r=%g reps=%d dtype=%s\n",
           m, K, n, D, bxn, byn, r, reps, dts);

    std::vector<char> bxs, bys, bpx, bpy, bref;
    snprintf(p, sizeof p, "%s/x.bin", bindir);    bxs = slurp(p);
    snprintf(p, sizeof p, "%s/y.bin", bindir);    bys = slurp(p);
    snprintf(p, sizeof p, "%s/ptrx.bin", bindir); bpx = slurp(p);
    snprintf(p, sizeof p, "%s/ptry.bin", bindir); bpy = slurp(p);
    snprintf(p, sizeof p, "%s/ref.bin", bindir);  bref = slurp(p);

    int rc = (int)aclInit(nullptr);
    if (rc == 0) rc = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (rc == 0) rc = (int)aclrtCreateStream(&stream);
    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr;
    if (rc == 0) rc = (int)aclrtMalloc(&dx, bxs.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dy, bys.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpx, bpx.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpy, bpy.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dout, bref.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMemcpy(dx, bxs.size(), bxs.data(), bxs.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dy, bys.size(), bys.data(), bys.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpx, bpx.size(), bpx.data(), bpx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpy, bpy.size(), bpy.data(), bpy.size(), ACL_MEMCPY_HOST_TO_DEVICE);

    int64_t xd[2] = {n, D}, xs[2] = {D, 1};
    int64_t yd[2] = {m, D}, ys[2] = {D, 1};
    int64_t pdx[1] = {(int64_t)(bpx.size() / 8)};
    int64_t pdy[1] = {(int64_t)(bpy.size() / 8)};
    int64_t ps[1] = {1};
    int64_t od[1] = {2 * m * K}, os[1] = {1};
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    if (rc == 0) {
        tx  = aclCreateTensor(xd, 2, adt, xs, 0, ACL_FORMAT_ND, xd, 2, dx);
        ty  = aclCreateTensor(yd, 2, adt, ys, 0, ACL_FORMAT_ND, yd, 2, dy);
        tpx = aclCreateTensor(pdx, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdx, 1, dpx);
        tpy = aclCreateTensor(pdy, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdy, 1, dpy);
        to  = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, dout);
        if (!tx || !ty || !tpx || !tpy || !to) rc = -1;
    }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    // [c3 间歇 WA 定性] `ignore_same_index` 改由环境变量 IGN 控制（默认 0 ⇒ 旧行为逐字节不变）。
    //   为什么必须加：原先硬写 false ⇒ **本地从来没跑过 ign=true 的 c3 形**，
    //   而 ign=true 多走一条剔除判据（j == i），是台上 WA 的一个现成候选输入类。
    int ignf = 0;
    { const char* e = getenv("IGN"); if (e && e[0] && e[0] != '0') ignf = 1; }
    printf("IGN=%d\n", ignf);
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, ignf != 0, to, &wsSize, &exec);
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
        std::vector<char> got(bref.size());
        int mr = (int)aclrtMemcpy(got.data(), bref.size(), dout, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr == 0) {
            const int64_t* g = (const int64_t*)got.data();
            const int64_t* e = (const int64_t*)bref.data();
            ncmp = (int)(bref.size() / 8);
            bad = 0;
            for (int i = 0; i < ncmp; ++i) {
                if (g[i] != e[i]) {
                    if (bad < 10) printf("MM i=%d row=%d slot=%d got=%lld want=%lld\n",
                                         i, (i / (int)(m * K)), i % (int)K,
                                         (long long)g[i], (long long)e[i]);
                    ++bad;
                }
            }
            const char* ob = getenv("OUTBIN");
            if (ob) {
                FILE* f = fopen(ob, "wb");
                if (f) { fwrite(got.data(), 1, got.size(), f); fclose(f); }
            }
        } else call_rc = mr;
    }
    printf("RUN rc=%d verify=%s mismatches=%d/%d\n", call_rc,
           (call_rc == 0 ? (bad == 0 ? "PASS" : "FAIL") : "SKIP"), bad, ncmp);
    if (call_rc != 0) {
        const char* msg = aclGetRecentErrMsg();
        if (msg && msg[0]) printf("MSG: %.400s\n", msg);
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
