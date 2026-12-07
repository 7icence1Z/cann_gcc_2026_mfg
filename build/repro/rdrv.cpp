// rdrv.cpp 鈥?銆屽悓涓€杩涚▼銆侀『搴忚窇 8 鏍笺€乵s 涓夋牸鐨?blockDim 鍙湪 40/20 涔嬮棿鍒囨崲銆嶆帰閽堬紙Q1/Q3锛?//   澶瑰叿 = /workspace/dsh/wr/ab/fx_*锛堢幇鎴愮殑 8 鏍奸噸寤哄す鍏凤紝meta.txt 8 鍙傦級
//   blockDim 鐢?pinstall/bdenv 鐨?host 鏃嬮挳锛圧DIM / RADIUS_RDIM锛屽彧闄嶄笉鍗囷級銆?//   涓ょ鍙ｅ緞锛?//     (a) EVT   : 鍗曞彂 kernel 鍓嶅悗 aclrtEvent + SynchronizeEvent锛堟湰浠撳巻鍙插彛寰?kernel_us锛?//         EVTb  : 8 鍙戣儗闈犺儗 event 瀵?/ 8锛堟憡鎺?host 鍏ラ槦锛?//     (b) E2E   : wall(gettimeofday) 鍥寸粫 aclnnRadius + aclrtSynchronizeStream锛坋xec 棰勫缓锛?//         E2Et  : wall 鍥寸粫 aclnnRadiusGetWorkspaceSize + aclnnRadius + sync锛堝惈 tiling锛屽钩鍙板彲鑳界殑鍙ｅ緞锛?//   鐢ㄦ硶: rdrv <rootdir> <reps>   rootdir 閲屾槸 fx_* 鐩綍
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <vector>
#include <algorithm>
#include <string>
#include <dlfcn.h>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

typedef std::chrono::high_resolution_clock clk;

static std::vector<char> slurp(const std::string& p) {
    FILE* f = fopen(p.c_str(), "rb");
    if (!f) { fprintf(stderr, "MISSING %s\n", p.c_str()); exit(9); }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    std::vector<char> v(n);
    if (fread(v.data(), 1, n, f) != (size_t)n) exit(9);
    fclose(f);
    return v;
}

struct Cell {
    const char* tag;
    std::string dir;
    long m, K, n, D, bx, by; double r; bool h16;
    // device buffers
    void *dx, *dy, *dpx, *dpy, *dout;
    aclTensor *tx, *ty, *tpx, *tpy, *to;
    size_t outBytes;
    aclOpExecutor* exec;
    uint64_t wsSize;
    // results
    double evt, evtb, e2e, e2et;
};

static std::vector<Cell> cells;

