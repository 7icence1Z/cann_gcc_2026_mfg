// =====================================================================
// [v2107 · 本包私有驱动] 让**薄路径**（\`RadiusRunRange<...,SMALL_US=true>\` /
// \`RadiusSmallDirect\`）在本地 CPU 桩上真的跑起来。
//
// 为什么不能直接用 build/research/2dtile/drv.cpp：
//   它调的是 \`RadiusRunRange<DD, FP16>(a)\`（\`SMALL_US\` 默认 **false**）⇒ 永远不进
//   \`RadiusSmallDirect\` ⇒ 本包的改动 A（D=3 解交错）与改动 B（\`Tb\` 4→8）**一次都不会执行**，
//   \`_suite_vec.py\` / \`v1032_pc.py\` 全绿只等于"旧路自比旧路"（AGENTS §9 ⑳ 的同一类盲点）。
//   \`build/\` 里既有脚本是冻结区 ⇒ 另建本目录，不动原驱动一行。
//
// 与父驱动的差异（只有两处）：
//   ① 每个 bid 先按判题机入口（\`KernelRadius::Process\` 快路 L5156-L5199）的**同一套分段**
//      算 \`q0/q1\`（含 \`k%8 != 0\` 时的 \`qa\` 上取整），再直接调
//      \`RadiusSmallDirect<DD,FP16>(a, q0, q1, 0, ze, 0, ze, /*entryFull=*/true)\`；
//   ② stderr 多打一行 \`US4 bid=.. ok=.. nq=.. q0=.. q1=..\`，用来出 AGENTS §9 ⑳ 要求的
//      "每核 ok 计数 + Σnq == m"。
//   某核 \`ok=0\` 时退回父驱动同一条 \`RadiusRunRange<DD,FP16>(a)\`（= 真机 fail-closed 的同一支）。
//
// 用法（与父驱动同参）：sim <case.txt> <out.txt> <col> [bn] [qblk] [probe] [bhead]
// =====================================================================
// =====================================================================
// [v2111 · 本包私有驱动] 从 build/v2107_verify/drv_us4.cpp 整份复制，只改四处：
//   ① run_one 多一个 rot 形参，透传给 RadiusSmallDirect(..., segRot)；
//   ② CLI 第 9 个位置参数 rot（0 = 关 = 父包行为；1 = 开 = 本包的 multiB 支）；
//   ③ 每核 US4 行多打 mb=<本核是否真进 multiB 段>；
//   ④ 收尾多打一行 PROBE（段数 / 旋转段数 / 覆盖查询数）。
// 目的：**同一条用例、同一个进程**里把 A（rot=0 ⇒ multiB 关 ⇒ bx>1 被 fail-closed 打回
// RadiusRunRange = 父包在真机上跑的那条 arm）与 B（rot=1 ⇒ 新支）各跑一遍、逐元素比对
// ⇒ 直接证明"新支 == 父包 arm"，不依赖任何外部 golden 的口径假设。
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

// ---- 64 B 对齐的伪 GM 输出缓冲 ----
// 为什么必须要：RadiusSmallDirect 的入口门里有
//   if (fastW && ((p0 & 31) || (p1 & 31))) return false;      // p0 = o0 + qs0*kk
// 而 std::vector<int64_t> 只有 16 B 对齐（glibc/mingw 的 malloc 保证）==> 薄路径
// **每次都被这道门弹回厚路径**，读数变成"旧路自比旧路"（这本身就是一次真实踩坑）。
// 真机侧同一条门由 KernelRadius::Process 用 out&63 判，判题机 64 B 对齐的 GM 恒过。
// 不用 posix_memalign / _aligned_malloc：mingw 上两者都要额外头文件且不可移植，
// 这里手动 over-alloc + 上取整到 64 B（raw 留着给 free）。
struct GMBuf {
    int64_t *p = nullptr;      // 64 B 对齐的起点
    void *raw = nullptr;       // malloc 原始指针（free 用）
    std::size_t cap = 0;
    void need(std::size_t n) {
        if (n <= cap) { return; }
        if (raw != nullptr) { free(raw); p = nullptr; raw = nullptr; cap = 0; }
        void *r = malloc(n * sizeof(int64_t) + 64u);
        if (r == nullptr) {
            fprintf(stderr, "malloc 失败\n");
            exit(3);
        }
        const uintptr_t a = (reinterpret_cast<uintptr_t>(r) + 63u) & ~(static_cast<uintptr_t>(63u));
        raw = r;
        p = reinterpret_cast<int64_t *>(a);
        cap = n;
    }
    ~GMBuf() { if (raw != nullptr) { free(raw); } }
};

