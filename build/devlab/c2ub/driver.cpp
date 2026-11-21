// q8 driver -- one aclnn op (FixpipeQ8), every arm chosen by the `par` input.
//
// Answers two things from one binary:
//   (a) SEMANTICS: is the int8 Fixpipe output exactly RNE(fp32 * 2^n) clamped to
//       [-128,127]?  B is a 0/1 selector so C[i][j] = A[i][j%16] with NO fp32
//       accumulation rounding => the host knows the true L0C contents exactly.
//       Four candidate rules are scored byte-exactly; the winner is the answer.
//   (b) BANDWIDTH: int8 export vs f32 export, 64 exports per core, same call
//       count, in-kernel SYS_CNT, plus the empty (mode 3) and Mmad-only (mode 0)
//       controls so the export cost is a difference of two measured arms.
//
//   driver <data_dir> [rounds=3] [reps=10]
#include <acl/acl.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "__HDR__"

typedef aclnnStatus (*FnGetWs)(const aclTensor *, const aclTensor *, const aclTensor *,
                               const aclTensor *, uint64_t *, aclOpExecutor **);
typedef aclnnStatus (*FnRun)(void *, uint64_t, aclOpExecutor *, aclrtStream);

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

static const int32_t ROW = 16;
static const int64_t OUT_N = 344064;
static const int32_t NBLK = 20;
static const int32_t DATA_BASE = 8192;   // float offset, must match the kernel
static const int32_t DATA_WIN = 16384;
static const int32_t TILE = 4096;

struct Cell {
    const char *name;
    int32_t mode;
    int32_t n;
    int32_t R;
};
static const Cell CELLS[] = {
    {"SEM10", 3, 10, 0},   // trailing paired export only: semantics at n=10
    {"SEM14", 3, 14, 0},
    {"SEM18", 3, 18, 0},
    {"E",     0, 10, 1},   // ONE Mmad in the window (floor)
    {"M",     0, 10, 64},  // 64 x Mmad, no export
    {"MF",    1, 10, 64},  // 64 x (Mmad + f32 export)
    {"MQ",    2, 10, 64},  // 64 x (Mmad + int8 export)
};
static const int NC = (int)(sizeof(CELLS) / sizeof(CELLS[0]));

// A's 1024 slots.  C[i][j] = A[i*16 + (j&15)] because B[k][j] = (k == j%16).
static void buildA(float *A, int n) {
    const double s = std::ldexp(1.0, n);
    for (int i = 0; i < 1024; ++i) { A[i] = 0.0f; }
    for (int i = 0; i < 256; ++i) {            // 0..255  ties at k+0.5
        const int k = i - 128;
        A[i] = (float)((k + 0.5) / s);
    }
    const double mv[10] = {127.5, 127.4, 127.6, 128.0, 129.0,
                           -127.5, -127.4, -127.6, -128.0, -129.0};
    for (int i = 0; i < 10; ++i) { A[256 + i] = (float)(mv[i] / s); }
    const double mv2[6] = {200.0, -200.0, 1000.0, -1000.0, 1.0e6, -1.0e6};
    for (int i = 0; i < 6; ++i) { A[266 + i] = (float)(mv2[i] / s); }
    const double zv[16] = {0.0, 0.5, -0.5, 1.0, -1.0, 1.5, -1.5, 0.4999,
                           -0.4999, 0.00048828125, -0.00048828125, 0.25,
                           -0.25, 2.5, -2.5, 0.9999};
    for (int i = 0; i < 16; ++i) { A[272 + i] = (float)(zv[i] / s); }
    uint32_t st = 12345u;
    for (int i = 288; i < 1024; ++i) {         // 288..1023 in-range uniform
        st = st * 1664525u + 1013904223u;
        const int u = (int)(st % 25501u) - 12750;   // -127.50 .. 127.50
        A[i] = (float)((u / 100.0) / s);
    }
}