static void loadCell(Cell& c) {
    std::string mp = c.dir + "/meta.txt";
    std::vector<char> bm = slurp(mp); bm.push_back(0);
    char dts[32] = {0};
    if (sscanf(bm.data(), "%ld %ld %ld %ld %ld %ld %lf %31s", &c.m, &c.K, &c.n, &c.D, &c.bx, &c.by, &c.r, dts) != 8) {
        printf("BAD meta %s\n", mp.c_str()); exit(9);
    }
    c.h16 = (strcmp(dts, "fp16") == 0);
    aclDataType adt = c.h16 ? ACL_FLOAT16 : ACL_FLOAT;
    std::vector<char> bxs = slurp(c.dir + "/x.bin");
    std::vector<char> bys = slurp(c.dir + "/y.bin");
    std::vector<char> bpx = slurp(c.dir + "/ptrx.bin");
    std::vector<char> bpy = slurp(c.dir + "/ptry.bin");
    std::vector<char> bref = slurp(c.dir + "/ref.bin");
    c.outBytes = bref.size();
    aclrtMalloc(&c.dx, bxs.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    aclrtMalloc(&c.dy, bys.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    aclrtMalloc(&c.dpx, bpx.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    aclrtMalloc(&c.dpy, bpy.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    aclrtMalloc(&c.dout, bref.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    aclrtMemcpy(c.dx, bxs.size(), bxs.data(), bxs.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    aclrtMemcpy(c.dy, bys.size(), bys.data(), bys.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    aclrtMemcpy(c.dpx, bpx.size(), bpx.data(), bpx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    aclrtMemcpy(c.dpy, bpy.size(), bpy.data(), bpy.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    int64_t xd[2] = {c.n, c.D}, xs[2] = {c.D, 1};
    int64_t yd[2] = {c.m, c.D}, ys[2] = {c.D, 1};
    int64_t pdx[1] = {(int64_t)(bpx.size() / 8)};
    int64_t pdy[1] = {(int64_t)(bpy.size() / 8)};
    int64_t ps[1] = {1};
    int64_t od[1] = {2 * c.m * c.K}, os[1] = {1};
    c.tx  = aclCreateTensor(xd, 2, adt, xs, 0, ACL_FORMAT_ND, xd, 2, c.dx);
    c.ty  = aclCreateTensor(yd, 2, adt, ys, 0, ACL_FORMAT_ND, yd, 2, c.dy);
    c.tpx = aclCreateTensor(pdx, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdx, 1, c.dpx);
    c.tpy = aclCreateTensor(pdy, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pdy, 1, c.dpy);
    c.to  = aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, c.dout);
    c.exec = nullptr; c.wsSize = 0;
    c.evt = c.evtb = c.e2e = c.e2et = -1;
}

static void buildExec(Cell& c, int rdim) {
    char b[16]; snprintf(b, sizeof b, "%d", rdim);
    setenv("RADIUS_RDIM", b, 1);
    int rc = (int)aclnnRadiusGetWorkspaceSize(c.tx, c.ty, c.tpx, c.tpy, c.r, c.K, false, c.to, &c.wsSize, &c.exec);
    if (rc != 0) { printf("WS FAIL %s rdim=%d rc=%d msg=%s\n", c.tag, rdim, rc, aclGetRecentErrMsg()); exit(9); }
    rc = (int)aclSetAclOpExecutorRepeatable(c.exec);
    if (rc != 0) { printf("REPEAT FAIL %s rc=%d\n", c.tag, rc); exit(9); }
}

static double med(std::vector<double> v) {
    if (v.empty()) return -1;
    std::sort(v.begin(), v.end());
    return v[v.size() / 2];
}

int main(int argc, char** argv)
{
    if (argc < 3) { printf("usage: rdrv <rootdir> <reps>\n"); return 2; }
    std::string root = argv[1];
    int reps = atoi(argv[2]);
    const char* tags[8] = {"c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"};
    const char* dirs[8] = {"c1n1024", "c2n1024", "c3o950", "c4like", "c5like", "c4ms", "c7n1024", "c8n1024"};
    int state40[8] = {20, 20, 16, 40, 40, 40, 20, 20};
    int state20[8] = {20, 20, 16, 20, 20, 20, 20, 20};
    int state48[8] = {20, 20, 16, 48, 48, 48, 20, 20};

    struct { const char* name; int* bd; } states[3] = {
        {"S40", state40}, {"S20", state20}, {"S48", state48}
    };

    int rc = (int)aclInit(nullptr);
    if (rc == 0) rc = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (rc == 0) rc = (int)aclrtCreateStream(&stream);
    if (rc != 0) { printf("INIT FAIL rc=%d\n", rc); return 9; }

    Dl_info di;
    const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("LIB %s\n", solib);
    printf("##STATE\tcell\tbd\tevt_us\tevtb_us\te2e_us\te2et_us\n");

    for (int si = 0; si < 3; ++si) {
        // 寤?8 涓?exec锛堟瘡鏍肩敤鑷繁鐨?blockDim锛?        cells.clear();
        for (int i = 0; i < 8; ++i) {
            Cell c; memset(&c, 0, sizeof(c));
            c.tag = tags[i]; c.dir = root + "/fx_" + dirs[i];
            loadCell(c);
            buildExec(c, states[si].bd[i]);
            cells.push_back(c);
        }
        // 棰勭儹 2 杞?        for (int w = 0; w < 2; ++w)
            for (int i = 0; i < 8; ++i) aclnnRadius(nullptr, 0, cells[i].exec, stream);
        aclrtSynchronizeStream(stream);

        std::vector<double> e[8], eb[8], e2[8], e2t[8];
        // (a) 鍗曞彂 event
        aclrtEvent e0 = nullptr, e1 = nullptr;
        aclrtCreateEvent(&e0); aclrtCreateEvent(&e1);
        for (int r = 0; r < reps; ++r) {
            for (int i = 0; i < 8; ++i) {
                aclrtRecordEvent(e0, stream);
                aclnnRadius(nullptr, 0, cells[i].exec, stream);
                aclrtRecordEvent(e1, stream);
                aclrtSynchronizeEvent(e1);
                float ms = 0.f; aclrtEventElapsedTime(&ms, e0, e1);
                e[i].push_back(ms * 1000.0);
            }
        }
        // (a') 8 鍙戣儗闈犺儗 / 8
        const int BATCH = 8;
        for (int r = 0; r < reps; ++r) {
            for (int i = 0; i < 8; ++i) {
                aclrtRecordEvent(e0, stream);
                for (int k = 0; k < BATCH; ++k) aclnnRadius(nullptr, 0, cells[i].exec, stream);
                aclrtRecordEvent(e1, stream);
                aclrtSynchronizeEvent(e1);
                float ms = 0.f; aclrtEventElapsedTime(&ms, e0, e1);
                eb[i].push_back(ms * 1000.0 / BATCH);
            }
        }
        // (b) wall: aclnn + sync
        for (int r = 0; r < reps; ++r) {
            for (int i = 0; i < 8; ++i) {
                auto t0 = clk::now();
                aclnnRadius(nullptr, 0, cells[i].exec, stream);
                aclrtSynchronizeStream(stream);
                auto t1 = clk::now();
                e2[i].push_back(std::chrono::duration<double, std::micro>(t1 - t0).count());
            }
        }
        // (b') wall: GetWorkspaceSize(fresh tiling) + aclnn + sync
        for (int r = 0; r < 3; ++r) {
            for (int i = 0; i < 8; ++i) {
                Cell& c = cells[i];
                char b[16]; snprintf(b, sizeof b, "%d", states[si].bd[i]);
                setenv("RADIUS_RDIM", b, 1);
                auto t0 = clk::now();
                uint64_t wsz = 0; aclOpExecutor* ex = nullptr;
                int r1 = (int)aclnnRadiusGetWorkspaceSize(c.tx, c.ty, c.tpx, c.tpy, c.r, c.K, false, c.to, &wsz, &ex);
                if (r1 == 0) {
                    aclSetAclOpExecutorRepeatable(ex);
                    r1 = (int)aclnnRadius(nullptr, wsz, ex, stream);
                    if (r1 == 0) r1 = (int)aclrtSynchronizeStream(stream);
                }
                auto t1 = clk::now();
                if (ex) aclDestroyAclOpExecutor(ex);
                if (r1 != 0) printf("E2ET rc=%d %s: %s\n", r1, c.tag, aclGetRecentErrMsg());
                e2t[i].push_back(std::chrono::duration<double, std::micro>(t1 - t0).count());
            }
        }
        aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);

        for (int i = 0; i < 8; ++i) {
            printf("%s\t%s\t%d\t%.3f\t%.3f\t%.3f\t%.3f\n", states[si].name, cells[i].tag,
                   states[si].bd[i], med(e[i]), med(eb[i]), med(e2[i]), med(e2t[i]));
        }
        // 璇箟鑷锛氭娊 c4 鐨勮緭鍑烘瘮 ref
        fflush(stdout);
        for (int i = 0; i < 8; ++i) {
            std::vector<char> got(cells[i].outBytes);
            if (aclrtMemcpy(got.data(), got.size(), cells[i].dout, got.size(), ACL_MEMCPY_DEVICE_TO_HOST) != 0) continue;
            // ref 閲嶈
            std::vector<char> ref = slurp(cells[i].dir + "/ref.bin");
            size_t bad = 0;
            const int64_t* g = (const int64_t*)got.data();
            const int64_t* w = (const int64_t*)ref.data();
            size_t nw = ref.size() / 8;
            for (size_t j = 0; j < nw; ++j) if (g[j] != w[j]) ++bad;
            printf("VERIFY\t%s\t%s\t%zu/%zu\n", states[si].name, cells[i].tag, bad, nw);
        }
        for (auto& c : cells) {
            if (c.to) aclDestroyTensor(c.to); if (c.tpy) aclDestroyTensor(c.tpy);
            if (c.tpx) aclDestroyTensor(c.tpx); if (c.ty) aclDestroyTensor(c.ty);
            if (c.tx) aclDestroyTensor(c.tx);
            if (c.dx) aclrtFree(c.dx); if (c.dy) aclrtFree(c.dy);
            if (c.dpx) aclrtFree(c.dpx); if (c.dpy) aclrtFree(c.dpy); if (c.dout) aclrtFree(c.dout);
        }
    }
    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
