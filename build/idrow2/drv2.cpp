// =====================================================================
// [v1710 · 行向量写路径计数驱动]  纯 CPU 语义模拟；**不碰真机、不改任何既有文件**
//
// 与 build/research/2dtile/drv.cpp 的差别只有三处，其余逐行照抄（便于与父包读数对齐）：
//   ① `o0` 被顶到 **64 B 对齐**（判题机 GM 恒满足；本地 `std::vector<int64_t>` 是堆指针，
//      16 B 对齐时 `bs` 的第 9 条 `(o0 & 31u) == 0` 会随机为假 ⇒ FACTS §47.3 的"读数随 malloc 漂"）。
//   ② 编译带 `-DIDROW2_DBG` 时，把一块**独立 GM 计数数组**挂到 `a.dbg` 上（父包没有这个成员 ⇒ 那一列不定义该宏）。
//   ③ 跑完把 20 个计数器打成一行 `DBG ...` 到 stderr；A/B 两列的输出文件仍逐字对拍。
//
// 用法: sim <case.txt> <out.txt> <col 0|1> [bn] [qblk] [probe] [bhead]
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

// [v1710] 计数器槽位（与 op_kernel/radius.cpp 里的 slot 号逐条对应，见 build/idrow2/NOTES.md §2）
static const char *SLOT_NAME[20] = {
    "ITER",   // 0  本函数内的 (查询块, 点块) 迭代总数
    "BS",     // 1  bs 为真（攒批 + 归属 + 32B 对齐全过）
    "NSEG",   // 2  !a.seg（非多批）
    "IGNOK",  // 3  !a.ignSame
    "SEGGOK", // 4  !segGate
    "KOK",    // 5  k/ntab 静态条件
    "ROWOK",  // 6  rowOK 为真 → 下面才是"向量写"本身的计数
    "ROWQ",   // 7  rowOK 且本块有命中（nhx > 0）
    "ROW16",  // 8  过了运行期门 nhx >= 16
    "M4N",    // 9  8 槽向量写**执行次数**（关键量）
    "M4SLOT", // 10 Σ(每次向量写的槽数)
    "NHS",    // 11 rowOK 迭代内的 Σnh（可反解每块命中数）
    "NQSUM",  // 12 Σnq（一次完整跑应等于 m）
    "CELLS",  // 13 进 cells 臂
    "GRID",   // 14 RadiusGridScan 被调用
    "GOK",    // 15 RadiusGridScan 返回 true（真的接管）
    "VGATE",  // 16 向量门控臂
    "SEGARM", // 17 逐批 seg 臂
    "SCALAR", // 18 逐查询标量链吃掉的查询数
    "BLKARM", // 19 分块倒置臂
};

#ifdef IDROW2_DBG
static std::vector<int64_t> g_dbg(24, 0);
#endif

// 与 tools/radius_hostsim.py 的 run_kernel 同一套分段：q0 = m*bid/bn（必须与 host 一致）。
template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,
                    int64_t probe, int64_t bhead) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    const int64_t EA  = 8;   // [v1710] 对齐余量：最多要挪 7 个 int64 才能把 o0 顶到 64 B
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + EA), 424242);
    // [v1710] 把 o0 顶到 64 B 对齐（判题机恒真；本地不这么做，`bs` 第 9 条会随 malloc 漂 ⇒ FACTS §47.3）
    const int64_t off = (int64_t)(((64u - ((uint32_t)((uintptr_t)(big.data() + PAD) & 63u))) & 63u) / 8u);
    out.assign((size_t)(2 * E), 777);   // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = big.data() + PAD + off;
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
        a.seg = (a.bx > 1) || (a.by > 1);      // v317/v325 的 SetTiling 门控
        a.probe = (probe != 0);
        a.bhead = (bhead != 0);
        a.qblk = qblk;                         // host 下发的分块宽度（0 = 逐查询扫描）
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;
#ifdef IDROW2_DBG
        a.dbg = g_dbg.data();                  // [v1710] 唯一的差别：挂上计数器
#endif
        RadiusRunRange<DD, FP16>(a);
    }
    for (int64_t t = 0; t < PAD + off; ++t) {
        if (big[(size_t)t] != 424242) {
            fprintf(stderr, "CANARY 前界越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < PAD + EA - off; ++t) {
        if (big[(size_t)(2 * E + PAD + off + t)] != 424242) {
            fprintf(stderr, "CANARY 后界越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + off + t)]; }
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
    int64_t bn    = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t qblk  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t probe = (argc > 6) ? atoll(argv[6]) : 0;
    int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;
    if (bn < 1) { bn = 1; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;
    AscendC::g_wrm_calls[0] = AscendC::g_wrm_calls[1] = 0;
    AscendC::g_wrm_pos[0] = AscendC::g_wrm_pos[1] = 0;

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
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
    fprintf(stderr, "STAT dc=%lld get=%lld set=%lld vec=%lld\n",
            AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_vec);
#ifdef IDROW2_DBG
    for (int s = 0; s < 20; ++s) {
        fprintf(stderr, "DBG %s=%lld\n", SLOT_NAME[s], (long long)g_dbg[(size_t)s]);
    }
#endif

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
