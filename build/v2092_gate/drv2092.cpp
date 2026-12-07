// =====================================================================
// [v2089-c6-tier2 专用驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 唯一目的：**直接**打 `RadiusUbDirect<2,false>`（不经过任何路由/预算闸），
// 同时保留 `RadiusRunRange` 的生产臂集合作为第二列对照。两条入口由 argv 的 mode 选：
//
//   mode 0 (prod)  `RadiusRunRange<DD,FP16,false,false>(a, a.q0, a.q1, 0, LZ, 0, LZ)`  ← 生产臂集合
//   mode 1 (ubd)   `RadiusUbDirect<DD,FP16>(a, a.q0, a.q1, 0, LZ, 0, LZ)`；
//                  真兑现（返回 true）⇒ 本核的槽由它写完；decline ⇒ 逐位回落 mode 0。
//                  用途：验证本包**唯一改动**（新增 `[0,1024)` 第二档批量预扫 TB2=4/B2=1024）的输出
//                  与朴素全扫 golden 逐字节相同，并且**真的进了臂**（hit>0）。
//
// 为什么必须绕过 `radius()` 入口：`RadiusUbDirect` 在 `RadiusRunRange` 里排在 cells 臂之后，
//   且入口还有 `armWorth`/`bn` 等一跳；直接调它才能保证"边界矩阵里每一条都真的打到这个模板"。
//   ⚠️ 这也意味着：本驱动**不**证明"生产入口会把 c6 分派给它" —— 那是父包既有路由（NOTES §5 已登记）。
//
// 关键点（父包驱动 drv2083 没做的事）：`RadiusUbDirect` 用的是 `a.bn`/`a.bid`
//   （全局等分，L2754-2762），**不是** `a.q0/a.q1` ⇒ 本驱动必须把 bn/bid 一起喂进去，
//   否则 L2756 的 `bn_u <= 0` 会让它**永远 decline**，而"输出和基线一样"就变成零证据。
//
// ⚠️ 本地覆盖不到：真机性能、真机 32 B 对齐规则（§4 第 1 条）、`Process()` 的分派。
//
// 用法: drv2085 <case.txt> <out.txt> <mode 0|1> [bn]
// 输出格式：line1 = E，line2 = row0 的 E 个，line3 = row1 的 E 个（与 radius_ref 一致）。
// stderr:  STAT mode=.. hit=.. fb=.. skip=.. vec=.. gmsk=..
//          PROBE q=.. fast=.. t2grp=.. t2q=.. t2hit=.. g16=.. g8=.. g4=.. g1=..（`-DV2089_MPROBE` 才打印；
//                  q/fast 是**核内**实测：每组的 `gn` 与 `popcount(fastMask)` 之和，
//                  t2grp/t2q/t2hit = 第二档**真的开了几组 / 试了几条查询 / 兑现了几条**； g16/g8/g4/g1 = 16 / 8 / 4 宽批 / 全慢路的组数）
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
    // 64 B 对齐后的**真实**输入缓冲（入口闸 L2733 读地址，`std::vector::data()` 不保证）
    std::vector<uint8_t> xstore, ystore;
    uint8_t *xp = nullptr, *yp = nullptr;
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
static long g_hit = 0;    // mode 1：`RadiusUbDirect` 真兑现的核次数
static long g_fb  = 0;    // mode 1：decline 的核次数（回落到 mode 0 的生产臂）
static long g_skip = 0;   // 本核 `q1 <= q0`（没有工作；与真机的 `return` 同义）

