// driver_bf16.cpp -- verify fp32, fp16, and bf16 (ACL_BF16) on 910B2
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <vector>
#include <fstream>
#include <iterator>
#include <dlfcn.h>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_radius.h"

static std::vector<char> slurp(const char* p) {
    std::ifstream in(p, std::ios::binary);
    if (!in) { fprintf(stderr, "MISSING %s\n", p); exit(9); }
    return std::vector<char>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

int main(int argc, char** argv) {
    if (argc < 9) { printf("usage: driver_bf16 m K n D r bindir fp32|fp16|bf16 ign [out_off]\n"); return 2; }
    long m = atol(argv[1]), K = atol(argv[2]), n = atol(argv[3]), D = atol(argv[4]);
    double r = atof(argv[5]);
    const char* bindir = argv[6];
    const char* dt = argv[7];
    bool ign = (atoi(argv[8]) != 0);
    long out_off = (argc > 9) ? atol(argv[9]) : 0;
    aclDataType adt = ACL_FLOAT;
    if (strcmp(dt, "fp16") == 0) adt = ACL_FLOAT16;
    else if (strcmp(dt, "bf16") == 0) adt = ACL_BF16;

    char p[512];
    snprintf(p, sizeof p, "%s/x.bin", bindir); auto bx = slurp(p);
    snprintf(p, sizeof p, "%s/y.bin", bindir); auto by = slurp(p);
    snprintf(p, sizeof p, "%s/ptrx.bin", bindir); auto bpx = slurp(p);
    snprintf(p, sizeof p, "%s/ptry.bin", bindir); auto bpy = slurp(p);
    snprintf(p, sizeof p, "%s/ref.bin", bindir); auto bref = slurp(p);

    int rc = (int)aclInit(nullptr);
    if (rc == 0) rc = (int)aclrtSetDevice(0);
    aclrtStream stream = nullptr;
    if (rc == 0) rc = (int)aclrtCreateStream(&stream);
    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr, *dout = nullptr;
    if (rc == 0) rc = (int)aclrtMalloc(&dx, bx.size() > 0 ? bx.size() : 64, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dy, by.size() > 0 ? by.size() : 64, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpx, bpx.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclrtMalloc(&dpy, bpy.size(), ACL_MEM_MALLOC_HUGE_FIRST);
    size_t out_bytes = bref.size() + 8192u + (size_t)out_off;
    if (rc == 0) rc = (int)aclrtMalloc(&dout, out_bytes, ACL_MEM_MALLOC_HUGE_FIRST);
    char* outp = (char*)dout + out_off;
    if (rc == 0 && !bx.empty()) rc = (int)aclrtMemcpy(dx, bx.size(), bx.data(), bx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0 && !by.empty()) rc = (int)aclrtMemcpy(dy, by.size(), by.data(), by.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpx, bpx.size(), bpx.data(), bpx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
    if (rc == 0) rc = (int)aclrtMemcpy(dpy, bpy.size(), bpy.data(), bpy.size(), ACL_MEMCPY_HOST_TO_DEVICE);

    long np = (long)bpx.size() / 8;
    long nq = (long)bpy.size() / 8;
    int64_t xd[2] = {n, D}, xs[2] = {D, 1};
    int64_t yd[2] = {m, D}, ys[2] = {D, 1};
    int64_t pd[1] = {np}, ps[1] = {1};
    int64_t qd[1] = {nq}, qs[1] = {1};
    int64_t od[2] = {2, m * K}, os[2] = {m * K, 1};
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    if (rc == 0) {
        tx  = aclCreateTensor(xd, 2, adt, xs, 0, ACL_FORMAT_ND, xd, 2, dx);
        ty  = aclCreateTensor(yd, 2, adt, ys, 0, ACL_FORMAT_ND, yd, 2, dy);
        tpx = aclCreateTensor(pd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pd, 1, dpx);
        tpy = aclCreateTensor(qd, 1, ACL_INT64, qs, 0, ACL_FORMAT_ND, qd, 1, dpy);
        to  = aclCreateTensor(od, 2, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 2, outp);
        if (!tx || !ty || !tpx || !tpy || !to) rc = -1;
    }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, ign, to, &wsSize, &exec);
    void* ws = nullptr;
    if (rc == 0 && wsSize > 0) rc = (int)aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc == 0) rc = (int)aclnnRadius(ws, wsSize, exec, stream);
    if (rc == 0) rc = (int)aclrtSynchronizeStream(stream);

    long mism = -1;
    if (rc == 0) {
        std::vector<int64_t> got(2 * m * K, -999);
        if (bref.size() > 0) {
            rc = (int)aclrtMemcpy(got.data(), bref.size(), outp, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        }
        const int64_t* refp = reinterpret_cast<const int64_t*>(bref.data());
        mism = 0;
        for (long idx = 0; idx < 2 * m * K; ++idx) {
            if (got[idx] != refp[idx]) {
                if (mism < 5) printf("  MISM idx=%ld got=%lld ref=%lld\n", idx, (long long)got[idx], (long long)refp[idx]);
                ++mism;
            }
        }
    }
    printf("CASE %s dt=%s D=%ld m=%ld n=%ld K=%ld r=%g ign=%d off=%ld rc=%d ws=%llu mism=%ld\n",
           bindir, dt, D, m, n, K, r, (int)ign, out_off, rc, (unsigned long long)wsSize, mism);
    return (rc == 0 && mism == 0) ? 0 : 1;
}
