// =====================================================================
// [v1962-c3-cells 专用驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 与 build/research/2dtile/drv.cpp 的差别**只有一处**：本文件给每核留了一段
// 插桩探针（`g_pr_*`），用来回答 AGENTS.md §9 ⑳ 要求的两个问题：
//   ① 判题拓扑 bn=40 下，40 个核**是不是都**进了 cells 臂（`enter`）；
//   ② 每核**是不是只扫 1 格**（`cell`）、每核扫了几遍全点（`slabs`）、
//      收尾走的是 `RadiusCellExactFast`（`fastNq`）还是老 `RadiusCellExact`（`slow`）。
// 探针由 build/v1962_c3cells/test_v1962.py 在**拼 TU 时**用文本注入到**副本**里 ——
// 提交包 `ops/radius/v1962-c3-cells/op_kernel/radius.cpp` 里一行插桩都没有。
//
// 用法: drv2 <case.txt> <out.txt> <col> [bn] [qblk] [probe] [bhead]
// 输出：line1 = E，line2 = row0，line3 = row1（与 radius_ref/hostsim 一致）。
// stderr: PROBE bid=... / STAT ... / ST2 ... / ST3 ... / CANARY ...
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#define PR_MAX 128

// ---- 插桩探针（**定义**在拼 TU 时注入的前缀块里，本文件只声明）----
extern long long g_pr_enter[128];
extern long long g_pr_cell[128];
extern long long g_pr_nc[128];
extern long long g_pr_rowsLen[128];
extern long long g_pr_groups[128];
extern long long g_pr_nqSum[128];
extern long long g_pr_fastNq[128];
extern long long g_pr_slow[128];
extern long long g_pr_midflush[128];
extern long long g_pr_slabs[128];
extern long long g_pr_used[128];
extern long long g_pr_epochs[128];
extern long long g_pr_tier[128];
extern long long g_pr_gmask[128];
extern int g_pr_bid;

static void RadC3ProbeReset() {
    for (int i = 0; i < 128; ++i) {
        g_pr_enter[i] = 0; g_pr_cell[i] = 0; g_pr_nc[i] = 0; g_pr_rowsLen[i] = 0;
        g_pr_groups[i] = 0; g_pr_nqSum[i] = 0; g_pr_fastNq[i] = 0; g_pr_slow[i] = 0;
        g_pr_midflush[i] = 0; g_pr_slabs[i] = 0; g_pr_used[i] = 0; g_pr_epochs[i] = 0;
        g_pr_tier[i] = -1; g_pr_gmask[i] = 0;
    }
}

static void RadC3ProbeDump(int64_t bid, int64_t q0, int64_t q1) {
    const int b = (int)bid;
    fprintf(stderr,
            "PROBE bid=%d q0=%lld q1=%lld enter=%lld nc=%lld cell=%lld rowsLen=%lld "
            "epochs=%lld groups=%lld nqSum=%lld slabs=%lld fastNq=%lld slow=%lld midflush=%lld used=%lld "
            "tier=%lld gmask=%lld\n",
            b, (long long)q0, (long long)q1,
            g_pr_enter[b], g_pr_nc[b], g_pr_cell[b], g_pr_rowsLen[b], g_pr_epochs[b],
            g_pr_groups[b], g_pr_nqSum[b], g_pr_slabs[b], g_pr_fastNq[b],
            g_pr_slow[b], g_pr_midflush[b], g_pr_used[b], g_pr_tier[b], g_pr_gmask[b]);
}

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

// 与 tools/radius_hostsim.py 的 run_kernel 同一套分段：q0 = m*bid/bn（必须与 host 一致）。
// 写守卫按"快路"放开（a0=0,b0=E,a1=0,b1=E）。
template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,
                    int64_t probe, int64_t bhead) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    // 真机上游给 `out` 的是**对齐的 GM 指针**（`RadiusQueryCells` 入口有 `o0 & 63 == 0` 闸）。
    // 这里必须显式对齐：`big.data()+PAD` 只在 `big` 正好 512 B 对齐时才对齐，而 <128 KB 的
    // malloc 只保证 16 B ⇒ 不对齐时 cells 臂会被入口闸 fail-closed 挡回去（**驱动假象**，
    // 见 2026-11-28 的教训：`m=768/k=16` 全被挡、`m=1023/k=32` 因为分配大到 mmap 而恰好对齐）。
    const size_t want = (size_t)(2 * E + 2 * PAD) + 16;
    std::vector<int64_t> big(want, 424242);
    size_t off = (size_t)PAD;
    {
        uintptr_t p = (uintptr_t)(big.data() + off);
        if (p & 63u) { off += (size_t)(64u - (p & 63u)) / 8u; }
    }
    out.assign((size_t)(2 * E), 777);   // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = big.data() + off;
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M;
        a.k = c.K;
        a.bx = (int64_t)c.px.size() - 1;
        a.by = (int64_t)c.py.size() - 1;
        a.n = c.N;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        if (a.q0 >= a.q1) { continue; }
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
        g_pr_bid = (int)bid;
        RadC3ProbeReset();
        RadiusRunRange<DD, FP16>(a);
        RadC3ProbeDump(bid, a.q0, a.q1);
    }
    for (int64_t t = 0; t < (int64_t)off; ++t) {
        if (big[(size_t)t] != 424242) {
            fprintf(stderr, "CANARY 前越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)(off + 2 * E + t)] != 424242) {
            fprintf(stderr, "CANARY 后越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(off + t)]; }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <col> [bn] [qblk] [probe] [bhead]\n", argv[0]);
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

    int64_t bn    = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t qblk  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t probe = (argc > 6) ? atoll(argv[6]) : 0;
    int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;
    if (bn < 1) { bn = 1; }
    if (bn > PR_MAX) { bn = PR_MAX; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, qblk, probe, bhead); }
        else        { run_one<3, false>(c, out, bn, qblk, probe, bhead); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, qblk, probe, bhead); }
        else        { run_one<2, false>(c, out, bn, qblk, probe, bhead); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)E);
        return 2;
    }
    fprintf(stderr, "STAT dc=%lld get=%lld set=%lld vec=%lld\n",
            AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_vec);
    fprintf(stderr, "ST2 gath=%lld dcCalls=%lld sf=%lld wait=%lld bar=%lld getGM=%lld\n",
            AscendC::g_n_gath, AscendC::g_n_dcc, AscendC::g_n_sf, AscendC::g_n_wait,
            AscendC::g_n_bar, AscendC::g_n_get_gm);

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
