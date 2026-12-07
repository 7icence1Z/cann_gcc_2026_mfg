// =====================================================================
// [v2006-us4-fast 专用驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 为什么必须另建一个驱动（**这是本包唯一的机制门禁**）：
//   `build/research/2dtile/drv.cpp` 调的是 `RadiusRunRange<DD,FP16>(a)` ⇒ 模板第三参
//   `SMALL_US` 取默认 **false** ⇒ `if constexpr (SMALL_US) RadiusSmallDirect(...)` 那段
//   **一次都不实例化**。于是 `build/_suite_vec.py` 的 29 用例对 `RadiusSmallDirect` 内部
//   的任何改动**零覆盖**（只证明"别处没被我改坏"）。
//   本驱动逐字复刻 `radius()` 快路（op_kernel/radius.cpp L4061–4135）的窗口算法，
//   在同一套伪 UB / 伪向量 API 下**真的**调用 `RadiusSmallDirect<DD,FP16>`，
//   并打印每核 ok=0/1 计数与 Σnq 校验（AGENTS §9 第 20 条的要求）。
//
// 与真快路的逐条同构（行号为 radius.cpp 父包/本包同一处）：
//   kAli  = (K & 7) != 0；qa = kk%8==0?1 : kk%4==0?2 : kk%2==0?4 : 8；kpad0 = ceil8(K)
//   kAli 时 q0/q1 **外扩**到 qa 的倍数并夹到 fm（引理 1 保证无缝不重叠）
//   ze = fm*fk（o0 行长度）；fa.o1 = fa.o0 + ze；entryFull = true（端点由我们按 qa 算出）
//   容量闸：kAli ⇒ maxNq*kpad0 <= 1024 ；!kAli ⇒ nq <= 16 && nq*fk <= 1024
//   decline（返回 false）⇒ 回落 `RadiusRunRange<DD,FP16>(a)`（= 出厂路径），保证输出仍然正确
//
// 用法: drv_small <case.txt> <out.txt> <col(忽略)> [bn] [qblk] [probe] [bhead]
//       输出格式与 drv.cpp 逐字相同（line1 = E，line2/3 = 两行 E 个 token）⇒
//       可以直接用 ab2dt.py 的 run()/cmp_bytes() 去比。
// stderr: STAT/ST2/ST3 计数器（与 drv.cpp 同名，便于与父包同口径对比）+
//         SMALL cores=<核数> ok=<进快路的核数> sumNq=<Σnq> m=<M>（Σnq == m 必须成立）
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

struct CaseIn {
    int64_t N = 0, M = 0, D = 2, K = 0;
    float r = 0.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
};

static std::string io_tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> io_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned x = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &x);
        v[i] = (uint8_t)x;
    }
    return v;
}

static int g_fail = 0;

// 每核统计（stderr 打印用；真机读不到，只是本地机制证据）
struct SmallStat {
    int64_t cores = 0;    // 有活的核数（q0<q1）
    int64_t ok = 0;       // 真的进了 RadiusSmallDirect 的核数
    int64_t empty = 0;    // `k%8!=0` 时 `qa` 外扩把窗口推成空的核数（真机也是 `return`，合法）
    int64_t sumNq = 0;    // 进快路的核的 Σnq（必须 == M，否则说明有查询没人写）
};