template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,
                    int64_t probe, int64_t bhead, int64_t rot) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    static GMBuf gb;
    gb.need((size_t)(2 * E + 2 * PAD));
    int64_t *big = gb.p;
    for (int64_t t = 0; t < 2 * E + 2 * PAD; ++t) { big[(size_t)t] = 424242; }
    out.assign((size_t)(2 * E), 777);   // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = big + PAD;
    const int64_t ze = c.M * c.K;
    // 与 KernelRadius::Process 快路 L5123-L5126 逐字同式
    const int64_t fk = c.K;
    const int64_t qa = ((fk & 7LL) == 0LL) ? 1LL
                     : (((fk & 3LL) == 0LL) ? 2LL
                     : (((fk & 1LL) == 0LL) ? 4LL : 8LL));
    int64_t nqsum = 0;
    int64_t nok = 0, ncore = 0;
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M;
        a.k = c.K;
        a.bx = (int64_t)c.px.size() - 1;
        a.by = (int64_t)c.py.size() - 1;
        a.n = c.N;
        const int64_t rq0 = c.M * bid / bn;
        const int64_t rq1 = c.M * (bid + 1) / bn;
        if (rq0 >= rq1) { continue; }
        a.q0 = rq0;
        a.q1 = rq1;
        a.r = c.r;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign;
        a.seg = (a.bx > 1) || (a.by > 1);
        a.probe = (probe != 0);
        a.bhead = (bhead != 0);
        a.qblk = qblk;
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;

        //   ---- 判题机入口同款分段（kAli 时两端上取整到 qa 的倍数、末端钳到 m）----
        int64_t q0 = rq0, q1 = rq1;
        const bool kAli = ((fk & 7LL) != 0LL);
        if (kAli) {
            q0 = (q0 + qa - 1) & ~(qa - 1);
            q1 = (q1 + qa - 1) & ~(qa - 1);
            if (q1 > c.M) { q1 = c.M; }
        }
        const int64_t nq = q1 - q0;
        if (nq <= 0) {
            fprintf(stderr, "US4 bid=%lld ok=2 nq=0 q0=%lld q1=%lld (零槽，跳过)\n",
                    (long long)bid, (long long)q0, (long long)q1);
            continue;
        }
        RadiusCoreArgs fa = a;
        fa.q0 = q0;
        fa.q1 = q1;
        long long mb0 = 0;
#ifdef V2111_PROBE
        mb0 = g_v2111_mb_enter;
#endif
        const bool ok = RadiusSmallDirect<DD, FP16>(fa, q0, q1, 0, ze, 0, ze, true, rot != 0);
        long long mbd = 0;
#ifdef V2111_PROBE
        mbd = g_v2111_mb_enter - mb0;
#endif
        fprintf(stderr, "US4 bid=%lld ok=%d nq=%lld q0=%lld q1=%lld mb=%lld\n",
                (long long)bid, ok ? 1 : 0, (long long)nq, (long long)q0, (long long)q1, mbd);
        if (!ok) {
            // 真机 fail-closed 的同一支：用**未上取整**的原始 q0/q1 走父包的全链
            RadiusRunRange<DD, FP16>(a);
            nqsum += nq;
            ++ncore;
            continue;
        }
        ++nok;
        ++ncore;
        nqsum += nq;
    }
    printf("US4SUM bn=%lld core=%lld ok=%lld nq=%lld m=%lld\n", (long long)bn,
           (long long)ncore, (long long)nok, (long long)nqsum, (long long)c.M);
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {
            fprintf(stderr, "CANARY 越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <col 0|1> [bn] [qblk] [probe] [bhead] [rot]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) {
        fprintf(stderr, "打不开用例文件\n");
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

    int64_t bn    = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t qblk  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t probe = (argc > 6) ? atoll(argv[6]) : 0;
    int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;
    const int64_t rot = (argc > 8) ? atoll(argv[8]) : 0;
    if (bn < 1) { bn = 1; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;
    AscendC::g_wrm_calls[0] = AscendC::g_wrm_calls[1] = 0;
    AscendC::g_wrm_pos[0] = AscendC::g_wrm_pos[1] = 0;

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, qblk, probe, bhead, rot); }
        else        { run_one<3, false>(c, out, bn, qblk, probe, bhead, rot); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, qblk, probe, bhead, rot); }
        else        { run_one<2, false>(c, out, bn, qblk, probe, bhead, rot); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
#ifdef V2111_PROBE
    fprintf(stderr, "PROBE enter=%lld seg=%lld rotseg=%lld q=%lld rot=%lld\n",
            g_v2111_mb_enter, g_v2111_mb_seg, g_v2111_mb_rot, g_v2111_mb_q,
            (long long)rot);
#endif
    fprintf(stderr, "STAT dc=%lld get=%lld set=%lld vec=%lld gath=%lld gmsk=%lld\n",
            AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_vec,
            AscendC::g_n_gath, (long long)g_n_gmsk);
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
    return g_fail ? 1 : 0;
}
