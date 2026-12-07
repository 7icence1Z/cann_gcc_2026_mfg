// v414-faith driver: same-lock multi-arm timing for N aclnn ops that differ by
// exactly one mechanism inside RadiusGridScan (A = verbatim v373 CORE).
//
//   driver <data_dir> <radius_tag> [rounds=10] [reps=30] [block_dim=0]
//
// Contract (data/statements.md L269): out is ONE (2, E) int64 tensor,
// E = M*max_num_neighbors; row 0 = query index, row 1 = reference index.
// Inputs: x (n,d), y (m,d), ptr_x (bx+1) int64, ptr_y (by+1) int64.
//
// Arms
//   A  = baseline (verbatim CORE)
//   B  = +1 idempotent CompareScalar per (query,tile)      [linearity 1]
//   C  = v417: PIPE_ALL barrier -> SetFlag/WaitFlag V_S
//   D  = v416: chunk NB 2048 -> 4096 (DD == 2 only)
//   E  = +2 idempotent CompareScalar                      [linearity 2]
//   F  = +4 idempotent CompareScalar                      [linearity 4]
//   G  = +1 idempotent GatherMask (prices the compaction block)
//
// Phase order per round is the mirror "ABCDEFGGFEDCBA", so every arm gets two
// blocks per round and any linear drift cancels to first order.
#include <acl/acl.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "aclnn_radius_faith_a.h"
#include "aclnn_radius_faith_b.h"
#include "aclnn_radius_faith_c.h"
#include "aclnn_radius_faith_d.h"
#include "aclnn_radius_faith_e.h"
#include "aclnn_radius_faith_f.h"
#include "aclnn_radius_faith_g.h"
#include "aclnn_radius_faith_h.h"
#include "aclnn_radius_faith_i.h"
#include "aclnn_radius_faith_j.h"

static const int NARM = 10;
static const char *AN[NARM] = {"A", "B", "C", "D", "E", "F", "G", "H", "I", "J"};
static const char *ORDER = "ABCDEFGHIJJIHGFEDCBA";

typedef aclnnStatus (*FnGetWs)(const aclTensor *, const aclTensor *, const aclTensor *,
                               const aclTensor *, double, int64_t, bool, int64_t,
                               const aclTensor *, uint64_t *, aclOpExecutor **);
typedef aclnnStatus (*FnRun)(void *, uint64_t, aclOpExecutor *, aclrtStream);

static void die(const char *m, int rc) {
    printf("FATAL %s rc=%d msg=%s\n", m, rc, aclGetRecentErrMsg());
    exit(2);
}
#define CK(x) do { int _r = (int)(x); if (_r != 0) die(#x, _r); } while (0)

static uint64_t fnv1a(const void *p, size_t n) {
    const uint8_t *b = (const uint8_t *)p;
    uint64_t h = 1469598103934665603ULL;
    for (size_t i = 0; i < n; ++i) { h ^= b[i]; h *= 1099511628211ULL; }
    return h;
}

static std::vector<char> read_file(const std::string &p) {
    std::ifstream f(p, std::ios::binary);
    if (!f) { printf("FATAL open %s\n", p.c_str()); exit(2); }
    std::vector<char> v((std::istreambuf_iterator<char>(f)),
                        std::istreambuf_iterator<char>());
    return v;
}