template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, SmallStat &st) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    //   `o0` 必须 **64 B 对齐**：`RadiusSmallDirect` 有两条"落盘基址"闸
    //     · 32 B（radius.cpp L2376-2379，`k % 8 == 0` 支）
    //     · 64 B（L2388-2392，`k % 8 != 0` 支 = `entryFull` 的接缝复核）
    //   两条都要求 `a.o0` 本身按此对齐（偏移 `sLo*8 = q0*kk*8` 由引理保证是 64 B 倍数）。
    //   真机 out 是 512 B 对齐的 GM ⇒ 恒真；本地 `std::vector<int64_t>` 只给 8/16 B，
    //   **不抬会让所有核 decline**（本探针第一版就踩了：`ok=0`、`gmsk=0`）。
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 16), 424242);
    size_t shift = 0;
    while (((reinterpret_cast<uintptr_t>(big.data() + PAD + shift)) & 63u) != 0u) { ++shift; }
    const size_t bIdx = (size_t)PAD + shift;
    out.assign((size_t)(2 * E), 777);   // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = big.data() + bIdx;

    const int64_t fm = c.M;
    const int64_t fk = c.K;
    const int64_t ze = fm * fk;                 // = radius() 快路的 ze
    const int64_t bx = (int64_t)c.px.size() - 1;
    const int64_t by = (int64_t)c.py.size() - 1;

    for (int64_t bid = 0; bid < bn; ++bid) {
        const int64_t rawq0 = fm * bid / bn;
        const int64_t rawq1 = fm * (bid + 1) / bn;
        if (rawq0 >= rawq1) { continue; }
        ++st.cores;

        RadiusCoreArgs a;
        a.m = fm;
        a.k = fk;
        a.bx = bx;
        a.by = by;
        a.n = c.N;
        a.q0 = rawq0;
        a.q1 = rawq1;
        a.r = c.r;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign;
        a.seg = (bx > 1) || (by > 1);
        a.probe = false;
        a.bhead = false;
        a.qblk = 0;
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;
        a.n0 = 0;
        a.head = 0;

        bool took = false;
#ifdef RADIUS_HAVE_VEC
        {
            // ---- 逐字复刻 radius() 快路 L4040–4135 的窗口与闸门 ----
            const bool kAli = ((fk & 7) != 0);
            const int64_t qa = ((fk & 7LL) == 0LL) ? 1LL
                             : (((fk & 3LL) == 0LL) ? 2LL
                             : (((fk & 1LL) == 0LL) ? 4LL : 8LL));
            const int64_t kpad0 = (fk + 7LL) & ~7LL;
            const bool fastOK =
                (bx == 1) && (c.N >= 64) && (c.N <= 2048) && (fk > 0) && (fk <= 64) &&
                (c.D == 2 || c.D == 3) && (c.r > 0.0f) && (c.r * c.r <= 3.402823466e38f);
            bool okEnt = true;
            int64_t q0 = rawq0, q1 = rawq1;
            if (fastOK && kAli) {
                q0 = ((rawq0 + qa - 1LL) / qa) * qa;
                q1 = ((rawq1 + qa - 1LL) / qa) * qa;
                if (q1 > fm) { q1 = fm; }
                const int64_t maxNq = (fm + bn - 1LL) / bn + qa;
                if (((ze & 7LL) != 0LL) || (maxNq * kpad0 > 1024LL)) { okEnt = false; }
            }
            const int64_t nq = q1 - q0;
            if (fastOK && okEnt && nq <= 0) {
                //   真机入口在 `nq <= 0` 时直接 `return`（radius.cpp L4099-4101）⇒ 本核零槽可写。
                //   `k % 8 != 0` 的 `qa` 外扩会**合法地**造成空核（如 k=13 ⇒ qa=8、m=64、bn=20
                //   ⇒ 只有 8 个核拿到 nq=8，其余 12 个窗口被推到空）⇒ 空核不算回退。
                ++st.empty;
            }
            if (fastOK && okEnt && nq > 0 && (kAli || (nq <= 16 && nq * fk <= 1024))) {
                RadiusCoreArgs fa = a;
                fa.q0 = q0;
                fa.q1 = q1;
                bool hit = RadiusSmallDirect<DD, FP16>(fa, q0, q1, 0, ze, 0, ze, true);
                if (hit) {
                    took = true;
                    ++st.ok;
                    st.sumNq += nq;
                }
            }
        }
#endif
        if (!took) {
            // decline（或 A 列）⇒ 出厂路径；输出仍然正确，只是**没测到**快路
            RadiusRunRange<DD, FP16>(a);
        }
    }

    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != 424242 || big[bIdx + (size_t)(2 * E) + (size_t)t] != 424242) {
            fprintf(stderr, "CANARY 越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (size_t t = (size_t)PAD; t < bIdx; ++t) {
        if (big[t] != 424242) {
            fprintf(stderr, "CANARY 对齐填充被写 E=%lld\n", (long long)E);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[bIdx + (size_t)t]; }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <col 0|1> [bn] [qblk] [probe] [bhead]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) {
        fprintf(stderr, "打不开用例文件: %s\n", argv[1]);
        return 2;
    }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) {
        std::string tok = io_tok(f);
        if (tok.empty()) {
            fprintf(stderr, "用例文件在第 %d 个 token 处截断\n", i + 1);
            fclose(f);
            return 2;
        }
        t.push_back(tok);
    }
    CaseIn c;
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
    for (int64_t i = 0; i <= bx; ++i) { c.px[(size_t)i] = atoll(io_tok(f).c_str()); }
    c.py.resize((size_t)by + 1);
    for (int64_t i = 0; i <= by; ++i) { c.py[(size_t)i] = atoll(io_tok(f).c_str()); }
    c.xbuf = io_unhex(io_tok(f));
    c.ybuf = io_unhex(io_tok(f));
    fclose(f);

    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N * c.D * isz ||
        (int64_t)c.ybuf.size() != c.M * c.D * isz) {
        fprintf(stderr, "x/y 字节数不匹配 N*D*isz\n");
        return 2;
    }
    int64_t bn = (argc > 4) ? atoll(argv[4]) : 1;
    if (bn < 1) { bn = 1; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;

    std::vector<int64_t> out;
    SmallStat st;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, st); }
        else        { run_one<3, false>(c, out, bn, st); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, st); }
        else        { run_one<2, false>(c, out, bn, st); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }

    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
    fprintf(stderr, "STAT dc=%lld get=%lld set=%lld vec=%lld\n",
            AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_vec);
    fprintf(stderr, "STAT gath=%lld dcCalls=%lld sf=%lld wait=%lld bar=%lld getGM=%lld wrmCalls=%ld\n",
            AscendC::g_n_gath, AscendC::g_n_dcc, AscendC::g_n_sf, AscendC::g_n_wait,
            AscendC::g_n_bar, AscendC::g_n_get_gm,
            AscendC::g_wrm_inv[0] + AscendC::g_wrm_inv[1]);
    fprintf(stderr, "STAT cmp=%lld gmsk=%lld cvi=%lld\n",
            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);
    fprintf(stderr, "STAT cores=%lld ok=%lld empty=%lld sumNq=%lld m=%lld bn=%lld\n",
            (long long)st.cores, (long long)st.ok, (long long)st.empty, (long long)st.sumNq,
            (long long)c.M, (long long)bn);

    FILE *o = fopen(argv[2], "wb");
    if (!o) {
        fprintf(stderr, "打不开输出文件: %s\n", argv[2]);
        return 2;
    }
    fprintf(o, "%lld\n", (long long)E);
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)i]); }
    fprintf(o, "\n");
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)(E + i)]); }
    fprintf(o, "\n");
    fclose(o);
    return (g_fail == 0) ? 0 : 1;
}
