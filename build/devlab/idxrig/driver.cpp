// idxrig driver: same-lock paired A/B timing of ONE aclnn op whose behaviour is
// selected by the `par` int32 input.  Every cell is timed immediately next to
// the BASE cell (mode 0, prologue only) and alternating order, so the reported
// number is the median of (cell - base) pair differences -- drift cancels to
// first order and absolute values (which drift +-2x between probes) never enter
// a verdict.
//
//   driver <data_dir> [rounds=10] [reps=20]
//
// data_dir holds x.bin (n,2) fp32 AoS and xs.bin (2,n) fp32 SoA (x plane, y plane).
#include <acl/acl.h>
#include <chrono>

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

#include "aclnn_idx_rig.h"

typedef aclnnStatus (*FnGetWs)(const aclTensor *, const aclTensor *, const aclTensor *,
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

static double median(std::vector<double> v) {
    if (v.empty()) { return 0.0; }
    std::sort(v.begin(), v.end());
    size_t n = v.size();
    return (n & 1) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

struct Cell {
    const char *name;
    int32_t mode;
    int32_t nq;
};

// cell 0 is BASE; the rest are the probes.
static const Cell CELLS[] = {
    {"BASE", 0, 1},
    {"I1", 1, 64},     // AoS + de-interleave Gather + 5-pass + CS + GatherMask
    {"I2", 2, 64},     // I1 minus GatherMask
    {"I3", 3, 64},     // SoA, 5-pass + CS + GatherMask
    {"I4", 4, 64},     // I3 minus GatherMask
    {"I5", 5, 512},    // 5-pass only
    {"I6", 6, 512},    // one in-place Mul per block
    {"I7", 7, 64},     // I3 with block reuse (load once, nq queries inside)
    {"I8", 8, 512},    // GatherMask alone
    {"I9", 9, 512},    // CompareScalar alone
    {"I3x16", 3, 16},  // linearity 1x for the SoA+GM arm
    {"I5x4096", 5, 4096},  // long-kernel sanity: if THIS does not move, the
                           // instrument is broken, not the loop
    // ---- in-kernel SYS_CNT rig (20 min slot): core cycles per unit ----
    {"K10_I1c", 10, 1},     // I1 (AoS+deint+5+CS+GM) WITH consumer
    {"K11_I1n", 11, 1},     // I1 WITHOUT consumer  <-- DCE control
    {"K12_I4c", 12, 1},     // I4 (SoA, no deint, no GM) WITH consumer
    {"K13_I4n", 13, 1},     // I4 WITHOUT consumer  <-- DCE control
    // ---- tick clock calibration: same I1 unit, M at two very different scales ----
    {"K14a_20k", 14, 20000},
    {"K14b_200k", 14, 200000},
};
static const int NC = (int)(sizeof(CELLS) / sizeof(CELLS[0]));
static const int BASE = 0;

int main(int argc, char **argv) {
    if (argc < 2) {
        printf("usage: %s <data_dir> [rounds=10] [reps=20]\n", argv[0]);
        return 1;
    }
    const std::string dir = argv[1];
    const int rounds = (argc > 2) ? atoi(argv[2]) : 10;
    const int reps = (argc > 3) ? atoi(argv[3]) : 20;

    std::vector<char> hx = read_file(dir + "/x.bin");
    std::vector<char> hxs = read_file(dir + "/xs.bin");
    const size_t n = (size_t)hx.size() / 8;          // (n,2) fp32
    if (hxs.size() != (size_t)2 * n * 4) { printf("FATAL xs %zu\n", hxs.size()); return 2; }
    const int64_t nb = (int64_t)((n + 2047) / 2048);
    printf("DATA n=%zu nb=%lld d=%d\n", n, (long long)nb, 2);
    fflush(stdout);

    // host reference for out[0] (the semantic digest of 64 sampled points)
    const float *fx = (const float *)hx.data();
    uint32_t acc = 0u;
    for (uint32_t e = 0; e < 64u; ++e) {
        const float v0 = fx[e * 64u];
        const float v1 = fx[e * 64u + 1u];
        acc = acc * 31u + (uint32_t)(int32_t)(v0 * 1000.0f);
        acc = acc * 31u + (uint32_t)(int32_t)(v1 * 1000.0f);
    }
    printf("REF acc=%u\n", acc);

    CK(aclInit(nullptr));
    int dev = -1;
    for (int i = 0; i < 8; ++i) {
        if (aclrtSetDevice(i) == ACL_ERROR_NONE) { dev = i; break; }
    }
    if (dev < 0) { die("no device", 0); }
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));

    void *dx = nullptr, *dxs = nullptr;
    CK(aclrtMalloc(&dx, hx.size(), ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dxs, hxs.size(), ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMemcpy(dx, hx.size(), hx.data(), hx.size(), ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dxs, hxs.size(), hxs.data(), hxs.size(), ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t xdim[2] = {(int64_t)n, 2};
    int64_t xsdim[2] = {2, (int64_t)n};
    int64_t pdim[1] = {8};
    int64_t odim[1] = {16};
    aclTensor *tx = aclCreateTensor(xdim, 2, ACL_FLOAT, nullptr, 0, ACL_FORMAT_ND, xdim, 2, dx);
    aclTensor *txs = aclCreateTensor(xsdim, 2, ACL_FLOAT, nullptr, 0, ACL_FORMAT_ND, xsdim, 2,
                                     dxs);
    if (!tx || !txs) { die("aclCreateTensor in", 0); }

    aclTensor *tpar[NC] = {nullptr};
    void *dpar[NC] = {nullptr};
    aclTensor *tout[NC] = {nullptr};
    void *dout[NC] = {nullptr};
    uint64_t wsz[NC] = {0};
    aclOpExecutor *ex[NC] = {nullptr};
    void *wsp[NC] = {nullptr};
    for (int c = 0; c < NC; ++c) {
        int32_t hpar[8] = {CELLS[c].mode, CELLS[c].nq, 0, 0, 0, 0, 0, 0};
        CK(aclrtMalloc(&dpar[c], 32, ACL_MEM_MALLOC_HUGE_FIRST));
        CK(aclrtMemcpy(dpar[c], 32, hpar, 32, ACL_MEMCPY_HOST_TO_DEVICE));
        tpar[c] = aclCreateTensor(pdim, 1, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, pdim, 1,
                                  dpar[c]);
        CK(aclrtMalloc(&dout[c], 64, ACL_MEM_MALLOC_HUGE_FIRST));
        CK(aclrtMemset(dout[c], 64, 0, 64));
        tout[c] = aclCreateTensor(odim, 1, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, odim, 1,
                                  dout[c]);
        if (!tpar[c] || !tout[c]) { die("aclCreateTensor cell", 0); }
        int rc = (int)aclnnIdxRigGetWorkspaceSize(tx, txs, tpar[c], tout[c], &wsz[c], &ex[c]);
        if (rc != 0) { die("GetWorkspaceSize", rc); }
        if (wsz[c]) { CK(aclrtMalloc(&wsp[c], wsz[c], ACL_MEM_MALLOC_HUGE_FIRST)); }
        for (int w = 0; w < 5; ++w) {
            rc = (int)aclnnIdxRig(wsp[c], wsz[c], ex[c], stream);
            if (rc != 0) { die("warm run", rc); }
        }
        CK(aclrtSynchronizeStream(stream));
        int32_t h0[16] = {0};
        CK(aclrtMemcpy(h0, 64, dout[c], 64, ACL_MEMCPY_DEVICE_TO_HOST));
        printf("WS cell=%s mode=%d nq=%d ws=%llu acc=%d stamp=%d nb=%d"
               " perf=%d c1=%d c100=%d res=%d\n", CELLS[c].name,
               CELLS[c].mode, CELLS[c].nq, (unsigned long long)wsz[c], h0[0], h0[8], h0[3],
               h0[9], h0[10], h0[11], h0[12]);
        fflush(stdout);
    }

    aclrtEvent e0 = nullptr, e1 = nullptr;
    CK(aclrtCreateEvent(&e0));
    CK(aclrtCreateEvent(&e1));

    std::vector<double> tc[NC], tb[NC], td[NC], wc[NC], wb[NC], wd[NC];
    uint64_t hsem[NC] = {0};
    long bad[NC] = {0};

    // one timing sample: returns us for cell index c (event window) and also
    // reports the wall time of (sync+launch+sync) in *wall -- if wall >> event the
    // device work is happening outside the event window and only wall is usable.
    double last_wall = 0.0;
    auto sample = [&](int c) -> double {
        CK(aclrtSynchronizeStream(stream));
        const auto t0 = std::chrono::steady_clock::now();
        CK(aclrtRecordEvent(e0, stream));
        int rc = (int)aclnnIdxRig(wsp[c], wsz[c], ex[c], stream);
        if (rc != 0) { die("run", rc); }
        CK(aclrtRecordEvent(e1, stream));
        CK(aclrtSynchronizeStream(stream));
        const auto t1 = std::chrono::steady_clock::now();
        last_wall = std::chrono::duration<double, std::micro>(t1 - t0).count();
        float ms = 0.0f;
        CK(aclrtEventElapsedTime(&ms, e0, e1));
        return (double)ms * 1000.0;
    };

    for (int rd = 0; rd < rounds; ++rd) {
        for (int rp = 0; rp < reps; ++rp) {
            for (int c = 1; c < NC; ++c) {
                const bool cell_first = ((rd + rp + c) & 1) != 0;
                double a, b, wa, wbv;
                if (cell_first) { a = sample(c); wa = last_wall;
                                  b = sample(BASE); wbv = last_wall; }
                else            { b = sample(BASE); wbv = last_wall;
                                  a = sample(c); wa = last_wall; }
                tc[c].push_back(a);
                tb[c].push_back(b);
                td[c].push_back(a - b);
                wc[c].push_back(wa);
                wb[c].push_back(wbv);
                wd[c].push_back(wa - wbv);
            }
        }
        printf("ROUND rd=%d", rd);
        for (int c = 1; c < NC; ++c) { printf(" %s=%.1f", CELLS[c].name, median(td[c])); }
        printf("\n");
        fflush(stdout);
    }

    // semantic equality: out[0..7] of every cell must match BASE bit for bit
    for (int c = 0; c < NC; ++c) {
        int32_t h0[16] = {0};
        CK(aclrtMemcpy(h0, 64, dout[c], 64, ACL_MEMCPY_DEVICE_TO_HOST));
        hsem[c] = fnv1a(h0, 32);
        if (c == 0) { bad[c] = (h0[0] == (int32_t)acc) ? 0 : 1; }
        else { bad[c] = (hsem[c] == hsem[BASE]) ? 0 : 1; }
        if (c != BASE && h0[8] == 0) { bad[c] += 100; }   // probe produced no stamp
    }

    printf("RESULT n=%zu nb=%lld rounds=%d reps=%d\n", n, (long long)nb, rounds, reps);
    printf("cell,mode,nq,med_cell_us,med_base_us,med_dus,cyc_per_unit,cyc_per_pt,"
           "units,hash,bad,stamp,wall_cell_us,wall_base_us,wall_dus,wcyc_per_unit,"
           "wcyc_per_pt\n");
    for (int c = 0; c < NC; ++c) {
        int32_t h0[16] = {0};
        CK(aclrtMemcpy(h0, 64, dout[c], 64, ACL_MEMCPY_DEVICE_TO_HOST));
        const double d = median(td[c]);
        const double units = (c == BASE) ? 1.0 : (double)CELLS[c].nq * (double)nb;
        const double cyc = d * 1.9e3;               // us * 1.9 GHz
        printf("%s,%d,%d,%.3f,%.3f,%.3f,%.2f,%.5f,%.0f,%016llx,%ld,%d,"
               "%.3f,%.3f,%.3f,%.2f,%.5f\n", CELLS[c].name,
               CELLS[c].mode, CELLS[c].nq, median(tc[c]), median(tb[c]), d,
               (c == BASE) ? 0.0 : cyc / units, (c == BASE) ? 0.0 : cyc / (units * 2048.0),
               units, (unsigned long long)hsem[c], bad[c], h0[8],
               median(wc[c]), median(wb[c]), median(wd[c]),
               (c == BASE) ? 0.0 : median(wd[c]) * 1.9e3 / units,
               (c == BASE) ? 0.0 : median(wd[c]) * 1.9e3 / (units * 2048.0));
    }
    fflush(stdout);
    return 0;
}