// candidate encode rules; all clamp to the int8 range
static int encRne(float v, double mul) {
    double r = std::nearbyint((double)v * mul);
    if (r > 127.0) { return 127; }
    if (r < -128.0) { return -128; }
    return (int)r;
}
static int encHalfAway(float v, double mul) {
    double x = (double)v * mul;
    double r = (x >= 0.0) ? std::floor(x + 0.5) : std::ceil(x - 0.5);
    if (r > 127.0) { return 127; }
    if (r < -128.0) { return -128; }
    return (int)r;
}
static int encTrunc(float v, double mul) {
    double x = (double)v * mul;
    if (x > 127.0) { return 127; }
    if (x < -128.0) { return -128; }
    return (int)x;
}
static int encFloor(float v, double mul) {
    double x = (double)v * mul;
    double r = std::floor(x);
    if (r > 127.0) { return 127; }
    if (r < -128.0) { return -128; }
    return (int)r;
}
static int encNoClampRne(float v, double mul) {   // to detect wraparound instead of saturation
    return (int)std::nearbyint((double)v * mul) & 0xFF;
}

int main(int argc, char **argv) {
    const int rounds = (argc > 2) ? atoi(argv[2]) : 3;
    const int reps = (argc > 3) ? atoi(argv[3]) : 10;
    (void)argc;
    (void)argv;

    CK(aclInit(nullptr));
    int dev = -1;
    for (int i = 0; i < 8; ++i) {
        if (aclrtSetDevice(i) == ACL_ERROR_NONE) { dev = i; break; }
    }
    if (dev < 0) { die("no device", 0); }
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));

    const int64_t AM = 64 * 16;
    const int64_t BM = 16 * 64;
    void *da = nullptr;
    void *db = nullptr;
    CK(aclrtMalloc(&da, (size_t)AM * 4, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&db, (size_t)BM * 4, ACL_MEM_MALLOC_HUGE_FIRST));

    std::vector<float> Abuf(AM), Bbuf(BM);
    for (int k = 0; k < 16; ++k) {
        for (int j = 0; j < 64; ++j) { Bbuf[k * 64 + j] = ((j % 16) == k) ? 1.0f : 0.0f; }
    }
    CK(aclrtMemcpy(db, (size_t)BM * 4, Bbuf.data(), (size_t)BM * 4, ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t adim[2] = {64, 16};
    int64_t bdim[2] = {16, 64};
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
        CK(aclrtMalloc(&dpar[c], 32, ACL_MEM_MALLOC_HUGE_FIRST));
        CK(aclrtMalloc(&dout[c], (size_t)OUT_N * 4, ACL_MEM_MALLOC_HUGE_FIRST));
        CK(aclrtMemset(dout[c], (size_t)OUT_N * 4, 0, (size_t)OUT_N * 4));
        tpar[c] = aclCreateTensor(pdim, 1, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, pdim, 1, dpar[c]);
        tout[c] = aclCreateTensor(odim, 1, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, odim, 1, dout[c]);
        int rc = (int)__FN__GetWorkspaceSize(ta, tb, tpar[c], tout[c], &wsz[c], &ex[c]);
        if (rc != 0) { die("GetWorkspaceSize", rc); }
        if (wsz[c]) { CK(aclrtMalloc(&wsp[c], wsz[c], ACL_MEM_MALLOC_HUGE_FIRST)); }
    }

    // per-cell A upload (A depends on n) + one warm run
    std::vector<int32_t> hrow(ROW * NBLK + 16);
    for (int c = 0; c < NC; ++c) {
        buildA(Abuf.data(), CELLS[c].n);
        CK(aclrtMemcpy(da, (size_t)AM * 4, Abuf.data(), (size_t)AM * 4, ACL_MEMCPY_HOST_TO_DEVICE));
        const float mul = std::ldexp(1.0f, CELLS[c].n);
        int32_t bits;
        memcpy(&bits, &mul, 4);
        int32_t hpar[8] = {CELLS[c].mode, CELLS[c].R, CELLS[c].n, bits, 1, 64, 16, 0};
        CK(aclrtMemcpy(dpar[c], 32, hpar, 32, ACL_MEMCPY_HOST_TO_DEVICE));
        int rc = (int)__FN__(wsp[c], wsz[c], ex[c], stream);
        if (rc != 0) { die("warm run", rc); }
        CK(aclrtSynchronizeStream(stream));
        CK(aclrtMemcpy(hrow.data(), (size_t)hrow.size() * 4, dout[c],
                       (size_t)hrow.size() * 4, ACL_MEMCPY_DEVICE_TO_HOST));
        printf("WS cell=%-6s mode=%d n=%2d R=%d ws=%llu nb=%d dt=%d F=%d wit=%d q0=%d q1=%d qL=%d\n",
               CELLS[c].name, CELLS[c].mode, CELLS[c].n, CELLS[c].R,
               (unsigned long long)wsz[c], hrow[12], hrow[1], hrow[2], hrow[8], hrow[9],
               hrow[10], hrow[11]);
        fflush(stdout);
    }

    // ---- SEMANTICS: core 0's paired tiles, from the three SEM cells ----
    std::vector<float> f32t(TILE);
    std::vector<signed char> i8t(TILE);
    for (int c = 0; c < 3; ++c) {
        CK(aclrtMemcpy(f32t.data(), (size_t)TILE * 4,
                       (char *)dout[c] + (int64_t)DATA_BASE * 4, (size_t)TILE * 4,
                       ACL_MEMCPY_DEVICE_TO_HOST));
        CK(aclrtMemcpy(i8t.data(), (size_t)TILE,
                       (char *)dout[c] + ((int64_t)DATA_BASE + TILE) * 4, (size_t)TILE,
                       ACL_MEMCPY_DEVICE_TO_HOST));
        const int n = CELLS[c].n;
        const double mul = std::ldexp(1.0, n);
        buildA(Abuf.data(), n);   // this cell's A, for the bit-exact f32 check

        int okF32 = 0, okRne = 0, okHa = 0, okTr = 0, okFl = 0, okWrap = 0;
        int cls_t = 0, cls_t_ok = 0, cls_s = 0, cls_s_ok = 0;
        int cls_z = 0, cls_z_ok = 0, cls_u = 0, cls_u_ok = 0;
        int uq_zero = 0, uq_total = 0, uq_dead = 0;
        unsigned char seen[256] = {0};
        int nseen = 0;
        for (int i = 0; i < 64; ++i) {
            for (int j = 0; j < 64; ++j) {
                const int idx = i * 16 + (j & 15);
                const float want = Abuf[idx];
                const float got = f32t[i * 64 + j];
                if (memcmp(&want, &got, 4) == 0) { ++okF32; }
                const int q = i8t[i * 64 + j];
                // score every candidate against the value actually read back
                if (q == encRne(got, mul)) { ++okRne; }
                if (q == encHalfAway(got, mul)) { ++okHa; }
                if (q == encTrunc(got, mul)) { ++okTr; }
                if (q == encFloor(got, mul)) { ++okFl; }
                if ((q & 0xFF) == encNoClampRne(got, mul)) { ++okWrap; }
                if (!seen[(unsigned char)q]) { seen[(unsigned char)q] = 1; ++nseen; }
                const bool hit = (q == encRne(got, mul));
                if (idx < 256) { ++cls_t; cls_t_ok += hit ? 1 : 0; }
                else if (idx < 272) { ++cls_s; cls_s_ok += hit ? 1 : 0; }
                else if (idx < 288) { ++cls_z; cls_z_ok += hit ? 1 : 0; }
                else {
                    ++cls_u; cls_u_ok += hit ? 1 : 0;
                    ++uq_total;
                    if (q == 0) { ++uq_zero; }
                    if (got == 0.0f) { ++uq_dead; }
                }
            }
        }
        printf("SEM n=%2d f32bitexact=%d/%d | RNE=%d HA=%d TRUNC=%d FLOOR=%d WRAP=%d of %d\n",
               n, okF32, TILE, okRne, okHa, okTr, okFl, okWrap, TILE);
        printf("    per-class(RNE): ties=%d/%d sat=%d/%d zeroband=%d/%d uniform=%d/%d | "
               "distinct_codes=%d uniform(code==0)=%d/%d uniform(src==0)=%d\n",
               cls_t_ok, cls_t, cls_s_ok, cls_s, cls_z_ok, cls_z, cls_u_ok, cls_u,
               nseen, uq_zero, uq_total, uq_dead);
        // LAYOUT-INDEPENDENT verdict: if the two tiles are the same data in a
        // different order (the export's dstStride is in 32 B units, so my
        // row-major read of the f32 tile is demonstrably wrong -- only 1024/4096
        // land where I expect), then comparing the *multiset* of codes against
        // each candidate rule still decides the encoding exactly.
        int hR[256] = {0}, hA[256] = {0}, hT[256] = {0}, hF[256] = {0}, hAct[256] = {0};
        for (int p = 0; p < TILE; ++p) {
            const float v = f32t[p];
            hR[encRne(v, mul) + 128] += 1;
            hA[encHalfAway(v, mul) + 128] += 1;
            hT[encTrunc(v, mul) + 128] += 1;
            hF[encFloor(v, mul) + 128] += 1;
            hAct[i8t[p] + 128] += 1;
        }
        int dR = 0, dA = 0, dT = 0, dF = 0;
        for (int t = 0; t < 256; ++t) {
            dR += abs(hR[t] - hAct[t]);
            dA += abs(hA[t] - hAct[t]);
            dT += abs(hT[t] - hAct[t]);
            dF += abs(hF[t] - hAct[t]);
        }
        printf("    HIST(dist) RNE=%d HA=%d TRUNC=%d FLOOR=%d  (0 = exact multiset match)\n",
               dR, dA, dT, dF);
        printf("    HIST(act) nonzero_codes=%d ", TILE - hAct[128]);
        printf("\n");

        // the zero-band probes live at A slots 272..287 => rows 17..17, k 0..15
        printf("[");
        for (int t = 0; t < 16; ++t) {
            const int row = (272 + t) / 16;
            const int kk = (272 + t) % 16;
            printf("%d%s", (int)i8t[row * 64 + kk], (t == 15) ? "" : ",");
        }
        printf("]\n");
        fflush(stdout);
    }

    // ---- BANDWIDTH: median in-kernel ticks per cell ----
    double med[NC] = {0.0};
    for (int c = 0; c < NC; ++c) {
        std::vector<double> dts;
        for (int r = 0; r < rounds; ++r) {
            for (int it = 0; it < reps; ++it) {
                int rc = (int)__FN__(wsp[c], wsz[c], ex[c], stream);
                if (rc != 0) { die("timed run", rc); }
                CK(aclrtSynchronizeStream(stream));
                CK(aclrtMemcpy(hrow.data(), (size_t)hrow.size() * 4, dout[c],
                               (size_t)hrow.size() * 4, ACL_MEMCPY_DEVICE_TO_HOST));
                dts.push_back((double)hrow[1]);
            }
        }
        med[c] = median(dts);
    }
    printf("\n=== per-core in-kernel ticks (median of %d x %d), 20 AIC ===\n", rounds, reps);
    for (int c = 0; c < NC; ++c) {
        printf("  %-6s mode=%d R=%2d  ticks=%12.1f\n", CELLS[c].name, CELLS[c].mode,
               CELLS[c].R, med[c]);
    }
    const int e = 3, m = 4, mf = 5, mq = 6;
    const double byF = 64.0 * (double)TILE * 4.0;
    const double byQ = 64.0 * (double)TILE * 1.0;
    printf("\n  Mmad-only        M-E   = %.1f ticks over 63 Mmads => %.2f tick/Mmad\n",
           med[m] - med[e], (med[m] - med[e]) / 63.0);
    printf("  f32 export x64   MF-M  = %.1f ticks  => %.1f B/tick/core  (%.0f B)\n",
           med[mf] - med[m], byF / std::max(1e-9, med[mf] - med[m]), byF);
    printf("  int8 export x64  MQ-M  = %.1f ticks  => %.1f B/tick/core  (%.0f B)\n",
           med[mq] - med[m], byQ / std::max(1e-9, med[mq] - med[m]), byQ);
    printf("  int8/f32 cost ratio (export only) = %.3f   (bytes ratio 0.250)\n",
           (med[mq] - med[m]) / std::max(1e-9, med[mf] - med[m]));
    printf("  full-arm ratio MQ/MF = %.3f\n",
           med[mq] / std::max(1e-9, med[mf]));

    printf("\nDONE\n");
    return 0;
}
