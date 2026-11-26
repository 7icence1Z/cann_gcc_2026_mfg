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

int main(int argc, char** argv)
{
    if (argc < 9) { printf("usage: driver2 m K n D r reps bindir fp32|fp16\n"); return 2; }
    long m = atol(argv[1]), K = atol(argv[2]), n = atol(argv[3]), D = atol(argv[4]);
    double r = atof(argv[5]);
    int reps = atoi(argv[6]);
    const char* bindir = argv[7];
    bool h16 = (strcmp(argv[8], "fp16") == 0);
    aclDataType adt = h16 ? ACL_FLOAT16 : ACL_FLOAT;

    Dl_info di;
    const char* solib = "?";
    if (dladdr((void*)&aclnnRadius, &di) && di.dli_fname) solib = di.dli_fname;
    printf("VARIANT=%s MD5=%s\n", getenv("VAR_NAME") ? getenv("VAR_NAME") : "?",
           getenv("VAR_MD5") ? getenv("VAR_MD5") : "?");
    printf("LIB aclnnRadius from %s\n", solib);
    printf("shape m=%ld K=%ld n=%ld D=%ld r=%g reps=%d dtype=%s\n", m, K, n, D, r, reps, argv[8]);

    char p[512]; std::vector<char> bx, by, bpx, bpy, bref;
    snprintf(p, sizeof p, "%s/x.bin", bindir);    bx  = slurp(p);
    snprintf(p, sizeof p, "%s/y.bin", bindir);    by  = slurp(p);
    snprintf(p, sizeof p, "%s/ptrx.bin", bindir); bpx = slurp(p);
    snprintf(p, sizeof p, "%s/ptry.bin", bindir); bpy = slurp(p);
    snprintf(p, sizeof p, "%s/ref.bin", bindir);  bref = slurp(p);

    long viewX=bpx.size()/8,viewY=bpy.size()/8;
    int layout=argc>10 ? atoi(argv[10]) : 0;
    int pstride=layout==2 ? 2 : 1;
    auto pad=[&](std::vector<char>& buf,long size) {
        if (!layout) return;
        auto src=buf; buf.assign(8*(pstride*size+4),0);
        for(long i=0;i<size;++i) memcpy(buf.data()+8*i*pstride,src.data()+8*i,8);
    };
    pad(bpx,viewX); pad(bpy,viewY);
    printf("view ptr=%ld,%ld physical=%zu,%zu stride=%d out=[2,%ld]\n",viewX,viewY,bpx.size()/8,bpy.size()/8,pstride,m*K);
    int pointLayout=argc>11 ? atoi(argv[11]) : 0;
    int off=pointLayout==1 ? 8 : 0;
    int pitch=pointLayout==2 ? D+1 : D;
    bool trans=pointLayout==3;
    size_t elem=h16?2:4;
    auto pack=[&](std::vector<char>& v,long rows) {
        auto orig=v; v.assign(elem*(off+rows*pitch),0);
        for(long i=0;i<rows;++i) for(long d=0;d<D;++d) {
            long idx=off+(trans ? d*rows+i : i*pitch+d);
            memcpy(v.data()+elem*idx, orig.data()+elem*(i*D+d), elem);
        }
    };
    pack(bx,n); pack(by,m);
    printf("point_layout=%d offset=%d pitch=%d trans=%d\n",pointLayout,off,pitch,(int)trans);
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

    int64_t xd[2] = {n, D}, xs[2] = {trans?1:pitch, trans?n:1}, xstore[1] = {off+n*pitch};
    int64_t yd[2] = {m, D}, ys[2] = {trans?1:pitch, trans?m:1}, ystore[1] = {off+m*pitch};
    int64_t pd[1]={viewX},pyd[1]={viewY},ps[1]={pstride};
    int64_t sx[1]={(int64_t)bpx.size()/8},sy[1]={(int64_t)bpy.size()/8};
    int64_t od[2]={2,m*K},os[2]={m*K,1};
    aclTensor *tx = nullptr, *ty = nullptr, *tpx = nullptr, *tpy = nullptr, *to = nullptr;
    if (rc == 0) {
        tx  = aclCreateTensor(xd, 2, adt, xs, off, ACL_FORMAT_ND, pointLayout?xstore:xd, pointLayout?1:2, dx);
        ty  = aclCreateTensor(yd, 2, adt, ys, off, ACL_FORMAT_ND, pointLayout?ystore:yd, pointLayout?1:2, dy);
        tpx = aclCreateTensor(pd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, sx, 1, dpx);
        tpy = aclCreateTensor(pyd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, sy, 1, dpy);
        to  = aclCreateTensor(od, 2, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 2, dout);
        if (!tx || !ty || !tpx || !tpy || !to) rc = -1;
    }

    uint64_t wsSize = 0;
    aclOpExecutor* exec = nullptr;
    if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, argc>9 && atoi(argv[9])!=0, to, &wsSize, &exec);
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
        aclrtCreateEvent(&e0); aclrtCreateEvent(&e1);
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
        aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
    }
    int bad = -1, ncmp = 0;
    if (call_rc == 0) {
        std::vector<char> got(bref.size());
        int mr = (int)aclrtMemcpy(got.data(), bref.size(), dout, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        if (mr == 0) {
            const int64_t* g = (const int64_t*)got.data();
            const int64_t* e = (const int64_t*)bref.data();
            ncmp = (int)(bref.size() / 8); bad = 0;
            for (int i = 0; i < ncmp; ++i) if (g[i] != e[i]) {
                if (bad < 10) printf("MM i=%d slot=%d row=%d got=%lld want=%lld\n",
                                     i, i % (int)(K), (i / (int)(K)) >= (int)m ? 1 : 0,
                                     (long long)g[i], (long long)e[i]);
                ++bad;
            }
            const char* ob = getenv("OUTBIN");
            if (ob) { FILE* f = fopen(ob, "wb"); if (f) { fwrite(got.data(), 1, got.size(), f); fclose(f); } }
        } else call_rc = mr;
    }
    printf("RUN rc=%d verify=%s mismatches=%d/%d\n", call_rc,
           (call_rc == 0 ? (bad == 0 ? "PASS" : "FAIL") : "SKIP"), bad, ncmp);
    if (call_rc != 0) {
        const char* msg = aclGetRecentErrMsg();
        if (msg && msg[0]) { printf("MSG: %.400s\n", msg); }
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


