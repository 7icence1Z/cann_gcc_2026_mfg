// ============================================================================
// [v2111 · 本包私有驱动] 从 build/v2024_c2direct_clean/drvE.cpp 整份复制，只改四处：
//   ① 入口模板实参补齐第三维（v2030 起入口是 3 个模板参数；µs 四格 = SMALL_US=1, USE_CSR=0，
//      见 op_host/radius.cpp L112 与 tiling_key_radius.h 的 ARGS_SEL (a) 组）；
//   ② mirGateE 的镜像闸按本包 fastOK/segB 重写（本包 segB 不再要求 by==1，
//      且刻意不含 bx<=64：那条界住在 RadiusSmallDirect 自己的 fail-closed 闸里）；
//   ③ 每核行与 SUM 行加打 mb=（本核真进 multiB 段的调用数，来自 -DV2111_PROBE 计数器）；
//   ④ 收尾多打一行 PROBE。
// 沿用 v2024 的契约：MUTANT（rb = 0）必须与正常包出现差异 ⇒ 证明旋转臂真承载语义。
// ============================================================================
// build/v1990_us4/drvE.cpp -- 入口级驱动（**调用真实入口** `radius<DT_X, SMALL_US>`）
//
// 为什么需要这个驱动（而不是复用 build/research/2dtile/drv.cpp）：
//   drv.cpp 直接调 `RadiusRunRange<DD, FP16>(a)`，**绕过了 `radius()` 入口**，
//   而 v1990 的唯一变量（`fastOK` 里 `k % 8 != 0` 那一支 + `qa` 端点对齐 + 跨核一致容量闸）
//   全部写在入口函数里 ⇒ 旧驱动对本包改动**零覆盖**（AGENTS.md §9 第 20 条）。
//
// 本文件被拼进 TU 的**最后**（core + 入口之后），因此可以直接调用入口模板。
// 平台符号（GM_ADDR / __global__ / GetBlockNum / GetBlockIdx / REGISTER_TILING_DEFAULT /
//   KERNEL_TASK_TYPE_DEFAULT）由 TU 前面的 STUB 段提供；核数 / 核号由本驱动逐核设置后
//   **串行**调用入口（与 hostsim bn=1 的读盘口径一致：单线程、升序核号）。
//
// 用法： simE <case.txt> <out.txt>
// 用例文件（空白分隔 token 流）：
//   N M D K R IGN FP16 BX BY BN
//   px[0..BX]  (BX+1 个整数)
//   py[0..BY]  (BY+1 个整数)
//   HEX <x 字节 hex>   (N*D*esz)
//   HEX <y 字节 hex>   (M*D*esz)
// 输出文件：
//   第 1 行 "M K"，第 2 行 row0（M*K 个 int64），第 3 行 row1（M*K 个 int64）
// ============================================================================

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

static std::vector<std::string> g_tokE;
static size_t g_tpE = 0;

static void loadTokE(const char *path) {
    FILE *f = std::fopen(path, "rb");
    if (!f) { std::fprintf(stderr, "open case fail: %s\n", path); std::exit(3); }
    std::string s;
    char buf[1 << 16];
    size_t got;
    while ((got = std::fread(buf, 1, sizeof(buf), f)) > 0) { s.append(buf, got); }
    std::fclose(f);
    g_tokE.clear();
    g_tpE = 0;
    size_t i = 0, n = s.size();
    while (i < n) {
        while (i < n && (unsigned char)s[i] <= ' ') { ++i; }
        if (i >= n) { break; }
        size_t j = i;
        while (j < n && (unsigned char)s[j] > ' ') { ++j; }
        g_tokE.push_back(s.substr(i, j - i));
        i = j;
    }
}

static std::string nextTokE() {
    if (g_tpE >= g_tokE.size()) {
        std::fprintf(stderr, "case file truncated\n");
        std::exit(3);
    }
    return g_tokE[g_tpE++];
}
static long long nextIntE() { return std::strtoll(nextTokE().c_str(), nullptr, 10); }
static double nextDblE() { return std::strtod(nextTokE().c_str(), nullptr); }

// ---- 64 B 对齐分配 + 前后 256 B canary（越界写立刻可见）----
static const size_t PADE = 256;
static unsigned char *g_padChkE[8];
static unsigned char *g_padRawE[8];
static size_t g_padLenE[8];
static int g_padN_E = 0;

