// =====================================================================
// [v2083-us4-slim 专用驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 与 build/research/2dtile/drv.cpp 的差别只有一处：多一个 `mode` 参数，
// 让同一个二进制里能分别走**三条互斥的入口**（`drv.cpp` 只能走 `RadiusRunRange` 默认实例）：
//
//   mode 0 (oracle)  `RadiusRunRange<DD, FP16>`           ← 父包的默认实例（SMALL_US=0/USE_CSR=0）
//                                                        ⇒ 臂集合 = Tile4Scan + GridScan + UbDirect + cells + 标量链
//   mode 1 (sd)      复刻 `radius()` 入口快路的那 20 行（`kAli`/`qa`/`maxNq`/`okEnt` 全照抄），
//                    然后直接调 `RadiusSmallDirect<DD, FP16>(fa, q0, q1, 0, ze, 0, ze, true)`；
//                    没兑现（`hit == 0`）就**逐位回落到 mode 0 的同一条臂**，保证本核的槽一定被写完。
//                    用途：验证本包「改动 1/2」—— 进臂闸从 `bx == 1` 松到
//                    `bx == 1 ∨ (by == 1 ∧ px[0] == 0)` —— 的输出与父包逐字节相同，且**真的进得去**。
//   mode 2 (csr1)    `RadiusRunRange<DD, FP16, false, true>`  ← **USE_CSR=1 的实例**
//                    ⇒ 臂集合 = GridScan + cells + 标量链（Tile4Scan / UbDirect 被 `if constexpr` 裁掉）
//                    用途：验证本包「改动 3」的裁臂**不改语义**（被裁的臂都是等价臂 ⇒ 回落臂必须逐字节同）。
//
// ⚠️ 本地覆盖不到的东西（必须写进 NOTES，不许当已验证）：
//   ① 入口 `radius()` 自身的 TilingKey 三分支 / `KernelRadius::Process()` 的 CSR 分派
//      —— `[CORE-END]` 之后的部分不编进本地 TU，且 shim 没有 `GetBlockNum`；
//   ② 真机性能（本文件只证明语义，任何 µs 都不是证据）。
//
// 用法: drv2030 <case.txt> <out.txt> <mode 0|1|2> [bn] [qblk] [probe] [bhead]
// 输出格式：line1 = E，line2 = row0 的 E 个，line3 = row1 的 E 个（与 radius_ref/hostsim 一致）。
// stderr:  STAT mode=.. hit=.. fb=.. dc=.. vec=..（hit/fb 是本文件的计数器，真机读不到）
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
static long g_hit = 0;    // mode 1：`RadiusSmallDirect` 兑现的核次数
static long g_fb = 0;     // mode 1：闸没过 / 函数 decline 的核次数（回落到 mode 0 的臂）
static long g_skip = 0;   // mode 1：外扩后 `nq == 0` 的核（由邻核覆盖，不写也不算 decline）

