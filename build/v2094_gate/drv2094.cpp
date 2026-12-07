// =====================================================================
// [v2093-us4-qvs-l1 专用驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 与 `build/v2083_gate/drv2083.cpp` 同源（同一套 shim + `RadiusRunRange` 分段），差别：
//
//   mode 0 (oracle)  `RadiusRunRange<DD, FP16>`  ← 生产臂（SMALL_US=0/USE_CSR=0）
//   mode 2 (csr1)    `RadiusRunRange<DD, FP16, false, true>`  ← **USE_CSR=1 的实例**
//                    （= c4/c5 那一支；Tile4Scan / UbDirect 已被 `if constexpr` 裁掉）
//   mode 1 (sd)      复刻 `radius()` 入口快路（`fastOK` 闸 + `kAli`/`qa`/`maxNq`/`okEnt`），
//                    然后调 `RadiusSmallDirect<DD, FP16>(fa, q0, q1, 0, ze, 0, ze, true)`；
//                    没兑现就**逐位回落 mode 0**，保证本核的槽一定被写完。
//
// ⚠️ v2093 的 `fastOK` 仍是**严格** `tvBx == 1u`（T15 已证 `bx >= 1` 会让 c2 TLE）
//    ⇒ 本驱动 mode 1 的 `entOK = (a.bx == 1)`；`bx > 1`（c2 画像）在这里就是 fb。
//
// 计数器（stderr，真机读不到）：
//   STAT hit=兑现核数 fb=回落核数 skip=零工作核数 nq=进臂/外扩后 nq 之和
//   PROBE qvb=压实段发射轮数 qvm=其中 rem>=2 的轮数 qvq=覆盖查询数 qvs=省下的 PIPE_V 道数
//   ↑ 这四个来自内核里 `#ifdef V2093_QVPROBE` 的全局计数器 ⇒ 证明"新段真跑了"。
//
// 用法: drv2094 <case.txt> <out.txt> <mode 0|1|2> [bn] [qblk] [probe] [bhead]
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
static long g_hit = 0;      // mode 1：`RadiusSmallDirect` 兑现的核次数
static long g_fb = 0;       // mode 1：闸没过 / 函数 decline 的核次数（回落 mode 0）
static long g_skip = 0;     // mode 1：零工作核（含外扩后 nq==0）
static long g_nq = 0;       // mode 1：进入本核分段后 `nq` 之和（=`m`，kAli 时 >= `m`）

// 与 tools/radius_hostsim.py 的 run_kernel 同一套分段：q0 = m*bid/bn。
template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,
                    int64_t probe, int64_t bhead, int64_t mode) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    const int64_t LZ = 0x7FFFFFFFFFFFFFFFLL;
    // 缓冲区必须 64 B 对齐：`RadiusSmallDirect` 的 32 B / 64 B 对齐闸读的是真实地址。
    std::vector<int64_t> bigraw((size_t)(2 * E + 2 * PAD + 16), 424242);
    uintptr_t bp = reinterpret_cast<uintptr_t>(bigraw.data());
    bp = (bp + 63u) & ~(uintptr_t)63u;
    int64_t *base = reinterpret_cast<int64_t *>(bp);
    out.assign((size_t)(2 * E), 777);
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
        // 零工作核：也要计进 skip（AGENTS §9 ⑳ 要求 `hit+fb+skip == bn` 逐条核平）
        if (a.q0 >= a.q1) { if (mode == 1) { ++g_skip; } continue; }

        if (mode == 0) {
            RadiusRunRange<DD, FP16, false, false>(a, a.q0, a.q1, 0, LZ, 0, LZ);
            continue;
        }
        if (mode == 2) {
            // USE_CSR=1 实例：与 `radius<...,SMALL_US=0,USE_CSR=1>` 同一个模板实参
            RadiusRunRange<DD, FP16, false, true>(a, a.q0, a.q1, 0, LZ, 0, LZ);
            continue;
        }

        // ================= mode 1：复刻 `radius()` 入口快路 =================
        const int64_t fm = a.m;
        const int64_t fk = a.k;
        const int64_t ze = fm * fk;
        const bool kAli = ((fk & 7LL) != 0LL);
        const int64_t qa = ((fk & 7LL) == 0LL) ? 1LL
                         : (((fk & 3LL) == 0LL) ? 2LL
                         : (((fk & 1LL) == 0LL) ? 4LL : 8LL));
        const int64_t kpad0 = (fk + 7LL) & ~7LL;
        // ---- `fastOK` 里驱动能复刻的部分（其余由真实入口与 `RadiusSmallDirect` 各自再闸一遍）----
        const bool fastOK = (a.bx == 1) && (a.n >= 64) && (a.n <= 2048) &&
                            (a.k > 0) && (a.k <= 64) &&
                            (a.r > 0.0f) && (a.r2 <= 3.402823466e38f);   // d 由模板 DD 决定
        int64_t q0 = a.q0, q1 = a.q1;
        bool okEnt = fastOK;
        if (okEnt && kAli) {
            const int64_t raw0 = q0, raw1 = q1;
            q0 = ((raw0 + qa - 1LL) / qa) * qa;
            q1 = ((raw1 + qa - 1LL) / qa) * qa;
            if (q1 > fm) { q1 = fm; }
            const int64_t maxNq = (fm + bn - 1LL) / bn + qa;
            if (((ze & 7LL) != 0LL) || (maxNq * kpad0 > 1024LL)) { okEnt = false; }
        }
        const int64_t nq = q1 - q0;
        if (okEnt) { g_nq += (nq > 0 ? nq : 0); }
        if (okEnt && nq <= 0) { ++g_skip; continue; }   // 外扩后零工作（由邻核覆盖）
        if (okEnt && (kAli || (nq <= 16 && nq * fk <= 1024))) {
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
            if (hit) { ++g_hit; continue; }
        }
        ++g_fb;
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

#ifdef V2094_CSRHIT
extern long long g_v2094_csr_hit;   // 定义在 TU 前导（只在门禁 TU 里存在）
#endif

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
#ifdef V2093_QVPROBE
    fprintf(stderr, "PROBE qvb=%lld qvm=%lld qvq=%lld qvs=%lld\n",
            g_v2093_qv_batch, g_v2093_qv_multi, g_v2093_qv_query, g_v2093_qv_save);
#endif
#ifdef V2094_CSRHIT
    fprintf(stderr, "CSRHIT n=%lld\n", g_v2094_csr_hit);
#endif
    fprintf(stderr, "STAT mode=%lld hit=%ld fb=%ld skip=%ld nq=%ld dc=%lld get=%lld set=%lld vec=%lld gmsk=%lld put=%lld\n",
            (long long)mode, g_hit, g_fb, g_skip, g_nq, AscendC::g_n_dc, AscendC::g_n_get,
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
