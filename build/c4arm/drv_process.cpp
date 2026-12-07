// =====================================================================
// [c4arm] Process 级 A/B 驱动（只在 build/c4arm/ 里用，不改任何既有文件）
//
// 与 build/research/2dtile/drv.cpp 的区别**只有一处**：
//   原驱动调 `RadiusRunRange<DD,FP16>(a)`（默认模板参 ⇒ SMALL_US=0, USE_CSR=0），
//   本驱动调 `KernelRadius<float,SMALL_US,USE_CSR>::Process()` —— 即判题机真正执行的入口。
// 为什么必须这样：c4 的 `csr_shaped` 在 host 侧就把 `USE_CSR` 置 1，判题走的是
//   `Process()` 里 L6050 的 `if constexpr (!SMALL_US && USE_CSR)` 块；`RadiusRunRange`
//   的默认实参 USE_CSR=0 **在编译期就没有 CSR 那段**（v2469 §2 已记录这个坑）。
//
// 40 核伪并发：真机 40 个 AIV 同时跑 `Process()`，`RadiusGlobalCSR` 的 `SyncAll`
//   是硬同步 ⇒ 本地必须 40 线程 + 真 barrier，否则 CSR 的 stage3 会读到没写完的
//   直方图行（run_suite 的 DRVFIX 用 V2202Bar 正是这个原因；这里复用同一语义）。
//   `GetBlockNum/GetBlockIdx` 由 harness 注入 thread_local 版本；`AscendC::SyncAll`
//   由 harness 注入 barrier 版本（冻结 shim 里没有 SyncAll，因为原驱动从不走 Process）。
//
// 输出：与 drv.cpp 同格式（第 1 行 E、第 2 行 row0、第 3 行 row1），可直接用
//   `run_suite.cmp_gold` 对拍；stderr 打 STAT/ST2/ST3 + 本文件的 C4ARM 臂计数。
// =====================================================================
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

struct CaseIn {
    int64_t N = 0, M = 0, D = 2, K = 0;
    float r = 0.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
};