static unsigned char *al64E(size_t bytes) {
    unsigned char *raw = (unsigned char *)std::malloc(bytes + 2 * PADE + 64);
    if (!raw) { std::fprintf(stderr, "oom\n"); std::exit(3); }
    uintptr_t p = (uintptr_t)raw + PADE;
    p = (p + 63u) & ~(uintptr_t)63u;
    unsigned char *base = (unsigned char *)p;
    std::memset((void *)(base - PADE), 0xA5, PADE);
    std::memset(base + bytes, 0xA5, PADE);
    std::memset(base, 0, bytes);
    if (g_padN_E < 8) {
        g_padRawE[g_padN_E] = raw;
        g_padChkE[g_padN_E] = base;
        g_padLenE[g_padN_E] = bytes;
        ++g_padN_E;
    }
    return base;
}
static int canaryOKE() {
    int bad = 0;
    for (int k = 0; k < g_padN_E; ++k) {
        unsigned char *base = g_padChkE[k];
        for (size_t i = 1; i <= PADE; ++i) {
            if (base[- (long long)i] != 0xA5) { ++bad; break; }
        }
        for (size_t i = 0; i < PADE; ++i) {
            if (base[g_padLenE[k] + i] != 0xA5) { ++bad; break; }
        }
    }
    return bad;
}

static int hexNibE(char c) {
    if (c >= '0' && c <= '9') { return c - '0'; }
    if (c >= 'a' && c <= 'f') { return c - 'a' + 10; }
    if (c >= 'A' && c <= 'F') { return c - 'A' + 10; }
    return -1;
}

// 入口闸的**镜像**（只用于报账：打印每核 ok=0/1 与 nq），与 kernel 入口 `fastOK` 逐式同。
//   [v2022] 镜像同步升级：`segB` 收紧为 **fp32 ∧ D==2 ∧ 1<bx<=64 ∧ by>=1**（本包只对 c2 形状开门），
//   且端点 `qa` 对齐**只在 `kAli`（k%8!=0）时做** —— 与 `v2022-c2direct` 入口逐式同
//   （v1995 那一版是 `kAli || segB`，本包已改回只 `kAli`：`kk%8==0` 时 `q0*kk` 恒为 8 的倍数，
//    落盘不需要对齐，见 `RadiusSmallDirect` 的 32 B 基址闸）。
static void mirGateE(int64_t fn, int64_t fm, int64_t fk, int64_t fd, double fr, int64_t fbx,
                     int64_t fby, int64_t ff16, int64_t bn, int64_t bid,
                     int *okEnt, int64_t *q0E, int64_t *q1E, int *kAliE, int *segE) {
    const bool kAli = ((fk & 7LL) != 0LL);
    const bool singleB = (fbx == 1LL);
    // [v2111] 与 `radius()` 入口 L5201 逐式同：**不含** `fby == 1`、**不含** `fbx <= 64`。
    //   `bx > 64` 由 `RadiusSmallDirect` 的 fail-closed 闸接管 ⇒ 本核返回 false ⇒ 入口回落
    //   `RadiusRunRange`（语义不变、只是没变快）⇒ 镜像里仍记 segB=1/ok=1 是对的。
    const bool segB = (ff16 == 0LL) && (fd == 2LL) && (fbx > 1LL) && (fby >= 1LL);
    const bool qaAlign = kAli;
    // 入口的尺寸闸（`radius()` 里 `fastOK` 的那几条）：N ∈ [64,2048]、K ∈ (0,64]、r > 0。
    const bool sizeOK = (fn >= 64LL) && (fn <= 2048LL) && (fk > 0LL) && (fk <= 64LL) && (fr > 0.0);
    // 入口另有三条无条件闸：`tvSpin == 0`（host `min(m>>9, 24)` ⇒ 本驱动 m<=200 恒真）、
    //   `tvM <= 1048575`、`(out & 63) == 0` / `(x & 31) == 0`（驱动用 64 B 对齐分配 ⇒ 恒真）。
    const bool spinOK = (fm >> 9) <= 0LL;
    const bool fastOK = (singleB || segB) && sizeOK && spinOK && (fm <= 1048575LL);
    const int64_t qa = ((fk & 7LL) == 0LL) ? 1LL
                     : (((fk & 3LL) == 0LL) ? 2LL
                     : (((fk & 1LL) == 0LL) ? 4LL : 8LL));
    const int64_t kpad0 = (fk + 7LL) & ~7LL;
    int64_t q0 = fm * bid / bn;
    int64_t q1 = fm * (bid + 1LL) / bn;
    bool ok = fastOK;
    if (ok && qaAlign) {
        q0 = ((q0 + qa - 1LL) / qa) * qa;
        q1 = ((q1 + qa - 1LL) / qa) * qa;
        if (q1 > fm) { q1 = fm; }
        const int64_t maxNq = (fm + bn - 1LL) / bn + qa;
        if ((((fm * fk) & 7LL) != 0LL) || (maxNq * kpad0 > 1024LL)) { ok = false; }
    }
    const int64_t nq = q1 - q0;
    if (ok && nq <= 0) { ok = false; }   // kernel 里是 return（本核零槽），记 ok=0
    else if (ok && !(qaAlign || (nq <= 16 && nq * fk <= 1024))) { ok = false; }
    if (!ok) { /* 保留 q0/q1 原值：判据里 `Σnq == m` 仍要成立（对齐窗口照样无缝铺满 [0,m)） */ }
    *okEnt = ok ? 1 : 0;
    *kAliE = kAli ? 1 : 0;
    *segE = segB ? 1 : 0;
    *q0E = q0;
    *q1E = q1;
}

