// =====================================================================
// [v1950] 专用对拍驱动（由 build/v1950_combo/test_v1950.py 拼进 TU）
//
// 四个 mode（同一个 TU 里只装一列，列由 Python 决定是否 #define RADIUS_HAVE_VEC）：
//   mode 0 = 参考列：**不定义** RADIUS_HAVE_VEC ⇒ 逐查询标量链（出厂路径）
//   mode 1 = 直通入口：逐核复刻 `radius(...)` 入口快路的控制流，命中就直调
//            `RadiusSmallDirect` 并 return（与包内入口逐条同式，门口表达式**从源码原文抽出**）
//   mode 2 = cells 臂：`RadiusQueryCells<DD,FP16>` 直调
//   mode 3 = 分段向量臂：`RadiusRunSegVec<DD,FP16>` 直调（v1950 合入 B 的那条）
//
// 用法： drv1950 <case.txt> <out.txt> <mode> [bn] [xoff] [outoff] [spin]
//   xoff/outoff = 故意把 GM 基址挪几个字节（负向用例：门口必须 fail-closed）
// stderr： FASTOK=0/1（mode 1）、CORE 表（每核 q0/q1/nq/ok）、STAT 汇总
// out： 第一行 E，第二行 row0 的 E 个，第三行 row1 的 E 个（与 radius_ref.load_out 兼容）
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

struct V1950Case {
    int64_t N = 0, M = 0, D = 2, K = 0;
    float r = 0.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xb, yb;
};

static std::string v1950_tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> v1950_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned t = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &t);
        v[i] = (uint8_t)t;
    }
    return v;
}

// 从一块 over-allocated 池里按 a 字节对齐切一段（避免依赖 std::aligned_alloc）
static uint8_t *v1950_align(std::vector<uint8_t> &pool, size_t off, size_t a) {
    uintptr_t p = (uintptr_t)pool.data() + (uintptr_t)off;
    p = (p + (uintptr_t)a - 1u) & ~((uintptr_t)a - 1u);
    return (uint8_t *)p;
}

static int64_t g_cores = 0, g_nqsum = 0, g_hit = 0;

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <mode> [bn] [xoff] [outoff] [spin]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) { fprintf(stderr, "打不开用例 %s\n", argv[1]); return 2; }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) {
        std::string s = v1950_tok(f);
        if (s.empty()) { fprintf(stderr, "用例截断 @%d\n", i + 1); fclose(f); return 2; }
        t.push_back(s);
    }
    V1950Case c;
    c.N = atoll(t[0].c_str());
    c.M = atoll(t[1].c_str());
    c.D = atoll(t[2].c_str());
    c.K = atoll(t[3].c_str());
    c.ign = (atoll(t[4].c_str()) != 0);
    c.fp16 = (t[5] == "f16");
    c.r = (float)strtod(t[6].c_str(), nullptr);
    const int64_t bx = atoll(t[7].c_str());
    const int64_t by = atoll(t[8].c_str());
    c.px.resize((size_t)bx + 1);
    for (int64_t i = 0; i <= bx; ++i) { c.px[(size_t)i] = atoll(v1950_tok(f).c_str()); }
    c.py.resize((size_t)by + 1);
    for (int64_t i = 0; i <= by; ++i) { c.py[(size_t)i] = atoll(v1950_tok(f).c_str()); }
    c.xb = v1950_unhex(v1950_tok(f));
    c.yb = v1950_unhex(v1950_tok(f));
    fclose(f);

    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xb.size() != c.N * c.D * isz || (int64_t)c.yb.size() != c.M * c.D * isz) {
        fprintf(stderr, "x/y 字节数不匹配\n");
        return 2;
    }

    const int64_t mode = atoll(argv[3]);
    int64_t bn    = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t xoff  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t ooff  = (argc > 6) ? atoll(argv[6]) : 0;
    int64_t spin  = (argc > 7) ? atoll(argv[7]) : 0;
    if (bn < 1) { bn = 1; }

    // ---- GM 缓冲：全部 64 B 对齐 + 可选偏移（负向用例）----
    std::vector<uint8_t> xpool((size_t)(c.N * c.D * isz) + 256);
    std::vector<uint8_t> ypool((size_t)(c.M * c.D * isz) + 256);
    std::vector<uint8_t> opool((size_t)(2 * c.M * c.K * 8) + 512);
    std::vector<uint8_t> ppool((size_t)(c.px.size() + c.py.size() + 8) * 8 + 256);
    uint8_t *xb = v1950_align(xpool, 0, 64) + xoff;
    uint8_t *yb = v1950_align(ypool, 0, 64);
    memcpy(xb, c.xb.data(), c.xb.size());
    memcpy(yb, c.yb.data(), c.yb.size());
    int64_t *op = (int64_t *)v1950_align(opool, 0, 64);
    const int64_t E = c.M * c.K;
    for (int64_t i = 0; i < 2 * E + 8; ++i) { op[i] = 777; }
    int64_t *o0 = (int64_t *)((uint8_t *)op + ooff);
    int64_t *o1 = o0 + E;
    int64_t *pxp = (int64_t *)v1950_align(ppool, 0, 64);
    for (size_t i = 0; i < c.px.size(); ++i) { pxp[i] = c.px[i]; }
    int64_t *pyp = pxp + c.px.size();
    for (size_t i = 0; i < c.py.size(); ++i) { pyp[i] = c.py[i]; }

    __gm__ uint8_t *xg = reinterpret_cast<__gm__ uint8_t *>(xb);
    __gm__ uint8_t *yg = reinterpret_cast<__gm__ uint8_t *>(yb);
    __gm__ int64_t *pxg = reinterpret_cast<__gm__ int64_t *>(pxp);
    __gm__ int64_t *pyg = reinterpret_cast<__gm__ int64_t *>(pyp);
    __gm__ int64_t *og = reinterpret_cast<__gm__ int64_t *>(o0);

    const float r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;

