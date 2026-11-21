// fixpipe driver -- launches ONE aclnn op (FixPipeBw) whose whole behaviour is
// selected by the `par` int32 input, and reads the in-kernel GetSystemCycle()
// numbers back.  No event pair, no wall clock: both instruments were shown to be
// blind / swamped on this platform, so the only time source in this rig is
// SYS_CNT read inside the kernel.
//
//   driver <data_dir> [rounds=3] [reps=10]
//
// Cells are launched in alternating order ((rd+rp)&1 flips the sweep direction)
// and every cell is repeated rounds*reps times; the reported number is a median.
#include <acl/acl.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "aclnn_fix_pipe_bw.h"

typedef aclnnStatus (*FnGetWs)(const aclTensor *, const aclTensor *, const aclTensor *,
                               const aclTensor *, uint64_t *, aclOpExecutor **);
typedef aclnnStatus (*FnRun)(void *, uint64_t, aclOpExecutor *, aclrtStream);

static void die(const char *m, int rc) {
    printf("FATAL %s rc=%d msg=%s\n", m, rc, aclGetRecentErrMsg());
    exit(2);
}
#define CK(x) do { int _r = (int)(x); if (_r != 0) die(#x, _r); } while (0)

static std::vector<char> read_file(const std::string &p) {
    std::ifstream f(p, std::ios::binary);
    if (!f) { printf("FATAL open %s\n", p.c_str()); exit(2); }
    return std::vector<char>((std::istreambuf_iterator<char>(f)),
                             std::istreambuf_iterator<char>());
}