// 与 tools/radius_hostsim.py 的 run_kernel 同一套分段：q0 = m*bid/bn（必须与 host 一致）。
template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,
                    int64_t probe, int64_t bhead, int64_t mode) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    const int64_t LZ = 0x7FFFFFFFFFFFFFFFLL;      // 全放开的写守卫（与 drv.cpp 的 `RadiusRunRange(a)` 同）
    // ⚠️ 缓冲区必须**64 B 对齐**：`RadiusSmallDirect` 有两条真机对齐闸（L2940 的 32 B、L2952 的 64 B），
    //   它们读的是**真实地址**，而 `std::vector` 只保证 8/16 B 对齐 ⇒ 不手动对齐就会让本函数
    //   **永远 decline**（`hit` 恒 0、A/B 相同是零证据）。判题机上 `out` 由平台分配，入口另有
    //   `(out & 63) == 0` 的闸，所以手动对齐才是**忠实**的模拟。
    std::vector<int64_t> bigraw((size_t)(2 * E + 2 * PAD + 16), 424242);
    uintptr_t bp = reinterpret_cast<uintptr_t>(bigraw.data());
    bp = (bp + 63u) & ~(uintptr_t)63u;
    int64_t *base = reinterpret_cast<int64_t *>(bp);
    out.assign((size_t)(2 * E), 777);            // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = base + PAD;
    for (int64_t t = 0; t < PAD; ++t) { base[t] = 424242; }
    for (int64_t t = 0; t < 2 * E; ++t) { base[PAD + t] = 424242; }
    for (int64_t t = 0; t < PAD; ++t) { base[PAD + 2 * E + t] = 424242; }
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

        if (mode == 2) {
            // ---- USE_CSR=1 的实例：Tile4Scan / UbDirect 已被 if constexpr 裁掉 ----
            RadiusRunRange<DD, FP16, false, true>(a, a.q0, a.q1, 0, LZ, 0, LZ);
            continue;
        }
        if (mode == 0) {
            // ---- 父包默认实例 = oracle：两支都带上（Tile4Scan / UbDirect 都在）----
            RadiusRunRange<DD, FP16, false, false>(a, a.q0, a.q1, 0, LZ, 0, LZ);
            continue;
        }

        // ================= mode 1：复刻 `radius()` 入口快路（逐行照抄 L5324-L5400）=================
        const int64_t fm = a.m;
        const int64_t fk = a.k;
        const int64_t ze = fm * fk;
        const bool kAli = ((fk & 7LL) != 0LL);
        const int64_t qa = ((fk & 7LL) == 0LL) ? 1LL
                         : (((fk & 3LL) == 0LL) ? 2LL
                         : (((fk & 1LL) == 0LL) ? 4LL : 8LL));
        const int64_t kpad0 = (fk + 7LL) & ~7LL;
        int64_t q0 = a.q0, q1 = a.q1;
        bool okEnt = true;
        if (kAli) {
            const int64_t raw0 = q0, raw1 = q1;
            q0 = ((raw0 + qa - 1LL) / qa) * qa;
            q1 = ((raw1 + qa - 1LL) / qa) * qa;
            if (q1 > fm) { q1 = fm; }
            const int64_t maxNq = (fm + bn - 1LL) / bn + qa;
            if (((ze & 7LL) != 0LL) || (maxNq * kpad0 > 1024LL)) { okEnt = false; }
        }
        const int64_t nq = q1 - q0;
        // 与真机入口同义：外扩之后本核 `nq == 0` ⇒ 这一段由**邻核**覆盖（引理 1 的无缝性），
        //   本核一个槽都不写、也不算 decline（单独计数，免得把"没有工作"误读成"闸没开"）。
        //   ===== [v2083 · 轴 3] 复刻新入口闸：`fastOK` 不再要求 `bx == 1` =====
        const bool entOK = (a.bx >= 1) && (a.by >= 1);
        if (!entOK) { okEnt = false; }
        if (okEnt && nq <= 0) { ++g_skip; continue; }
        if (okEnt && nq > 0 && (kAli || (nq <= 16 && nq * fk <= 1024))) {
            RadiusCoreArgs fa;
            fa.m = fm;
            fa.k = fk;
            fa.by = a.by;
            fa.bx = a.bx;
            fa.seg = a.seg;
            fa.n = a.n;
            fa.q0 = q0;
            fa.q1 = q1;
            fa.r2 = a.r2;
            fa.r = a.r;
            fa.ignSame = a.ignSame;
            fa.x = a.x;
            fa.y = a.y;
            fa.px = a.px;
            fa.py = a.py;
            fa.o0 = a.o0;
            fa.o1 = fa.o0 + ze;
            const bool hit = RadiusSmallDirect<DD, FP16>(fa, q0, q1, 0, ze, 0, ze, true);
            if (hit) { ++g_hit; continue; }   // 快路兑现：本核的槽由本函数写完
        }
        ++g_fb;
        // 回落：`okEnt` 成立时用**外扩后**的 `[q0,q1)`（这样"外扩后 nq==0 的核"所负责的行仍被邻核写到，
        //   本列的输出才是完整的行集合）；`okEnt` 不成立时用**原始** `[a.q0,a.q1)`，
        //   与真机"闸不过就整段交给 `Process()`（原始分段）"逐字同义。
        //   ⚠️ 真机还有一处更窄的行为（NOTES §5 已登记）：`okEnt` 成立且 `RadiusSmallDirect` decline 时，
        //   入口会带着**原始**分段回落 `Process()`，而"外扩后 nq==0"的核早已 `return`
        //   ⇒ 那些行只有靠"邻核的 SmallDirect 兑现"才写得掉。本列因此额外统计 `fb`：
        //   正向用例要求 `fb == 0`（每核都兑现，AGENTS §20 的"全部核 ok=1"）。
        if (okEnt) {
            RadiusRunRange<DD, FP16, false, false>(a, q0, q1, 0, LZ, 0, LZ);
        } else {
            RadiusRunRange<DD, FP16, false, false>(a, a.q0, a.q1, 0, LZ, 0, LZ);
        }
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (base[t] != 424242 || base[PAD + 2 * E + t] != 424242) {
            fprintf(stderr, "CANARY 越界写 E=%lld bn=%lld mode=%lld\n",
                    (long long)E, (long long)bn, (long long)mode);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = base[PAD + t]; }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <mode 0|1|2> [bn] [qblk] [probe] [bhead]\n", argv[0]);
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
    const int64_t mode = atoll(argv[3]);
    int64_t bn    = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t qblk  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t probe = (argc > 6) ? atoll(argv[6]) : 0;
    int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;
    if (bn < 1) { bn = 1; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_gmsk = 0; AscendC::g_n_put = 0;

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, qblk, probe, bhead, mode); }
        else        { run_one<3, false>(c, out, bn, qblk, probe, bhead, mode); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, qblk, probe, bhead, mode); }
        else        { run_one<2, false>(c, out, bn, qblk, probe, bhead, mode); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
    // hit/fb/skip 只对 mode 1 有意义：hit = `RadiusSmallDirect` 真兑现的核次数（>0 才算"闸开了"）
#ifdef V2083_MPROBE   // 父包 TU（`_ab_parent.py`）没有这段插桩 ⇒ 必须条件编译
    fprintf(stderr, "PROBE multi=%lld q=%lld nlo=%lld nhi=%lld\n",
            g_v2083_multi, g_v2083_q, g_v2083_nlo, g_v2083_nhi);
#endif
    fprintf(stderr, "STAT mode=%lld hit=%ld fb=%ld skip=%ld dc=%lld get=%lld set=%lld vec=%lld gmsk=%lld put=%lld\n",
            (long long)mode, g_hit, g_fb, g_skip, AscendC::g_n_dc, AscendC::g_n_get,
            AscendC::g_n_set, AscendC::g_n_vec, AscendC::g_n_gmsk, AscendC::g_n_put);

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