#define V1950_FILL_ARGS(aa)                                          \
    do {                                                             \
        (aa).m = c.M; (aa).k = c.K; (aa).bx = bx; (aa).by = by;      \
        (aa).n = c.N; (aa).r = c.r; (aa).r2 = r2;                    \
        (aa).ignSame = c.ign; (aa).seg = (bx > 1) || (by > 1);       \
        (aa).probe = false; (aa).bhead = false; (aa).qblk = 0;       \
        (aa).x = xg; (aa).y = yg; (aa).px = pxg; (aa).py = pyg;      \
        (aa).o0 = og; (aa).o1 = og + E;                              \
    } while (0)

    int rc = 0;
    if (mode == 0) {
        // ---- 参考列：逐查询标量链（与 Process() 的 off==0 快路同参数）----
        for (int64_t bid = 0; bid < bn; ++bid) {
            const int64_t q0 = c.M * bid / bn, q1 = c.M * (bid + 1) / bn;
            const int64_t nq = q1 - q0;
            fprintf(stderr, "CORE bid=%lld q0=%lld q1=%lld nq=%lld ok=1\n",
                    (long long)bid, (long long)q0, (long long)q1, (long long)nq);
            ++g_cores; g_nqsum += nq;
            if (q0 >= q1) { continue; }
            RadiusCoreArgs a;
            V1950_FILL_ARGS(a);
            a.q0 = q0; a.q1 = q1;
            if (c.D == 3) {
                if (c.fp16) { RadiusRunRange<3, true>(a, q0, q1, 0, E, 0, E); }
                else        { RadiusRunRange<3, false>(a, q0, q1, 0, E, 0, E); }
            } else {
                if (c.fp16) { RadiusRunRange<2, true>(a, q0, q1, 0, E, 0, E); }
                else        { RadiusRunRange<2, false>(a, q0, q1, 0, E, 0, E); }
            }
        }
    } else if (mode == 1) {
        // ---- 直通入口：门口表达式 EntryFastOK 由 Python 从包内源码原文抽出 ----
        const uint32_t tvN = (uint32_t)c.N, tvM = (uint32_t)c.M, tvD = (uint32_t)c.D;
        const uint32_t tvK = (uint32_t)c.K, tvBx = (uint32_t)bx, tvBy = (uint32_t)by;
        const uint32_t tvFp16 = c.fp16 ? 1u : 0u, tvIgn = c.ign ? 1u : 0u;
        const uint32_t tvSpin = (uint32_t)spin, tvQblk = 0u;
        const bool fastOK = EntryFastOK(tvN, tvM, tvD, tvK, tvBx, tvBy, r2, c.r, tvSpin,
                                        (const void *)xb, (const void *)o0);
        fprintf(stderr, "FASTOK=%d\n", fastOK ? 1 : 0);
        (void)tvFp16; (void)tvIgn; (void)tvQblk;
#ifdef RADIUS_HAVE_VEC
        if (fastOK) {
            for (int64_t bid = 0; bid < bn; ++bid) {
                const int64_t q0 = c.M * bid / bn, q1 = c.M * (bid + 1) / bn;
                const int64_t nq = q1 - q0;
                int ok = 0;
                if (nq > 0) {
                    const int64_t ze = c.M * c.K;
                    if (nq <= 16 && nq * c.K <= 1024) {
                        RadiusCoreArgs fa;
                        V1950_FILL_ARGS(fa);
                        fa.q0 = q0; fa.q1 = q1;
                        if (c.D == 3) {
                            if (c.fp16) { ok = RadiusSmallDirect<3, true>(fa, q0, q1, 0, ze, 0, ze) ? 1 : 0; }
                            else        { ok = RadiusSmallDirect<3, false>(fa, q0, q1, 0, ze, 0, ze) ? 1 : 0; }
                        } else {
                            if (c.fp16) { ok = RadiusSmallDirect<2, true>(fa, q0, q1, 0, ze, 0, ze) ? 1 : 0; }
                            else        { ok = RadiusSmallDirect<2, false>(fa, q0, q1, 0, ze, 0, ze) ? 1 : 0; }
                        }
                    }
                } else {
                    ok = 1;   // 与入口 `if (nq <= 0) return;` 同义：本核零槽可写
                }
                fprintf(stderr, "CORE bid=%lld q0=%lld q1=%lld nq=%lld ok=%d\n",
                        (long long)bid, (long long)q0, (long long)q1, (long long)nq, ok);
                ++g_cores; g_nqsum += nq; g_hit += ok;
            }
        } else {
            rc = 3;   // 门口拒 ⇒ 快路不跑（负向用例靠这个）
        }
#else
        rc = 4;
        fprintf(stderr, "mode 1 需要 RADIUS_HAVE_VEC\n");
#endif
    } else if (mode == 2 || mode == 3) {
#ifdef RADIUS_HAVE_VEC
        for (int64_t bid = 0; bid < bn; ++bid) {
            const int64_t q0 = c.M * bid / bn, q1 = c.M * (bid + 1) / bn;
            const int64_t nq = q1 - q0;
            int ok = 0;
            RadiusCoreArgs a;
            V1950_FILL_ARGS(a);
            a.q0 = q0; a.q1 = q1;
            if (mode == 2) {
                if (c.D == 3) {
                    if (c.fp16) { ok = RadiusQueryCells<3, true>(a, q0, q1, 0, E, 0, E) ? 1 : 0; }
                    else        { ok = RadiusQueryCells<3, false>(a, q0, q1, 0, E, 0, E) ? 1 : 0; }
                } else {
                    if (c.fp16) { ok = RadiusQueryCells<2, true>(a, q0, q1, 0, E, 0, E) ? 1 : 0; }
                    else        { ok = RadiusQueryCells<2, false>(a, q0, q1, 0, E, 0, E) ? 1 : 0; }
                }
            } else {
                if (c.D == 3) {
                    if (c.fp16) { ok = RadiusRunSegVec<3, true>(a, q0, q1, 0, E, 0, E) ? 1 : 0; }
                    else        { ok = RadiusRunSegVec<3, false>(a, q0, q1, 0, E, 0, E) ? 1 : 0; }
                } else {
                    if (c.fp16) { ok = RadiusRunSegVec<2, true>(a, q0, q1, 0, E, 0, E) ? 1 : 0; }
                    else        { ok = RadiusRunSegVec<2, false>(a, q0, q1, 0, E, 0, E) ? 1 : 0; }
                }
            }
            fprintf(stderr, "CORE bid=%lld q0=%lld q1=%lld nq=%lld ok=%d\n",
                    (long long)bid, (long long)q0, (long long)q1, (long long)nq, ok);
            ++g_cores; g_nqsum += nq; g_hit += ok;
        }
#else
        rc = 4;
        fprintf(stderr, "mode %lld 需要 RADIUS_HAVE_VEC\n", (long long)mode);
#endif
    } else {
        fprintf(stderr, "未知 mode\n");
        return 2;
    }

    // 越界写金丝雀（op 池尾部 8 个槽必须是 777）
    for (int64_t i = 0; i < 8; ++i) {
        if (op[2 * E + i] != 777) { fprintf(stderr, "CANARY 越界写\n"); rc = 5; }
    }

    FILE *of = fopen(argv[2], "wb");
    if (!of) { fprintf(stderr, "写不了 out\n"); return 2; }
    fprintf(of, "%lld\n", (long long)E);
    for (int64_t i = 0; i < 2 * E; ++i) {
        fprintf(of, "%lld%c", (long long)op[i], (i + 1 == E || i + 1 == 2 * E) ? '\n' : ' ');
    }
    fclose(of);

    fprintf(stderr, "STAT mode=%lld bn=%lld cores=%lld nqsum=%lld hit=%lld\n",
            (long long)mode, (long long)bn, (long long)g_cores, (long long)g_nqsum, (long long)g_hit);
    return rc;
}