static double median(std::vector<double> v) {
    if (v.empty()) { return 0.0; }
    std::sort(v.begin(), v.end());
    const size_t n = v.size();
    return (n & 1) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

struct Cell {
    const char *name;
    int32_t mode;
    int32_t R;
    int32_t S;
    int32_t K;
    int32_t T;
    int32_t cons;
};

// mode 0 = Mmad only, 1 = Mmad + Fixpipe->GM, 2 = Fixpipe->GM only (no Mmad),
// 3 = empty.  `n` = consumer removed, `c` = consumer inside the timed loop.
static const Cell CELLS[] = {
    {"EMPTY",   3,    1, 1, 16, 64, 0},   // instrument floor
    {"M0n",     0, 1024, 1, 16, 64, 0},   // pure Mmad loop
    {"M1n",     1, 1024, 1, 16, 64, 0},   // + Fixpipe 64x64 f32 -> GM every iter
    {"M2e",     2, 1024, 1, 16, 64, 0},   // export only, no Mmad
    {"M0c",     0, 1024, 1, 16, 64, 1},   // DCE control: consumer, no export
    {"M1c",     1, 1024, 1, 16, 64, 1},   // DCE control: consumer added (must move)
    {"M2c",     2, 1024, 1, 16, 64, 1},
    {"M1n_S4",  1, 1024, 4, 16, 64, 0},   // 4x fewer exports: F drops 4x
    {"M2e_S4",  2, 1024, 4, 16, 64, 0},
    {"M1n_R2k", 1, 2048, 1, 16, 64, 0},   // 2x everything: slope check
    {"M1n_K64", 1, 1024, 1, 64, 64, 0},   // Mmad 4x heavier, same exported bytes
    {"M1n_T32", 1, 4096, 1, 16, 32, 0},   // 1/4 tile: bytes scale, call cost does not
    {"M1n_T16", 1, 4096, 1, 16, 16, 0},   // 1/16 tile
};
static const int NC = (int)(sizeof(CELLS) / sizeof(CELLS[0]));
static const int BASE = 0;
static const int64_t OUT_N = 344064;   // int32 elements, must match the host InferShape
static const int32_t ROW = 16;         // int32 slots per AIC block
static const int32_t NBLK = 20;        // AIC blocks (blockDim in TilingFunc)

int main(int argc, char **argv) {
    if (argc < 2) {
        printf("usage: %s <data_dir> [rounds=3] [reps=10]\n", argv[0]);
        return 1;
    }
    const std::string dir = argv[1];
    const int rounds = (argc > 2) ? atoi(argv[2]) : 3;
    const int reps = (argc > 3) ? atoi(argv[3]) : 10;

    std::vector<char> ha = read_file(dir + "/a.bin");
    std::vector<char> hb = read_file(dir + "/b.bin");
    printf("DATA a=%zu b=%zu rounds=%d reps=%d\n", ha.size(), hb.size(), rounds, reps);
    fflush(stdout);

    CK(aclInit(nullptr));
    int dev = -1;
    for (int i = 0; i < 8; ++i) {
        if (aclrtSetDevice(i) == ACL_ERROR_NONE) { dev = i; break; }
    }
    if (dev < 0) { die("no device", 0); }
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));

    const int64_t MN = 64;
    void *da = nullptr;
    void *db = nullptr;
    CK(aclrtMalloc(&da, (size_t)MN * MN * 4, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&db, (size_t)MN * MN * 4, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMemcpy(da, (size_t)MN * MN * 4, ha.data(), (size_t)MN * MN * 4,
                   ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(db, (size_t)MN * MN * 4, hb.data(), (size_t)MN * MN * 4,
                   ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t adim[2] = {MN, MN};
    int64_t bdim[2] = {MN, MN};
    aclTensor *ta = aclCreateTensor(adim, 2, ACL_FLOAT, nullptr, 0, ACL_FORMAT_ND, adim, 2, da);
    aclTensor *tb = aclCreateTensor(bdim, 2, ACL_FLOAT, nullptr, 0, ACL_FORMAT_ND, bdim, 2, db);
    if (!ta || !tb) { die("aclCreateTensor in", 0); }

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
        int32_t hpar[8] = {CELLS[c].mode, CELLS[c].R, CELLS[c].S, CELLS[c].K,
                           CELLS[c].T, CELLS[c].cons, 0, 0};
        CK(aclrtMalloc(&dpar[c], 32, ACL_MEM_MALLOC_HUGE_FIRST));
        CK(aclrtMemcpy(dpar[c], 32, hpar, 32, ACL_MEMCPY_HOST_TO_DEVICE));
        tpar[c] = aclCreateTensor(pdim, 1, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, pdim, 1,
                                  dpar[c]);
        CK(aclrtMalloc(&dout[c], (size_t)OUT_N * 4, ACL_MEM_MALLOC_HUGE_FIRST));
        CK(aclrtMemset(dout[c], (size_t)OUT_N * 4, 0, (size_t)OUT_N * 4));
        tout[c] = aclCreateTensor(odim, 1, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, odim, 1,
                                  dout[c]);
        if (!tpar[c] || !tout[c]) { die("aclCreateTensor cell", 0); }
        int rc = (int)aclnnFixPipeBwGetWorkspaceSize(ta, tb, tpar[c], tout[c], &wsz[c], &ex[c]);
        if (rc != 0) { die("GetWorkspaceSize", rc); }
        if (wsz[c]) { CK(aclrtMalloc(&wsp[c], wsz[c], ACL_MEM_MALLOC_HUGE_FIRST)); }
        for (int w = 0; w < 3; ++w) {
            rc = (int)aclnnFixPipeBw(wsp[c], wsz[c], ex[c], stream);
            if (rc != 0) { die("warm run", rc); }
        }
        CK(aclrtSynchronizeStream(stream));
        int32_t h0[ROW] = {0};
        CK(aclrtMemcpy(h0, ROW * 4, dout[c], ROW * 4, ACL_MEMCPY_DEVICE_TO_HOST));
        int32_t haiv = 0;
        CK(aclrtMemcpy(&haiv, 4, (int32_t *)dout[c] + 400, 4, ACL_MEMCPY_DEVICE_TO_HOST));
        printf("WS cell=%-8s mode=%d R=%d S=%d cons=%d ws=%llu dt0=%d F=%d bytes=%d "
               "acc=%d aiv=%08x sample=%d\n", CELLS[c].name, CELLS[c].mode, CELLS[c].R,
               CELLS[c].S, CELLS[c].cons, (unsigned long long)wsz[c], h0[4], h0[3], h0[7],
               h0[6], (unsigned)haiv, h0[15]);
        fflush(stdout);
    }

    // samples[c] holds one dt (ticks) per (round, rep, block)
    std::vector<double> samples[NC];
    std::vector<std::vector<double> > perblk[NC];
    for (int c = 0; c < NC; ++c) { perblk[c].resize(NBLK); }

    int32_t hrow[ROW * NBLK];
    for (int rd = 0; rd < rounds; ++rd) {
        for (int rp = 0; rp < reps; ++rp) {
            const bool fwd = ((rd + rp) & 1) == 0;   // order flip every sample
            for (int q = 0; q < NC; ++q) {
                const int c = fwd ? q : (NC - 1 - q);
                CK(aclrtSynchronizeStream(stream));
                const int rc = (int)aclnnFixPipeBw(wsp[c], wsz[c], ex[c], stream);
                if (rc != 0) { die("run", rc); }
                CK(aclrtSynchronizeStream(stream));
                CK(aclrtMemcpy(hrow, sizeof(hrow), dout[c], sizeof(hrow),
                               ACL_MEMCPY_DEVICE_TO_HOST));
                for (int b = 0; b < NBLK; ++b) {
                    const int32_t dt = hrow[b * ROW + 4];
                    const int32_t ok = hrow[b * ROW + 14];
                    if (ok == 1 && dt >= 0) {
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

    printf("RESULT rounds=%d reps=%d blocks=%d\n", rounds, reps, NBLK);
    printf("cell,mode,R,S,K,T,cons,n,med_ticks,p10,p90,min,max\n");
    for (int c = 0; c < NC; ++c) {
        std::vector<double> v = samples[c];
        std::sort(v.begin(), v.end());
        const double med = median(v);
        const double p10 = v.empty() ? 0.0 : v[(size_t)(0.10 * (v.size() - 1))];
        const double p90 = v.empty() ? 0.0 : v[(size_t)(0.90 * (v.size() - 1))];
        const double lo = v.empty() ? 0.0 : v.front();
        const double hi = v.empty() ? 0.0 : v.back();
        printf("%s,%d,%d,%d,%d,%d,%d,%zu,%.0f,%.0f,%.0f,%.0f,%.0f\n", CELLS[c].name,
               CELLS[c].mode, CELLS[c].R, CELLS[c].S, CELLS[c].K, CELLS[c].T, CELLS[c].cons,
               v.size(), med, p10, p90, lo, hi);
    }
    // per-block spread of one representative arm -- a straggler block would make
    // the per-core number look better than the aggregate
    printf("BLOCKS cell=M1n,block,med_ticks\n");
    for (int b = 0; b < NBLK; ++b) {
        printf("B,M1n,%d,%.0f\n", b, median(perblk[2][b]));
    }
    fflush(stdout);
    return 0;
}
