// hbm driver -- launches one aclnn op (HbmStream) per cell and reads back the
// in-kernel GetSystemCycle() numbers.  No aclrt event pair (blind on this box:
// constant 102.7 us for every cell) and no wall clock (swamped by aclnn init).
//
//   driver [rounds=3] [reps=10] [bufMiB=1024]
//
// Every cell moves `totalMB` megabytes; the per-block slice is computed in the
// kernel as totalMB / GetBlockNum(), so the traffic is identical no matter what
// the launched block count turns out to be.
#include <acl/acl.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "aclnn_hbm_stream.h"

static void die(const char *m, int rc) {
    printf("FATAL %s rc=%d msg=%s\n", m, rc, aclGetRecentErrMsg());
    exit(2);
}
#define CK(x) do { int _r = (int)(x); if (_r != 0) die(#x, _r); } while (0)

static double median(std::vector<double> v) {
    if (v.empty()) { return 0.0; }
    std::sort(v.begin(), v.end());
    const size_t n = v.size();
    return (n & 1) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

struct Cell {
    const char *name;
    int32_t mode;
    int64_t totalMB;
    int32_t chunkKB;
};
// mode 0 = UB->GM write, 1 = write+read back, 2 = loop only (DCE control),
// 3 = GM->UB read + fold, 4 = GM->UB read, consumer removed (read DCE control)
static const Cell CELLS[] = {
    {"L2W",   0,    4, 32},   // 4 MiB   -> L2 resident, the fixpipe rig's regime
    {"H1W",   0,  256, 32},   // 256 MiB -> bigger than L2 (192 MiB)
    {"H2W",   0, 1024, 32},   // 1 GiB   -> pure HBM
    {"H1L",   2,  256, 32},   // DCE control for H1W (no DMA)
    {"H2L",   2, 1024, 32},
    {"H1R",   3,  256, 32},   // read + live consumer
    {"H2R",   3, 1024, 32},
    {"H1Rn",  4,  256, 32},   // read, consumer removed
    {"H2Rn",  4, 1024, 32},
    {"H1W16", 0,  256, 16},   // chunk-size sensitivity
    {"H1W64", 0,  256, 64},
    {"H2WR",  1, 1024, 32},   // round trip: write then read the same slice
};
static const int NC = (int)(sizeof(CELLS) / sizeof(CELLS[0]));
static const int32_t ROW = 16;
static const int64_t OUT_N = 4096;

int main(int argc, char **argv) {
    const int rounds = (argc > 1) ? atoi(argv[1]) : 3;
    const int reps = (argc > 2) ? atoi(argv[2]) : 10;
    const int bufMiB = (argc > 3) ? atoi(argv[3]) : 1024;

    CK(aclInit(nullptr));
    int dev = -1;
    for (int i = 0; i < 8; ++i) {
        if (aclrtSetDevice(i) == ACL_ERROR_NONE) { dev = i; break; }
    }
    if (dev < 0) { die("no device", 0); }
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));

    const int64_t bufBytes = (int64_t)bufMiB * 1024 * 1024;
    printf("BUF MiB=%d bytes=%lld rounds=%d reps=%d\n", bufMiB, (long long)bufBytes,
           rounds, reps);
    fflush(stdout);

    void *dbuf = nullptr;
    int rc0 = aclrtMalloc(&dbuf, (size_t)bufBytes, ACL_MEM_MALLOC_HUGE_FIRST);
    if (rc0 != 0) { die("aclrtMalloc buf (HBM too small?)", rc0); }
    CK(aclrtMemset(dbuf, (size_t)bufBytes, 0, (size_t)bufBytes));
    int64_t bdim[1] = {bufBytes / 4};
    aclTensor *tbuf = aclCreateTensor(bdim, 1, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, bdim, 1, dbuf);
    if (!tbuf) { die("aclCreateTensor buf", 0); }

    int64_t pdim[1] = {8};
    int64_t odim[1] = {OUT_N};
    aclTensor *tpar[NC] = {nullptr};
    void *dpar[NC] = {nullptr};
    aclTensor *tout[NC] = {nullptr};
    void *dout[NC] = {nullptr};
    uint64_t wsz[NC] = {0};
    aclOpExecutor *ex[NC] = {nullptr};
    void *wsp[NC] = {nullptr};

    for (int c = 0; c < NC; ++c) {
        CK(aclrtMalloc(&dpar[c], 32, ACL_MEM_MALLOC_HUGE_FIRST));
        CK(aclrtMalloc(&dout[c], (size_t)OUT_N * 4, ACL_MEM_MALLOC_HUGE_FIRST));
        CK(aclrtMemset(dout[c], (size_t)OUT_N * 4, 0, (size_t)OUT_N * 4));
        tpar[c] = aclCreateTensor(pdim, 1, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, pdim, 1, dpar[c]);
        tout[c] = aclCreateTensor(odim, 1, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, odim, 1, dout[c]);
        int rc = (int)aclnnHbmStreamGetWorkspaceSize(tpar[c], tbuf, tout[c], &wsz[c], &ex[c]);
        if (rc != 0) { die("GetWorkspaceSize", rc); }
        if (wsz[c]) { CK(aclrtMalloc(&wsp[c], wsz[c], ACL_MEM_MALLOC_HUGE_FIRST)); }
    }

    // warm + telemetry probe
    int32_t hrow[ROW * 64];
    for (int c = 0; c < NC; ++c) {
        int32_t hpar[8] = {CELLS[c].mode, (int32_t)(CELLS[c].totalMB * 1024 * 1024),
                           CELLS[c].chunkKB * 1024, 0, 0, 0, 0, 0};
        CK(aclrtMemcpy(dpar[c], 32, hpar, 32, ACL_MEMCPY_HOST_TO_DEVICE));
        int rc = (int)aclnnHbmStream(wsp[c], wsz[c], ex[c], stream);
        if (rc != 0) { die("warm run", rc); }
        CK(aclrtSynchronizeStream(stream));
        memset(hrow, 0, sizeof(hrow));
        CK(aclrtMemcpy(hrow, sizeof(hrow), dout[c], sizeof(hrow), ACL_MEMCPY_DEVICE_TO_HOST));
        printf("WS cell=%-6s mode=%d totMB=%lld chunkKB=%d ws=%llu nb=%d dt=%d nChunk=%d "
               "perCore=%d wsum=%d\n",
               CELLS[c].name, CELLS[c].mode, (long long)CELLS[c].totalMB, CELLS[c].chunkKB,
               (unsigned long long)wsz[c], hrow[2], hrow[0], hrow[7], hrow[4], hrow[5]);
        fflush(stdout);
    }

    std::vector<double> samples[NC];
    std::vector<std::vector<double> > perblk[NC];
    for (int c = 0; c < NC; ++c) { perblk[c].resize(40); }

    for (int rd = 0; rd < rounds; ++rd) {
        for (int rp = 0; rp < reps; ++rp) {
            const bool fwd = ((rd + rp) & 1) == 0;
            for (int q = 0; q < NC; ++q) {
                const int c = fwd ? q : (NC - 1 - q);
                CK(aclrtSynchronizeStream(stream));
                const int rc = (int)aclnnHbmStream(wsp[c], wsz[c], ex[c], stream);
                if (rc != 0) { die("run", rc); }
                CK(aclrtSynchronizeStream(stream));
                CK(aclrtMemcpy(hrow, sizeof(hrow), dout[c], sizeof(hrow),
                               ACL_MEMCPY_DEVICE_TO_HOST));
                for (int b = 0; b < 40; ++b) {
                    const int32_t dt = hrow[b * ROW + 0];
                    const int32_t ok = hrow[b * ROW + 1];
                    if (ok == 1 && dt > 0) {
                        samples[c].push_back((double)dt);
                        perblk[c][b].push_back((double)dt);
                    }
                }
            }
        }
        printf("ROUND rd=%d", rd);
        for (int c = 0; c < NC; ++c) {
            printf(" %s=%.0f", CELLS[c].name, median(samples[c]));
        }
        printf("\n");
        fflush(stdout);
    }

    printf("RESULT rounds=%d reps=%d\n", rounds, reps);
    printf("cell,mode,totalMB,chunkKB,n,med_ticks,p10,p90,min,max\n");
    for (int c = 0; c < NC; ++c) {
        std::vector<double> v = samples[c];
        const double med = median(v);
        const double p10 = v.empty() ? 0.0 : v[(size_t)(0.10 * (v.size() - 1))];
        const double p90 = v.empty() ? 0.0 : v[(size_t)(0.90 * (v.size() - 1))];
        const double lo = v.empty() ? 0.0 : v.front();
        const double hi = v.empty() ? 0.0 : v.back();
        printf("%s,%d,%lld,%d,%zu,%.0f,%.0f,%.0f,%.0f,%.0f\n", CELLS[c].name, CELLS[c].mode,
               (long long)CELLS[c].totalMB, CELLS[c].chunkKB, v.size(), med, p10, p90, lo, hi);
    }
    printf("BLOCKS cell=H2W,block,med_ticks\n");
    for (int b = 0; b < 40; ++b) {
        printf("B,H2W,%d,%.0f\n", b, median(perblk[2][b]));
    }
    fflush(stdout);
    return 0;
}