template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t mode) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    const int64_t LZ = 0x7FFFFFFFFFFFFFFFLL;      // 全放开的写守卫
    // 缓冲区必须 64 B 对齐：`RadiusUbDirect` 的入口闸读**真实地址**
    // （L2733 `x & 31`、L2734 `o0/o1 & 63`）；`std::vector` 只保证 8/16 B
    // ⇒ 不手动对齐就会让它永远 decline（hit 恒 0），那是零证据。
    // ⚠️ `o0` 与 `o1` 必须是**两块各自 64 B 对齐**的缓冲（真机上它们是两个独立输出张量）。
    // 第一版把它们拼成 `o1 = o0 + E`，于是 `o1` 是否对齐取决于 `E % 8`，
    // 症状是 m=63/k=25（E=1575）这类用例**整核 decline**，而 m=64（E=1600）正常 —— 纯驱动伪影。
    // 第二版：行跨步取 8 的整（64 B），并在尾部留 256 元素的哨兵区 —— 越界写只会被 CANARY 抓，
    // 不会把宿主堆写坏（否则进程直接 `STATUS_HEAP_CORRUPTION`，报错信息全丢）。
    const int64_t ES = ((E + 7) / 8) * 8;
    const int64_t TOT = 2 * ES + 2 * PAD + 256;
    std::vector<int64_t> bigraw((size_t)TOT, 424242);
    int64_t *base = reinterpret_cast<int64_t *>((reinterpret_cast<uintptr_t>(bigraw.data()) + 63u) & ~(uintptr_t)63u);
    out.assign((size_t)(2 * E), 777);            // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xp);
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.yp);
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = base + PAD;
    __gm__ int64_t *o1 = base + PAD + ES;
    for (int64_t t = 0; t < TOT; ++t) { bigraw[(size_t)t] = 424242; }
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M;
        a.k = c.K;
        a.bx = (int64_t)c.px.size() - 1;
        a.by = (int64_t)c.py.size() - 1;
        a.n = c.N;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        a.bn = bn;
        a.bid = bid;
        if (a.q0 >= a.q1) { ++g_skip; continue; }
        a.r = c.r;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign;
        a.seg = (a.bx > 1) || (a.by > 1);
        a.probe = false;
        a.bhead = false;
        a.qblk = 0;
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o1;

        if (mode == 0) {
            RadiusRunRange<DD, FP16, false, false>(a, a.q0, a.q1, 0, LZ, 0, LZ);
            continue;
        }
        // ---- mode 1：**直接**打 UbDirect（b0 = LZ ⇒ 绕过 L2747 的接缝放行）----
        if (RadiusUbDirect<DD, FP16>(a, a.q0, a.q1, 0, LZ, 0, LZ)) { ++g_hit; continue; }
        ++g_fb;
        RadiusRunRange<DD, FP16, false, false>(a, a.q0, a.q1, 0, LZ, 0, LZ);
    }
    for (int64_t t = 0; t < 32; ++t) {
        if (bigraw[(size_t)t] != 424242 ||
            base[PAD + ES + E + t] != 424242) {          // 行 1 之后（含 256 元素哨兵区）
            fprintf(stderr, "CANARY 越界写 E=%lld bn=%lld mode=%lld\n",
                    (long long)E, (long long)bn, (long long)mode);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < E; ++t) {
        out[(size_t)t] = base[PAD + t];
        out[(size_t)(E + t)] = base[PAD + ES + t];
    }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <mode 0|1> [bn]\n", argv[0]);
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
    // ⚠️ `a.x` 必须 32 B 对齐（入口闸 L2733 读**真实地址**）。
    // `std::vector<uint8_t>::data()` 只保证 16 B ⇒ 不手动对齐的话，命中与否取决于 malloc 的运气，
    // 症状是"同一批用例里 n=512 进臂、n=1024 不进臂"这种**非单调**假象（本目录第一版就踩了）。
    c.xstore.assign(c.xbuf.size() + 64, 0);
    c.ystore.assign(c.ybuf.size() + 64, 0);
    c.xp = reinterpret_cast<uint8_t *>((reinterpret_cast<uintptr_t>(c.xstore.data()) + 63u) & ~(uintptr_t)63u);
    c.yp = reinterpret_cast<uint8_t *>((reinterpret_cast<uintptr_t>(c.ystore.data()) + 63u) & ~(uintptr_t)63u);
    memcpy(c.xp, c.xbuf.data(), c.xbuf.size());
    memcpy(c.yp, c.ybuf.data(), c.ybuf.size());
    const int64_t mode = atoll(argv[3]);
    int64_t bn = (argc > 4) ? atoll(argv[4]) : 1;
    if (bn < 1) { bn = 1; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_gmsk = 0; AscendC::g_n_put = 0;

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, mode); }
        else        { run_one<3, false>(c, out, bn, mode); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, mode); }
        else        { run_one<2, false>(c, out, bn, mode); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
#ifdef V2092_MPROBE
    fprintf(stderr, "PROBE q=%lld fast=%lld t1q=%lld t1hit=%lld t2grp=%lld t2q=%lld t2hit=%lld t3grp=%lld t3q=%lld t3hit=%lld slowq=%lld slowchunk=%lld short=%lld ev=%lld\n",
            g_p292_q, g_p292_fast, g_p292_t1q, g_p292_t1hit, g_p292_t2grp, g_p292_t2q, g_p292_t2hit,
            g_p292_t3grp, g_p292_t3q, g_p292_t3hit, g_p292_slowq, g_p292_slowchunk, g_p292_short,
            g_p292_ev);
#endif
    fprintf(stderr, "STAT mode=%lld hit=%ld fb=%ld skip=%ld vec=%lld gmsk=%lld gcmp=%lld\n",
            (long long)mode, g_hit, g_fb, g_skip,
            AscendC::g_n_vec, AscendC::g_n_gmsk, AscendC::g_n_cmp);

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