static std::string c4_io_tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> c4_io_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned x = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &x);
        v[i] = (uint8_t)x;
    }
    return v;
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <col> [bn] [qblk] [probe] [bhead]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) {
        fprintf(stderr, "cannot open case: %s\n", argv[1]);
        return 2;
    }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) {
        std::string tok = c4_io_tok(f);
        if (tok.empty()) {
            fprintf(stderr, "case truncated at token %d\n", i + 1);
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
    for (int64_t i = 0; i <= bx; ++i) { c.px[(size_t)i] = atoll(c4_io_tok(f).c_str()); }
    c.py.resize((size_t)by + 1);
    for (int64_t i = 0; i <= by; ++i) { c.py[(size_t)i] = atoll(c4_io_tok(f).c_str()); }
    c.xbuf = c4_io_unhex(c4_io_tok(f));
    c.ybuf = c4_io_unhex(c4_io_tok(f));
    fclose(f);

    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N * c.D * isz ||
        (int64_t)c.ybuf.size() != c.M * c.D * isz) {
        fprintf(stderr, "x/y byte count mismatch\n");
        return 2;
    }
    int64_t bn = (argc > 4) ? atoll(argv[4]) : 1;
    if (bn < 1) { bn = 1; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;
    AscendC::g_n_cmp = 0; AscendC::g_n_gmsk = 0; AscendC::g_n_cvi = 0;
    AscendC::g_wrm_calls[0] = AscendC::g_wrm_calls[1] = 0;
    AscendC::g_wrm_pos[0] = AscendC::g_wrm_pos[1] = 0;
    g_c4_qc = 0; g_c4_qcq = 0; g_c4_csr = 0; g_c4_t4 = 0; g_c4_gs = 0; g_c4_ub = 0;
    for (int i = 0; i < 64; ++i) { g_c4_tvec[i] = g_c4_tget[i] = g_c4_tset[i] = 0; }

    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 32), 424242);
    std::vector<int64_t> out((size_t)(2 * E), 777);
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = big.data() + PAD;
    {   // 64 B 对齐（真机 GM 基址恒对齐；CSR 的门 `o0 & 63 == 0`）
        const uintptr_t u = (uintptr_t)o0;
        o0 += (int64_t)((((uint32_t)64u - (uint32_t)(u & 63u)) & 63u) >> 3);
    }

    // 40 核伪并发：每线程 = 一个 AIV，block idx 走 thread_local。
    if (bn == 40 && !c.fp16) {
        C4Bar bar((int)bn);
        g_c4_bar = &bar;
        std::vector<std::thread> th;
        for (int64_t bid = 0; bid < bn; ++bid) {
            th.emplace_back([&, bid]() {
                g_c4_bn = bn;
                g_c4_bid = bid;
                RadiusTilingData td;
                td.n = (uint32_t)c.N;
                td.m = (uint32_t)c.M;
                td.d = (uint32_t)c.D;
                td.k = (uint32_t)c.K;
                td.bx = (uint32_t)bx;
                td.by = (uint32_t)by;
                td.isFp16 = 0u;
                td.ignoreSame = c.ign ? 1u : 0u;
                td.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
                td.r = c.r;
                td.spin = 0u;
                td.qblk = 0u;
                KernelRadius<float, false, true> op;
                op.Init(xp, yp, px, py, o0);
                op.SetTiling(td);
                op.Process();
            });
        }
        for (size_t i = 0; i < th.size(); ++i) { th[i].join(); }
        g_c4_bar = nullptr;
        for (int64_t bid = 0; bid < bn; ++bid) { (void)bid; }
    } else {
        // 单核/其它档：顺序跑（本 A/B 不用这条，留作对照）
        g_c4_bn = bn;
        for (int64_t bid = 0; bid < bn; ++bid) {
            g_c4_bid = bid;
            RadiusTilingData td;
            td.n = (uint32_t)c.N; td.m = (uint32_t)c.M; td.d = (uint32_t)c.D;
            td.k = (uint32_t)c.K; td.bx = (uint32_t)bx; td.by = (uint32_t)by;
            td.isFp16 = c.fp16 ? 1u : 0u; td.ignoreSame = c.ign ? 1u : 0u;
            td.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f; td.r = c.r;
            td.spin = 0u; td.qblk = 0u;
            if (c.fp16) { fprintf(stderr, "c4arm driver is fp32-only\n"); continue; }
            KernelRadius<float, false, true> op;
            op.Init(xp, yp, px, py, o0); op.SetTiling(td); op.Process();
        }
    }

    int fail = 0;
    for (int64_t t2 = 0; t2 < PAD; ++t2) {
        if (o0[-1 - t2] != 424242 || o0[2 * E + t2] != 424242) {
            fprintf(stderr, "CANARY out-of-bounds E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++fail;
            break;
        }
    }
    for (int64_t i = 0; i < 2 * E; ++i) { out[(size_t)i] = o0[i]; }

    {
        std::vector<long long> tv;
        long long sm = 0, tvm = 0, tgm = 0, tsm = 0;
        for (int64_t b = 0; b < bn; ++b) {
            tv.push_back(g_c4_tvec[b]);
            sm += g_c4_tvec[b];
            if (g_c4_tvec[b] > tvm) { tvm = g_c4_tvec[b]; }
            if (g_c4_tget[b] > tgm) { tgm = g_c4_tget[b]; }
            if (g_c4_tset[b] > tsm) { tsm = g_c4_tset[b]; }
        }
        std::sort(tv.begin(), tv.end());
        const long long p50 = tv.empty() ? 0 : tv[tv.size() / 2];
        const long long vmin = tv.empty() ? 0 : tv[0];
        fprintf(stderr, "C4PC n=%lld tvec_max=%lld tvec_mean=%lld tvec_p50=%lld tvec_min=%lld "
                        "tget_max=%lld tset_max=%lld\n",
                (long long)bn, tvm, (long long)(sm / (bn > 0 ? bn : 1)), p50, vmin, tgm, tsm);
        fprintf(stderr, "C4TVL");
        for (int64_t b = 0; b < bn; ++b) { fprintf(stderr, " %lld", g_c4_tvec[b]); }
        fprintf(stderr, "\n");
    }
    fprintf(stderr, "C4ARM qc=%lld qcq=%lld csr=%lld t4=%lld gs=%lld ub=%lld\n",
            g_c4_qc, g_c4_qcq, g_c4_csr, g_c4_t4, g_c4_gs, g_c4_ub);
    fprintf(stderr, "STAT dc=%lld get=%lld set=%lld vec=%lld\n",
            AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_vec);
    fprintf(stderr, "ST2 gath=%lld dcCalls=%lld sf=%lld wait=%lld bar=%lld getGM=%lld\n",
            AscendC::g_n_gath, AscendC::g_n_dcc, AscendC::g_n_sf, AscendC::g_n_wait,
            AscendC::g_n_bar, AscendC::g_n_get_gm);
    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\n",
            AscendC::g_n_cmp, AscendC::g_n_gmsk, AscendC::g_n_cvi);

    FILE *o = fopen(argv[2], "wb");
    if (!o) {
        fprintf(stderr, "cannot open out: %s\n", argv[2]);
        return 2;
    }
    fprintf(o, "%lld\n", (long long)E);
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)i]); }
    fprintf(o, "\n");
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)(E + i)]); }
    fprintf(o, "\n");
    fclose(o);
    return fail ? 1 : 0;
}