int main(int argc, char **argv) {
    if (argc < 3) {
        std::fprintf(stderr, "usage: simE <case.txt> <out.txt>\n");
        return 3;
    }
    loadTokE(argv[1]);
    const int64_t N = (int64_t)nextIntE();
    const int64_t M = (int64_t)nextIntE();
    const int64_t D = (int64_t)nextIntE();
    const int64_t K = (int64_t)nextIntE();
    const double R = nextDblE();
    const int64_t IGN = (int64_t)nextIntE();
    const int64_t FP16 = (int64_t)nextIntE();
    const int64_t BX = (int64_t)nextIntE();
    const int64_t BY = (int64_t)nextIntE();
    const int64_t BN = (int64_t)nextIntE();
    std::vector<int64_t> px((size_t)BX + 1), py((size_t)BY + 1);
    for (size_t i = 0; i < px.size(); ++i) { px[i] = (int64_t)nextIntE(); }
    for (size_t i = 0; i < py.size(); ++i) { py[i] = (int64_t)nextIntE(); }
    std::string hx = nextTokE();
    if (hx != "HEX") { std::fprintf(stderr, "expect HEX, got %s\n", hx.c_str()); return 3; }
    std::string xs = nextTokE();
    std::string hy = nextTokE();
    if (hy != "HEX") { std::fprintf(stderr, "expect HEX, got %s\n", hy.c_str()); return 3; }
    std::string ys = nextTokE();

    const size_t esz = (FP16 != 0) ? 2u : 4u;
    const size_t xb = (size_t)N * (size_t)D * esz;
    const size_t yb = (size_t)M * (size_t)D * esz;
    if (xs.size() != xb * 2u || ys.size() != yb * 2u) {
        std::fprintf(stderr, "hex size mismatch x %zu/%zu  y %zu/%zu\n",
                     xs.size(), xb * 2u, ys.size(), yb * 2u);
        return 3;
    }
    unsigned char *x = al64E(xb);
    unsigned char *y = al64E(yb);
    for (size_t i = 0; i < xb; ++i) {
        x[i] = (unsigned char)((hexNibE(xs[2 * i]) << 4) | hexNibE(xs[2 * i + 1]));
    }
    for (size_t i = 0; i < yb; ++i) {
        y[i] = (unsigned char)((hexNibE(ys[2 * i]) << 4) | hexNibE(ys[2 * i + 1]));
    }
    int64_t *pxg = (int64_t *)al64E(px.size() * sizeof(int64_t));
    int64_t *pyg = (int64_t *)al64E(py.size() * sizeof(int64_t));
    for (size_t i = 0; i < px.size(); ++i) { pxg[i] = px[i]; }
    for (size_t i = 0; i < py.size(); ++i) { pyg[i] = py[i]; }
    // out 2 * M * K int64，按判题机口径 64 B 对齐（入口 `fastOK` 要求 (out & 63) == 0）
    int64_t *out = (int64_t *)al64E((size_t)2 * (size_t)M * (size_t)K * sizeof(int64_t));
    for (size_t i = 0; i < (size_t)2 * (size_t)M * (size_t)K; ++i) { out[i] = (int64_t)(-424242); }   // 不可达哨兵

    // ---- tiling：48 B = 12 x uint32（RadiusTilingData 的 ABI）----
    std::vector<uint32_t> til(16, 0u);
    til[0] = (uint32_t)N;
    til[1] = (uint32_t)M;
    til[2] = (uint32_t)D;
    til[3] = (uint32_t)K;
    til[4] = (uint32_t)BX;
    til[5] = (uint32_t)BY;
    til[6] = (uint32_t)FP16;
    til[7] = (uint32_t)IGN;
    {
        union { uint32_t u; float f; } c2;
        c2.f = (float)(R * R);
        til[8] = c2.u;
        union { uint32_t u; float f; } c1;
        c1.f = (float)R;
        til[9] = c1.u;
    }
    til[10] = 0u;   // spin
    til[11] = 0u;   // qblk

    g_bnE = BN;
    int64_t sumNq = 0;
    int nEnter = 0;
    std::fprintf(stderr, "CASE N=%lld M=%lld D=%lld K=%lld R=%g ign=%lld fp16=%lld bx=%lld by=%lld bn=%lld\n",
                 (long long)N, (long long)M, (long long)D, (long long)K, R,
                 (long long)IGN, (long long)FP16, (long long)BX, (long long)BY, (long long)BN);
    for (int64_t bid = 0; bid < BN; ++bid) {
        g_bidE = bid;
        int okE = 0, kAliE = 0, segE = 0;
        int64_t q0E = 0, q1E = 0;
        mirGateE(N, M, K, D, R, BX, BY, FP16, BN, bid, &okE, &q0E, &q1E, &kAliE, &segE);
        sumNq += (q1E - q0E);
        nEnter += okE;
        const long long s0 = g_n_gmsk, s1 = g_n_set;
        const long long s2 = g_n_get, s3 = g_n_dcc;
        const long long s4 = g_n_get_gm, s5 = g_n_get_gm;   // 占位（保号）
        (void)s4; (void)s5;
        // [v2111] 本核真进 multiB 段的次数（-DV2111_PROBE 计数器的逐核增量）
        long long mb0 = 0, mb1 = 0;
#ifdef V2111_PROBE
        mb0 = g_v2111_mb_enter;
#endif
        if (FP16 != 0) {
            radius<half, true, false>(x, y, (uint8_t *)pxg, (uint8_t *)pyg, (uint8_t *)out,
                               (uint8_t *)nullptr, (uint8_t *)til.data());
        } else {
            radius<float, true, false>(x, y, (uint8_t *)pxg, (uint8_t *)pyg, (uint8_t *)out,
                                (uint8_t *)nullptr, (uint8_t *)til.data());
        }
#ifdef V2111_PROBE
        mb1 = g_v2111_mb_enter;
#endif
        std::fprintf(stderr,
                     "  core %2lld ok=%d kAli=%d seg=%d q=[%lld,%lld) nq=%lld mb=%lld | gmsk=+%lld set=+%lld "
                     "get=+%lld dcc=+%lld getgm=+%lld\n",
                     (long long)bid, okE, kAliE, segE, (long long)q0E, (long long)q1E,
                     (long long)(q1E - q0E), mb1 - mb0,
                     g_n_gmsk - s0, g_n_set - s1, g_n_get - s2, g_n_dcc - s3, g_n_get_gm - s4);
    }
    const int canaryBad = canaryOKE();
#ifdef V2111_PROBE
    std::fprintf(stderr, "PROBE enter=%lld seg=%lld rotseg=%lld q=%lld\n",
                 g_v2111_mb_enter, g_v2111_mb_seg, g_v2111_mb_rot, g_v2111_mb_q);
#endif
    std::fprintf(stderr, "SUM: nq=%lld (M=%lld)  enter=%d/%lld  canary_bad=%d\n",
                 (long long)sumNq, (long long)M, nEnter, (long long)BN, canaryBad);

    FILE *fo = std::fopen(argv[2], "wb");
    if (!fo) { std::fprintf(stderr, "open out fail\n"); return 3; }
    std::fprintf(fo, "%lld %lld\n", (long long)M, (long long)K);
    for (int row = 0; row < 2; ++row) {
        for (int64_t i = 0; i < M * K; ++i) {
            std::fprintf(fo, "%lld ", (long long)out[(size_t)row * (size_t)(M * K) + (size_t)i]);
        }
        std::fprintf(fo, "\n");
    }
    std::fclose(fo);
    return (canaryBad == 0) ? 0 : 4;
}
