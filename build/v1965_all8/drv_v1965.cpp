// =====================================================================
// [v1965/all8-breakthrough 专用驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 为什么必须另写一个驱动（`build/research/2dtile/drv.cpp` 不够用）：
//   ① 它调 1 参 `RadiusRunRange<DD,FP16>(a)`，第三参 `SMALL_US` 恒为默认 `false`
//      ⇒ 本包合入的 **`RadiusSmallDirect` 直通**（c1/c7/c8 的 `SMALL_US == true` 独立核）
//      在本地**一次都不会编译进被测实例**，那道门禁等于零覆盖。
//   ② 它把 `o0` 钉在 `big.data() + 64`（`std::vector` 只保证 16 B）⇒ `o0` 的 64 B 相位随机；
//      而本包新臂里有**真机 32 B 对齐闸**（c6 的 `a.x` / `a.y`、`RadiusSmallDirect` 的 `o0`/`x`）
//      ⇒ 相位随机时闸是开是关完全不可控，读数没有意义。
//   ③ 它不区分 `Process()` 的窗口切分（恒满窗）⇒ c6 新臂的逐查询写回裁剪（`a0/b0/a1/b1`）零覆盖。
//
// 本驱动把四件事都变成**显式参数**：
//   `<ofs>`   = `o0` 相对 64 B 对齐基址的槽偏移 0..7 ⇒ `off = 8*ofs ∈ {0,8,...,56}`（8 个相位）
//   `<mode>`  = 0 = 逐核复刻 `Process()` 的 s0/s1（含接缝段 s1），再调 `RadiusRunSegs`
//               1 = 满窗 `[0,E)`（等价旧驱动的 1 参调用，用来分离"窗口切分"与"写回裁剪"）
//   `<small>` = 0 = `RadiusRunSegs<DD,FP16,false>`（判题机 ms 四格的实例）
//               1 = `RadiusRunSegs<DD,FP16,true>` （判题机 µs 四格的实例，本包新臂在这里）
//   `<xmis>`  = `a.x` 的 32 B 相位（0 = 对齐；16 = 故意错位 ⇒ 对齐闸必须 fail-closed 回旧路）
//   `<ymis>`  = `a.y` 的 32 B 相位（0 = DMA 支；8/16 = 错位 ⇒ c6 必须走逐查询标量装载兜底）
//
// 用法: drv <case.txt> <out.txt> [bn] [ofs] [mode] [small] [xmis] [ymis]
// 输出格式与 `drv.cpp` 一致：line1 = E，line2 = row0 的 E 个，line3 = row1 的 E 个。
// stderr: WIN bid=... / C5 hit=... / STAT ...（只证明机制跑没跑，不是时间读数）
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

// 插桩计数器（由 test_v1965.py 在 compose 阶段把 `++v1965_*` 插进内核的副本里；
//   只看"机制跑没跑"，不参与任何语义）。REF 列（不定义 RADIUS_HAVE_VEC）里它们恒 0。
long long v1965_c6hit = 0;
long long v1965_us4   = 0;
long long v1965_cells = 0;
long long v1965_seg   = 0;
long long v1965_yfb   = 0;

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

// ---- 64 B 对齐基址（不依赖 `_aligned_malloc` 的平台差异）----
static int64_t *align64(std::vector<int64_t> &v, size_t n) {
    v.assign(n + 24, 424242);
    const uintptr_t p = (uintptr_t)v.data();
    const size_t mis = (size_t)((64u - (p & 63u)) & 63u);
    return v.data() + (int64_t)(mis / 8u);
}

// ---- 把用例字节拷进一个"相位可控"的缓冲：返回的指针 `& buf[ptr]` 满足 `addr % 32 == mis` ----
static const uint8_t *phase_buf(const std::vector<uint8_t> &src, std::vector<uint8_t> &buf, size_t mis) {
    buf.assign(src.size() + 128u, 0xEEu);
    const uintptr_t p = (uintptr_t)buf.data();
    const size_t pad = (size_t)(((mis % 32u) + 32u - (p % 32u)) % 32u);
    // 保证拷完后仍有 ≥64 B 的尾部余量（内核的 DataCopy 会按 8 lane 补齐读）
    memcpy(buf.data() + pad, src.data(), src.size());
    return buf.data() + pad;
}