static bool read_file_opt(const std::string &p, std::vector<char> &out) {
    std::ifstream f(p, std::ios::binary);
    if (!f) { return false; }
    out.assign((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    return true;
}

static void write_file(const std::string &p, const void *d, size_t n) {
    std::ofstream f(p, std::ios::binary);
    if (!f) { return; }
    f.write((const char *)d, (std::streamsize)n);
}

static double median(std::vector<double> v) {
    if (v.empty()) { return 0.0; }
    std::sort(v.begin(), v.end());
    size_t n = v.size();
    return (n & 1) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

static double pct(std::vector<double> v, double q) {
    if (v.empty()) { return 0.0; }
    std::sort(v.begin(), v.end());
    size_t i = (size_t)(q * (double)(v.size() - 1));
    return v[i];
}

struct Meta {
    std::string name, dtype, rtag;
    int n, m, k, d;
    double r;
    bool fp16;
    std::vector<int64_t> px, py;
};

static Meta load_meta(const std::string &dir, const std::string &rtag) {
    std::vector<char> buf = read_file(dir + "/meta.txt");
    std::string s(buf.begin(), buf.end());
    Meta md;
    md.rtag = rtag;
    md.r = -1.0;
    md.n = md.m = md.k = md.d = 0;
    size_t pos = 0;
    while (pos < s.size()) {
        size_t e = s.find('\n', pos);
        if (e == std::string::npos) { e = s.size(); }
        std::string line = s.substr(pos, e - pos);
        pos = e + 1;
        char key[64] = {0};
        if (line.compare(0, 5, "name ") == 0) { md.name = line.substr(5); }
        else if (line.compare(0, 6, "dtype ") == 0) { md.dtype = line.substr(6); }
        else if (line.compare(0, 3, "px ") == 0 || line.compare(0, 3, "py ") == 0) {
            std::vector<int64_t> *dst = (line[1] == 'x') ? &md.px : &md.py;
            const char *c = line.c_str() + 3;
            char *endp = nullptr;
            while (*c) {
                long long v = strtoll(c, &endp, 10);
                if (endp == c) { break; }
                dst->push_back((int64_t)v);
                c = endp;
            }
        } else if (line.compare(0, 7, "radius ") == 0) {
            double rv = 0.0;
            if (sscanf(line.c_str() + 7, "%63s %lf", key, &rv) == 2) {
                if (rtag == key) { md.r = rv; }
            }
        } else {
            int iv = 0;
            if (sscanf(line.c_str(), "%63s %d", key, &iv) == 2) {
                if (!strcmp(key, "n")) md.n = iv;
                else if (!strcmp(key, "m")) md.m = iv;
                else if (!strcmp(key, "k")) md.k = iv;
                else if (!strcmp(key, "d")) md.d = iv;
            }
        }
    }
    md.fp16 = (md.dtype == "float16");
    if (md.r < 0.0) { printf("FATAL radius tag %s not in meta\n", rtag.c_str()); exit(2); }
    if (md.px.empty()) { md.px.push_back(0); md.px.push_back(md.n); }
    if (md.py.empty()) { md.py.push_back(0); md.py.push_back(md.m); }
    if (md.px.back() != md.n || md.py.back() != md.m) {
        printf("FATAL ptr end != n/m (%lld/%d, %lld/%d)\n", (long long)md.px.back(), md.n,
               (long long)md.py.back(), md.m);
        exit(2);
    }
    return md;
}

int main(int argc, char **argv) {
    if (argc < 3) {
        printf("usage: %s <data_dir> <radius_tag> [rounds] [reps] [block_dim]\n", argv[0]);
        return 1;
    }
    const std::string dir = argv[1];
    const std::string rtag = argv[2];
    const int rounds = (argc > 3) ? atoi(argv[3]) : 10;
    const int reps = (argc > 4) ? atoi(argv[4]) : 30;
    const int64_t bd = (argc > 5) ? (int64_t)atoi(argv[5]) : 0;
    Meta md = load_meta(dir, rtag);
    const int64_t bx = (int64_t)md.px.size() - 1;
    const int64_t by = (int64_t)md.py.size() - 1;

    CK(aclInit(nullptr));
    int dev = -1;
    for (int i = 0; i < 8; ++i) {
        if (aclrtSetDevice(i) == ACL_ERROR_NONE) { dev = i; break; }
    }
    if (dev < 0) { die("no device", 0); }
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));

    const size_t esz = md.fp16 ? 2 : 4;
    const size_t xbytes = (size_t)md.n * md.d * esz;
    const size_t ybytes = (size_t)md.m * md.d * esz;
    const size_t e = (size_t)md.m * md.k;
    const size_t obytes = 2 * e * 8;   // out (2, E) int64
    const size_t pxbytes = md.px.size() * 8;
    const size_t pybytes = md.py.size() * 8;

    std::vector<char> hx = read_file(dir + "/x.bin");
    std::vector<char> hy = read_file(dir + "/y.bin");
    if (hx.size() != xbytes || hy.size() != ybytes) {
        printf("FATAL size x %zu/%zu y %zu/%zu\n", hx.size(), xbytes, hy.size(), ybytes);
        return 2;
    }
    // ref is optional: a multi-batch cell has no numpy golden yet -> bad = -1 and
    // the arms are still checked against each other by hash.
    std::vector<char> href;
    const bool have_ref = read_file_opt(dir + "/ref_" + rtag + ".bin", href) &&
                          href.size() == obytes;
    if (have_ref) {
        printf("ref %zu B\n", href.size());
    } else {
        printf("ref absent -> bad=-1 (cross-arm hash only)\n");
    }
    const int64_t *ref = have_ref ? (const int64_t *)href.data() : nullptr;

    void *dx = nullptr, *dy = nullptr, *dpx = nullptr, *dpy = nullptr;
    CK(aclrtMalloc(&dx, xbytes, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dy, ybytes, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dpx, pxbytes, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dpy, pybytes, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMemcpy(dx, xbytes, hx.data(), xbytes, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dy, ybytes, hy.data(), ybytes, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dpx, pxbytes, md.px.data(), pxbytes, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dpy, pybytes, md.py.data(), pybytes, ACL_MEMCPY_HOST_TO_DEVICE));

    aclDataType adt = md.fp16 ? ACL_FLOAT16 : ACL_FLOAT;
    int64_t xdim[2] = {md.n, md.d};
    int64_t ydim[2] = {md.m, md.d};
    int64_t odim[2] = {2, (int64_t)e};
    int64_t pxdim[1] = {(int64_t)md.px.size()};
    int64_t pydim[1] = {(int64_t)md.py.size()};
    aclTensor *tx = aclCreateTensor(xdim, 2, adt, nullptr, 0, ACL_FORMAT_ND, xdim, 2, dx);
    aclTensor *ty = aclCreateTensor(ydim, 2, adt, nullptr, 0, ACL_FORMAT_ND, ydim, 2, dy);
    aclTensor *tpx = aclCreateTensor(pxdim, 1, ACL_INT64, nullptr, 0, ACL_FORMAT_ND, pxdim, 1,
                                     dpx);
    aclTensor *tpy = aclCreateTensor(pydim, 1, ACL_INT64, nullptr, 0, ACL_FORMAT_ND, pydim, 1,
                                     dpy);
    if (!tx || !ty || !tpx || !tpy) { die("aclCreateTensor", 0); }

    FnGetWs GWS[NARM] = {aclnnRadiusFaithAGetWorkspaceSize,
                         aclnnRadiusFaithBGetWorkspaceSize,
                         aclnnRadiusFaithCGetWorkspaceSize,
                         aclnnRadiusFaithDGetWorkspaceSize,
                         aclnnRadiusFaithEGetWorkspaceSize,
                         aclnnRadiusFaithFGetWorkspaceSize,
                         aclnnRadiusFaithGGetWorkspaceSize,
                         aclnnRadiusFaithHGetWorkspaceSize,
                         aclnnRadiusFaithIGetWorkspaceSize,
                         aclnnRadiusFaithJGetWorkspaceSize};
    FnRun RUN[NARM] = {aclnnRadiusFaithA, aclnnRadiusFaithB, aclnnRadiusFaithC,
                       aclnnRadiusFaithD, aclnnRadiusFaithE, aclnnRadiusFaithF,
                       aclnnRadiusFaithG, aclnnRadiusFaithH, aclnnRadiusFaithI,
                       aclnnRadiusFaithJ};

    aclTensor *tout[NARM] = {nullptr};
    void *dout[NARM] = {nullptr};
    uint64_t wsz[NARM] = {0};
    aclOpExecutor *ex[NARM] = {nullptr};
    void *wsp[NARM] = {nullptr};
    for (int a = 0; a < NARM; ++a) {
        CK(aclrtMalloc(&dout[a], obytes, ACL_MEM_MALLOC_HUGE_FIRST));
        CK(aclrtMemset(dout[a], obytes, 0, obytes));
        tout[a] = aclCreateTensor(odim, 2, ACL_INT64, nullptr, 0, ACL_FORMAT_ND, odim, 2,
                                  dout[a]);
        if (!tout[a]) { die("aclCreateTensor out", 0); }
        int rc = (int)GWS[a](tx, ty, tpx, tpy, md.r, (int64_t)md.k, false, bd, tout[a],
                             &wsz[a], &ex[a]);
        printf("WS arm=%s rc=%d ws=%llu bd=%lld\n", AN[a], rc,
               (unsigned long long)wsz[a], (long long)bd);
        if (rc != 0) { die("GetWorkspaceSize", rc); }
        if (wsz[a]) { CK(aclrtMalloc(&wsp[a], wsz[a], ACL_MEM_MALLOC_HUGE_FIRST)); }
        for (int w = 0; w < 10; ++w) {
            rc = (int)RUN[a](wsp[a], wsz[a], ex[a], stream);
            if (rc != 0) { die("warm run", rc); }
        }
        CK(aclrtSynchronizeStream(stream));
    }

    aclrtEvent e0 = nullptr, e1 = nullptr;
    CK(aclrtCreateEvent(&e0));
    CK(aclrtCreateEvent(&e1));

    std::vector<double> samples[NARM];
    uint64_t hash[NARM] = {0}, hash0[NARM] = {0};
    long bad[NARM] = {-1, -1, -1, -1, -1, -1, -1, -1, -1, -1};
    bool captured[NARM] = {false};

    const int nph = (int)strlen(ORDER);
    for (int rd = 0; rd < rounds; ++rd) {
        for (int ph = 0; ph < nph; ++ph) {
            const char c = ORDER[ph];
            const int a = (int)(c - 'A');   // ORDER is "ABCDEFGGFEDCBA"
            std::vector<double> blk;
            blk.reserve((size_t)reps);
            for (int rp = 0; rp < reps; ++rp) {
                CK(aclrtSynchronizeStream(stream));
                CK(aclrtRecordEvent(e0, stream));
                int rc = (int)RUN[a](wsp[a], wsz[a], ex[a], stream);
                if (rc != 0) { die("run", rc); }
                CK(aclrtRecordEvent(e1, stream));
                CK(aclrtSynchronizeStream(stream));
                float ms = 0.0f;
                CK(aclrtEventElapsedTime(&ms, e0, e1));
                blk.push_back((double)ms * 1000.0);
            }
            for (double v : blk) { samples[a].push_back(v); }

            std::vector<int64_t> h(2 * e);
            CK(aclrtMemcpy(h.data(), obytes, dout[a], obytes, ACL_MEMCPY_DEVICE_TO_HOST));
            hash[a] = fnv1a(h.data(), obytes);
            if (!captured[a]) {
                long b = -1;
                if (ref != nullptr) {
                    b = 0;
                    for (size_t i = 0; i < 2 * e; ++i) {
                        if (h[i] != ref[i]) { ++b; }
                    }
                }
                bad[a] = b;
                hash0[a] = hash[a];
                captured[a] = true;
                write_file(dir + "/cap_" + AN[a] + "_out.bin", h.data(), obytes);
                printf("CAP arm=%s h=%016llx bad=%ld\n", AN[a],
                       (unsigned long long)hash[a], bad[a]);
                fflush(stdout);
            }
        }
        printf("ROUNDMED rd=%d", rd);
        for (int a = 0; a < NARM; ++a) {
            printf(" %s=%.3f", AN[a], median(samples[a]));
        }
        printf("\n");
        fflush(stdout);
    }

    printf("RESULT ds=%s rtag=%s n=%d m=%d k=%d d=%d fp16=%d bx=%lld by=%lld r=%.17g "
           "bd=%lld arms=%s",
           md.name.c_str(), rtag.c_str(), md.n, md.m, md.k, md.d, (int)md.fp16,
           (long long)bx, (long long)by, md.r, (long long)bd, ORDER);
    const double mA = median(samples[0]);
    for (int a = 0; a < NARM; ++a) {
        const double mm = median(samples[a]);
        const double mn = *std::min_element(samples[a].begin(), samples[a].end());
        printf(" med%c=%.3f min%c=%.3f p10%c=%.3f p90%c=%.3f n%c=%zu r%c=%.5f"
               " h%c=%016llx h0%c=%016llx bad%c=%ld",
               AN[a][0], mm, AN[a][0], mn, AN[a][0], pct(samples[a], 0.10),
               AN[a][0], pct(samples[a], 0.90), AN[a][0], samples[a].size(),
               AN[a][0], (mA > 0 ? mm / mA : 0.0),
               AN[a][0], (unsigned long long)hash[a],
               AN[a][0], (unsigned long long)hash0[a], AN[a][0], bad[a]);
    }
    printf(" rc=0\n");

    {
        std::ofstream f(dir + "/timing_" + rtag + ".csv");
        if (f) {
            f << "arm,us\n";
            for (int a = 0; a < NARM; ++a) {
                for (double v : samples[a]) { f << AN[a] << "," << v << "\n"; }
            }
        }
    }

    aclDestroyTensor(tx); aclDestroyTensor(ty);
    aclDestroyTensor(tpx); aclDestroyTensor(tpy);
    for (int a = 0; a < NARM; ++a) {
        if (tout[a]) { aclDestroyTensor(tout[a]); }
        if (ex[a]) { aclDestroyAclOpExecutor(ex[a]); }
        if (wsp[a]) { aclrtFree(wsp[a]); }
        aclrtFree(dout[a]);
    }
    aclrtFree(dx); aclrtFree(dy); aclrtFree(dpx); aclrtFree(dpy);
    aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
    aclrtDestroyStream(stream);
    aclrtResetDevice(dev);
    aclFinalize();
    return 0;
}
