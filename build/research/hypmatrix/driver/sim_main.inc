// hypmatrix：模拟器可执行体的 main —— 必须被 include 在**目标 kernel 源文件之后**（
// 这样匿名命名空间里的 KernelRadius / RadiusTilingData 才可见）。
// 命令行： <cases.txt> <out.txt> h1 h2 h3 h4 [bn] [off_bytes]
#pragma once

#include "caseio.h"

static int64_t hyp_run_case(const CaseRec &c, int32_t bn, int32_t off_bytes,
                           std::vector<int64_t> &got, int64_t &unwritten) {
    const int64_t E = c.E();
    const int64_t elems = 2 * E;
    // GM 侧缓冲：按 32 B 对齐分配补尾（真机 GM 张量按 32 B 对齐 ⇒ 越界读落在同一个 32 B 块内）
    std::vector<unsigned char> xb = c.xb, yb = c.yb;
    xb.resize(xb.size() + 64, 0);
    yb.resize(yb.size() + 64, 0);
    std::vector<int64_t> px = c.px, py = c.py;
    px.push_back(0);
    py.push_back(0);
    std::vector<int64_t> raw((size_t)(elems + 64), 424242);
    const uintptr_t a0 = (uintptr_t)raw.data();
    const int64_t skip = (int64_t)(((64u - (a0 & 63u)) & 63u) / 8u);
    int64_t *o0 = raw.data() + skip + (int64_t)(off_bytes / 8);
    for (int64_t t = 0; t < elems; ++t) o0[t] = 777;   // 777 = 未写哨兵（真机预填 0，这里为了抓漏写）

    RadiusTilingData td;
    std::memset(&td, 0, sizeof(td));
    td.n = (uint32_t)c.N;
    td.m = (uint32_t)c.M;
    td.d = (uint32_t)c.D;
    td.k = (uint32_t)c.K;
    td.bx = (uint32_t)c.bx;
    td.by = (uint32_t)c.by;
    td.isFp16 = (uint32_t)c.fp16;
    td.ignoreSame = (uint32_t)c.ign;
    td.r = c.r;
    td.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;     // op_host/radius.cpp:68 逐行同构
    td.spin = 0u;
    // host 的 qblk 门控（op_host/radius.cpp:95-105 逐行同构）
    uint32_t qblk = 0u;
    const bool single_batch = (c.bx <= 1 && c.by <= 1);
    const bool tp1_sig = single_batch && (c.M * c.K == 2400);
    if (single_batch && !tp1_sig) {
        if (c.fp16) qblk = (c.D >= 3) ? 2u : 8u;
        else        qblk = (c.K >= 64) ? 4u : 8u;
    }
    td.qblk = qblk;

    GM_ADDR xp = (GM_ADDR)xb.data();
    GM_ADDR yp = (GM_ADDR)yb.data();
    GM_ADDR pxp = (GM_ADDR)px.data();
    GM_ADDR pyp = (GM_ADDR)py.data();
    GM_ADDR outp = (GM_ADDR)o0;
    for (int32_t bid = 0; bid < bn; ++bid) {
        ::g_block_num = bn;
        ::g_block_idx = bid;
        HypResetUb();                                  // 每次"发射"UB 从 0 起（最保守建模，见 shim 注释）
        KernelRadius<float> op;
        op.Init(xp, yp, pxp, pyp, outp);
        op.SetTiling(td);
        op.Process();
    }

    int64_t canary_bad = 0;
    for (int64_t t = 0; t < skip + (int64_t)(off_bytes / 8); ++t) {
        if (raw[(size_t)t] != 424242) ++canary_bad;
    }
    for (int64_t t = skip + (int64_t)(off_bytes / 8) + elems; t < (int64_t)raw.size(); ++t) {
        if (raw[(size_t)t] != 424242) ++canary_bad;
    }
    unwritten = 0;
    for (int64_t t = 0; t < elems; ++t) {
        if (o0[t] == 777) ++unwritten;
    }
    got.assign(o0, o0 + elems);
    return canary_bad;
}

int main(int argc, char **argv) {
    if (argc < 7) {
        std::fprintf(stderr,
                     "usage: %s <cases.txt> <out.txt> h1 h2 h3 h4 [bn] [off_bytes]\n", argv[0]);
        return 2;
    }
    ::g_hyp.h1 = std::atoi(argv[3]);
    ::g_hyp.h2 = std::atoi(argv[4]);
    ::g_hyp.h3 = std::atoi(argv[5]);
    ::g_hyp.h4 = std::atoi(argv[6]);
    const int32_t bn = (argc > 7) ? (int32_t)std::atoi(argv[7]) : 1;
    const int32_t off = (argc > 8) ? (int32_t)std::atoi(argv[8]) : 0;
    std::vector<CaseRec> cs;
    if (!hyp_read_cases(argv[1], cs)) { return 3; }
    FILE *f = std::fopen(argv[2], "wb");
    if (!f) { std::fprintf(stderr, "cannot write %s\n", argv[2]); return 4; }
    int64_t canary_total = 0, unwritten_total = 0;
    for (size_t i = 0; i < cs.size(); ++i) {
        std::vector<int64_t> got;
        int64_t unwritten = 0;
        const int64_t bad = hyp_run_case(cs[i], bn, off, got, unwritten);
        canary_total += bad;
        unwritten_total += unwritten;
        std::fprintf(f, "%s %lld", cs[i].tag.c_str(), (long long)got.size());
        for (size_t t = 0; t < got.size(); ++t) std::fprintf(f, " %lld", (long long)got[t]);
        std::fputc('\n', f);
        if (bad) {
            std::fprintf(stderr, "CANARY case=%zu tag=%s bad=%lld\n", i, cs[i].tag.c_str(),
                         (long long)bad);
        }
    }
    std::fclose(f);
    std::fprintf(stderr,
                 "STATS cases=%zu bn=%d off=%d h1=%d h2=%d h3=%d h4=%d "
                 "wrmax=%lld sel0=%lld gather=%lld oob=%lld canary=%lld unwritten=%lld\n",
                 cs.size(), (int)bn, (int)off, ::g_hyp.h1, ::g_hyp.h2, ::g_hyp.h3, ::g_hyp.h4,
                 ::g_hstats.wrmax_calls, ::g_hstats.wrmax_sel0, ::g_hstats.gather_calls,
                 ::g_hstats.gather_elem_oob, (long long)canary_total, (long long)unwritten_total);
    return 0;
}