// =====================================================================
// `KernelRadius::Process()` 窗口复刻（逐字照抄 op_kernel/radius.cpp 的 Process 段）
//   输入只依赖 (m, kk, bid, bn, off)，与点集无关 ⇒ 可以独立验"两行窗口恰好覆盖 [0,e)"。
// =====================================================================
struct Win2 {
    RadiusSeg s0, s1;
};

static Win2 process_windows(int64_t m, int64_t kk, int64_t bid, int64_t bn, int64_t off) {
    const int64_t e = m * kk;
    Win2 w;
    w.s0.q0 = 0; w.s0.q1 = 0; w.s0.a0 = 0; w.s0.b0 = 0; w.s0.a1 = 0; w.s0.b1 = 0;
    w.s1.q0 = 0; w.s1.q1 = 0; w.s1.a0 = 0; w.s1.b0 = 0; w.s1.a1 = 0; w.s1.b1 = 0;
    if (off == 0 && (kk & 7) == 0) {
        const int64_t q0 = m * bid / bn;
        const int64_t q1 = m * (bid + 1) / bn;
        if (q0 >= q1) { return w; }
        w.s0.q0 = q0; w.s0.q1 = q1;
        w.s0.a0 = 0;  w.s0.b0 = e;
        w.s0.a1 = 0;  w.s0.b1 = e;
        return w;
    }
    const int64_t ph0 = ((64 - off) & 63) >> 3;
    const int64_t ph1 = (ph0 - (e & 7)) & 7;
    const int64_t qs0 = m * bid / bn;
    const int64_t qs1 = m * (bid + 1) / bn;

    int64_t lo0, hi0, lo1, hi1;
    if (bid == 0) {
        lo0 = 0;
    } else {
        lo0 = qs0 * kk + ((ph0 - qs0 * kk) & 7);
        if (lo0 > e) { lo0 = e; }
    }
    hi0 = qs1 * kk + ((ph0 - qs1 * kk) & 7);
    if (hi0 > e) { hi0 = e; }
    if (bid == bn - 1) { hi0 = e; }

    if (bid == 0) {
        lo1 = (ph1 < e) ? ph1 : e;
    } else {
        lo1 = qs0 * kk + ((ph1 - qs0 * kk) & 7);
        if (lo1 > e) { lo1 = e; }
    }
    hi1 = qs1 * kk + ((ph1 - qs1 * kk) & 7);
    if (hi1 > e) { hi1 = e; }
    if (bid == bn - 1) { hi1 = e; }

    if (lo0 > hi0) { lo0 = hi0; }
    if (lo1 > hi1) { lo1 = hi1; }

    int64_t qa0 = 0x7FFFFFFFFFFFFFFFLL;
    int64_t qa1 = 0;
    if (lo0 < hi0) { qa0 = lo0 / kk; qa1 = (hi0 + kk - 1) / kk; }
    if (lo1 < hi1) {
        const int64_t t0 = lo1 / kk;
        const int64_t t1 = (hi1 + kk - 1) / kk;
        if (t0 < qa0) { qa0 = t0; }
        if (t1 > qa1) { qa1 = t1; }
    }
    if (qa0 < 0) { qa0 = 0; }
    if (qa1 > m) { qa1 = m; }
    if (qa0 < qa1) {
        w.s0.q0 = qa0; w.s0.q1 = qa1;
        w.s0.a0 = lo0; w.s0.b0 = hi0;
        w.s0.a1 = lo1; w.s0.b1 = hi1;
    }
    if (ph1 > 0 && hi0 == e && lo0 < hi0) {
        w.s1.a0 = 0;
        w.s1.b0 = 0;
        w.s1.a1 = 0;
        w.s1.b1 = (ph1 < e) ? ph1 : e;
        w.s1.q0 = 0;
        w.s1.q1 = (w.s1.b1 + kk - 1) / kk;
        if (w.s1.q1 > m) { w.s1.q1 = m; }
    }
    return w;
}

