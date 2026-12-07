// =====================================================================
// [v1940 · 入口直通真编译/真执行驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 与 build/research/2dtile/drv.cpp 的区别（这是本文件存在的唯一理由）：
//   drv.cpp 只调 `RadiusRunRange<DD, FP16>(a)`（CORE 段内的算法本体），**从不实例化**
//   `KernelRadius<>::Process()`，也从不碰 `radius<DT_X, SMALL_US>(...)` 这个 kernel 入口
//   ⇒ 常设五门 + v1930/v1931 专项门禁对 **入口段（v1933 的 SMALL_US 直通）零编译覆盖**。
//   本驱动把**整份入口**（`KernelRadius` 类 + `radius<DT_X, SMALL_US>` 模板，即 v1923 的
//   "[CORE-END] 之后到文件末尾"那一段，逐字不删）拼进 TU 并**真的调用它**：
//     ① 首次让入口段拿到 rc=0 的编译证据（此前本地一次都没编过）；
//     ② 真的跑 `DataCopyPad(tiling 48 B) + 12 条 UB 标量读 + fastOK 闸 + RadiusSmallDirect + return`；
//     ③ 拿 `tools/radius_ref.py` 的 golden 逐 token 对拍（不是与另一列自比）。
//
// 用法（口径与 ab2dt.run 完全一致，故 test_v1940_entry.py 可以直接复用 ab.run）：
//      sim <case.txt> <out.txt> <col忽略> [bn] [qblk] [spin] [bhead]
//   bn    = 模拟的 blockDim（判题机 µs 四格 20 / ms 三格 40）
//   spin  = 写进tiling 的 spin（**非 0 ⇒ fastOK 必然为假 ⇒ 走落回原路**，这是快路的负对照）
// 输出格式：line1 = E，line2 = row0 的 E 个，line3 = row1 的 E 个（与 radius_ref 一致）。
// stderr：ENTRY fast=/fallback=/nq0=/mte2=（入口三个出口的执行次数，证明"真跑的是哪一条"）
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

// 把 src 拷进一个按 `align` 字节对齐的位置（快路的 `(x&31)==0` / `(out&63)==0` 是硬闸，
//   若用 vector 的默认 8 B 对齐，快路会**静默不触发** ⇒ 全部读数退化成"落回原路"）。
static uint8_t *aligned_copy(const std::vector<uint8_t> &src, std::vector<uint8_t> &hold,
                             int64_t align, int64_t pad) {
    hold.assign(src.size() + (size_t)align + (size_t)(2 * pad), 0xCD);
    uintptr_t base = (uintptr_t)hold.data() + (uintptr_t)pad;
    uintptr_t p = (base + (uintptr_t)align - 1u) & ~((uintptr_t)align - 1u);
    memcpy((void *)p, src.data(), src.size());
    return (uint8_t *)p;
}

template <typename DT>
static void run_entry(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk, int64_t spin) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;                       // 64 槽 = 512 B 护栏，抓越界写
    const int64_t bx = (int64_t)c.px.size() - 1;
    const int64_t by = (int64_t)c.py.size() - 1;

    std::vector<uint8_t> hx, hy;
    uint8_t *xp = aligned_copy(c.xbuf, hx, 32, 64);
    uint8_t *yp = aligned_copy(c.ybuf, hy, 32, 64);

    // out 必须 64 B 对齐（快路闸），两侧各留 PAD 槽护栏
    std::vector<int64_t> raw((size_t)(2 * E + 2 * PAD + 16), 424242);
    int64_t *base = raw.data() + PAD;             // 前置 PAD 槽即护栏（保证 o[-PAD..] 落在 raw 内）
    int64_t *o = base + ((int64_t)((64u - ((uintptr_t)base & 63u)) & 63u)) / 8;
    out.assign((size_t)(2 * E), 777);             // 777 = 未写哨兵

    RadiusTilingData td;
    memset(&td, 0, sizeof(td));
    td.n = (uint32_t)c.N;
    td.m = (uint32_t)c.M;
    td.d = (uint32_t)c.D;
    td.k = (uint32_t)c.K;
    td.bx = (uint32_t)bx;
    td.by = (uint32_t)by;
    td.isFp16 = c.fp16 ? 1u : 0u;
    td.ignoreSame = c.ign ? 1u : 0u;
    td.r = c.r;
    td.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
    td.spin = (uint32_t)spin;
    td.qblk = (uint32_t)qblk;

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    g_v1940_fast = g_v1940_fallback = g_v1940_nq0 = 0;

    for (int64_t bid = 0; bid < bn; ++bid) {
        g_v1940_bn = bn;
        g_v1940_bid = bid;
        // ★ 真调 kernel 入口（SMALL_US = true ⇔ µs 四格的 tiling key 第二维）
        radius<DT, true>(reinterpret_cast<GM_ADDR>(xp), reinterpret_cast<GM_ADDR>(yp),
                         reinterpret_cast<GM_ADDR>(c.px.data()),
                         reinterpret_cast<GM_ADDR>(c.py.data()),
                         reinterpret_cast<GM_ADDR>(o), nullptr,
                         reinterpret_cast<GM_ADDR>(&td));
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (o[-PAD + t] != 424242 || o[2 * E + t] != 424242) {
            fprintf(stderr, "CANARY 越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = o[t]; }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <col> [bn] [qblk] [spin] [bhead]\n", argv[0]);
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
    int64_t bn   = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t qblk = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t spin = (argc > 6) ? atoll(argv[6]) : 0;
    if (bn < 1) { bn = 1; }

    std::vector<int64_t> out;
    if (c.D != 2 && c.D != 3) {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    if (c.fp16) { run_entry<half>(c, out, bn, qblk, spin); }
    else        { run_entry<float>(c, out, bn, qblk, spin); }

    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
    fprintf(stderr, "ENTRY fast=%lld fallback=%lld nq0=%lld mte2=%lld get=%lld vec=%lld\n",
            g_v1940_fast, g_v1940_fallback, g_v1940_nq0, AscendC::g_n_dc,
            AscendC::g_n_get, AscendC::g_n_vec);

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