template <int DD, bool FP16>
static void run_one(CaseIn &c, const uint8_t *xp0, const uint8_t *yp0,
                    std::vector<int64_t> &out, int64_t bn, int64_t ofs, int64_t mode,
                    int64_t small) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    std::vector<int64_t> big;
    int64_t *base = align64(big, (size_t)(2 * E + 2 * PAD + 8));
    out.assign((size_t)(2 * E), 777);   // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = const_cast<__gm__ uint8_t *>(reinterpret_cast<const __gm__ uint8_t *>(xp0));
    __gm__ uint8_t *yp = const_cast<__gm__ uint8_t *>(reinterpret_cast<const __gm__ uint8_t *>(yp0));
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = base + PAD + ofs;
    const int64_t off = (int64_t)(reinterpret_cast<uintptr_t>(o0) & 63u);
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
        a.probe = false;
        a.bhead = false;
        a.qblk = 0;
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;
        RadiusSeg s0, s1;
        if (mode == 1) {
            s0.q0 = a.q0; s0.q1 = a.q1;
            s0.a0 = 0; s0.b0 = E; s0.a1 = 0; s0.b1 = E;
            s1.q0 = 0; s1.q1 = 0; s1.a0 = 0; s1.b0 = 0; s1.a1 = 0; s1.b1 = 0;
        } else {
            Win2 w = process_windows(c.M, c.K, bid, bn, off);
            s0 = w.s0;
            s1 = w.s1;
        }
        fprintf(stderr,
                "WIN bid=%lld s0=%lld,%lld,%lld,%lld,%lld,%lld s1=%lld,%lld,%lld,%lld,%lld,%lld\n",
                (long long)bid,
                (long long)s0.q0, (long long)s0.q1, (long long)s0.a0,
                (long long)s0.b0, (long long)s0.a1, (long long)s0.b1,
                (long long)s1.q0, (long long)s1.q1, (long long)s1.a0,
                (long long)s1.b0, (long long)s1.a1, (long long)s1.b1);
#ifdef RADIUS_HAVE_VEC
        if (small != 0) {
            RadiusRunSegs<DD, FP16, true>(a, s0, s1);
        } else {
            RadiusRunSegs<DD, FP16, false>(a, s0, s1);
        }
#else
        (void)small;                    // A 列没有 SMALL_US 分支：两种取值都走同一条标量链
        RadiusRunSegs<DD, FP16>(a, s0, s1);
#endif
    }
    // 双向金丝雀：写窗口两侧各 PAD+ofs / PAD 槽
    for (int64_t t = 0; t < PAD + ofs; ++t) {
        if (base[(size_t)t] != 424242) {
            fprintf(stderr, "CANARY 左越界写 off=%lld ofs=%lld idx=%lld\n",
                    (long long)off, (long long)ofs, (long long)t);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (base[(size_t)(PAD + ofs + 2 * E + t)] != 424242) {
            fprintf(stderr, "CANARY 右越界写 off=%lld ofs=%lld idx=%lld\n",
                    (long long)off, (long long)ofs, (long long)t);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = base[(size_t)(PAD + ofs + t)]; }
}

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> [bn] [ofs] [mode] [small] [xmis] [ymis]\n", argv[0]);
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
    int64_t bn    = (argc > 3) ? atoll(argv[3]) : 1;
    int64_t ofs   = (argc > 4) ? atoll(argv[4]) : 0;
    int64_t mode  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t small = (argc > 6) ? atoll(argv[6]) : 0;
    int64_t xmis  = (argc > 7) ? atoll(argv[7]) : 0;
    int64_t ymis  = (argc > 8) ? atoll(argv[8]) : 0;
    if (bn < 1) { bn = 1; }
    if (ofs < 0) { ofs = 0; }
    if (ofs > 7) { ofs = 7; }

    std::vector<uint8_t> xb, yb;
    const uint8_t *xp = phase_buf(c.xbuf, xb, (size_t)xmis);
    const uint8_t *yp = phase_buf(c.ybuf, yb, (size_t)ymis);

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, xp, yp, out, bn, ofs, mode, small); }
        else        { run_one<3, false>(c, xp, yp, out, bn, ofs, mode, small); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, xp, yp, out, bn, ofs, mode, small); }
        else        { run_one<2, false>(c, xp, yp, out, bn, ofs, mode, small); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
    fprintf(stderr, "C5 c6hit=%lld us4=%lld cells=%lld seg=%lld yfb=%lld\n",
            v1965_c6hit, v1965_us4, v1965_cells, v1965_seg, v1965_yfb);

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
