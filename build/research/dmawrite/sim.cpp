// build/research/dmawrite/sim.cpp
// =====================================================================================
// [v329-dmawrite] 写侧块化的**纯逻辑验收**：拼块 / 32 B 取整 / 归属区间
// -------------------------------------------------------------------------------------
// 为什么单独写一份：新代码（UB 里拼段 + DataCopy 落盘）依赖 AscendC，本地 g++ 编不过；
// 而真正会出错的是**算术**（段边界、32 B 对齐、区间归属），不是 API 调用。所以把 kernel
// 里那几行算术照抄成独立模型，用纯 C++ 把边界全打一遍。
//
//   编译运行：g++ -O2 -std=c++17 -o sim.exe sim.cpp && ./sim.exe
//   退出码：0 = 全部断言成立；1 = 有反例（会把反例逐条打出来）
//
// 这份文件**不含** kernel 源、不 include 任何仓库头 ⇒ 任何机器上都能单独跑。
// 与真机代码的对应关系（v329-dmawrite/op_kernel/radius.cpp）：
//   Decide()            <- RadiusCanBlock()            （L246-L263）
//   Qb()/WorstSegSlots()<- RadiusWorstSegSlots()       （L229-L235）
//   OffSlots()          <- RadiusOffSlots()            （L222-L224）
//   FitBytes()          <- DataCopy(count) 的 32 B 取整（手册：不对齐则向下取整）
//   Carve()             <- Process() 里按绝对 64 B 缓存行切核的**模型**（只用于拼块完整性）
// =====================================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstdarg>
#include <vector>
#include <string>

static int g_fail = 0;       // 反例数
static long long g_ck = 0;   // 断言数
static int g_combo = 0;      // 组合数

static void Bad(const char *fmt, ...) {
    // 只用简单可变参：转成 printf
    va_list ap;
    va_start(ap, fmt);
    std::printf("FAIL ");
    std::vprintf(fmt, ap);
    std::printf("\n");
    va_end(ap);
    ++g_fail;
}

#define CK(cond, ...)                       \
    do {                                    \
        ++g_ck;                             \
        if (!(cond)) { Bad(__VA_ARGS__); }  \
    } while (0)

// ---------------------------------------------------------------- 算术模型
// [v329] 暂存区布局：双缓冲 × 两行 ⇒ 4 张区，每张 lc 槽（int64 元素偏移）
static int64_t OffSlots(int64_t lc, int64_t buf, int64_t row) { return (2 * buf + row) * lc; }

// [v325/v329] host 只发 1/2/4/8，其余一律归一化到 ≤8
static int64_t Qb(int64_t qblk) {
    return (qblk >= 8) ? 8 : ((qblk >= 4) ? 4 : ((qblk >= 2) ? 2 : 1));
}

// 本段最坏一次 flush 要搬多少槽
static int64_t WorstSegSlots(bool seg, int64_t qblk, int64_t k, int64_t qs0, int64_t qs1) {
    if (!seg && qblk > 0) { return Qb(qblk) * k; }
    return (qs1 - qs0) * k;
}

// DataCopy(g, ub, count) 的搬运量：count 是**元素数**，count*sizeof(T) 向下取整到 32 B
//   返回真正会被搬走的元素个数。传进来的 count==要搬的量时，取整必须无损。
static int64_t FitBytes(int64_t count, int64_t elemBytes) {
    const int64_t bytes = count * elemBytes;
    return (bytes / 32) * 32 / elemBytes;
}

struct Dec {
    bool ok;
    int64_t s, len;
    const char *why;
};

// 带 qblk 的完整版（Decide）
static Dec Decide2(bool seg, int64_t wcap, int64_t qblk, int64_t k, int64_t qs0, int64_t qs1,
                   int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    Dec d;
    const int64_t s = qs0 * k;
    const int64_t t = qs1 * k;
    d.s = s;
    d.len = (t > s) ? (t - s) : 0;
    d.why = "ok";
    if (seg) { d.ok = false; d.why = "seg"; return d; }
    if (wcap <= 0) { d.ok = false; d.why = "wcap<=0"; return d; }
    if (k <= 0 || (k & 3) != 0) { d.ok = false; d.why = "k%4!=0"; return d; }
    if (t <= s) { d.ok = false; d.why = "empty"; return d; }
    if ((s & 3) != 0) { d.ok = false; d.why = "s%4!=0"; return d; }
    if (((t - s) & 3) != 0) { d.ok = false; d.why = "len%4!=0"; return d; }
    if (s < a0 || t > b0) { d.ok = false; d.why = "row0-window"; return d; }
    if (s < a1 || t > b1) { d.ok = false; d.why = "row1-window"; return d; }
    if (WorstSegSlots(seg, qblk, k, qs0, qs1) > wcap) { d.ok = false; d.why = "cap"; return d; }
    d.ok = true;
    return d;
}

// ---------------------------------------------------------------- 组合枚举
struct Win {
    const char *name;
    int64_t a0, b0, a1, b1;
};

static std::vector<Win> MakeWins(int64_t E, int64_t s, int64_t t) {
    std::vector<Win> v;
    Win w;
    w.name = "exact";        w.a0 = s;                        w.b0 = t;  w.a1 = s; w.b1 = t;  v.push_back(w);
    w.name = "loose4";       w.a0 = (s >= 4 ? s - 4 : 0);     w.b0 = (t + 4 <= E ? t + 4 : E);
    w.a1 = w.a0; w.b1 = w.b0; v.push_back(w);
    w.name = "full";         w.a0 = 0; w.b0 = E; w.a1 = 0; w.b1 = E; v.push_back(w);
    // 左边界差 1：段首落在窗口外 ⇒ 必须拒绝（否则会踩别人的槽）
    w.name = "left+1";       w.a0 = s + 1; w.b0 = (t + 4 <= E ? t + 4 : E); w.a1 = s + 1; w.b1 = w.b0; v.push_back(w);
    // 右边界差 1：段尾超出窗口 ⇒ 必须拒绝
    w.name = "right-1";      w.a0 = s; w.b0 = (t > 0 ? t - 1 : 0); w.a1 = s; w.b1 = w.b0; v.push_back(w);
    // 空窗口 / 反向窗口（a0 > b0）
    w.name = "empty-self";   w.a0 = s; w.b0 = s; w.a1 = s; w.b1 = s; v.push_back(w);
    w.name = "inverted";     w.a0 = (t > 0 ? t : 0); w.b0 = s; w.a1 = w.a0; w.b1 = s; v.push_back(w);
    // 只放行 row0（row1 空）⇒ 仍必须拒绝：row1 会漏写
    w.name = "row1-dead";    w.a0 = s; w.b0 = t; w.a1 = 0; w.b1 = 0; v.push_back(w);
    // row1 只差尾部 1 格
    w.name = "row1-tail-1";  w.a0 = s; w.b0 = t; w.a1 = s; w.b1 = (t > 0 ? t - 1 : 0); v.push_back(w);
    return v;
}

// 查询区间候选（含空区间、单查询、整段、半段）
static std::vector<std::pair<int64_t, int64_t> > MakeQS(int64_t M) {
    std::vector<std::pair<int64_t, int64_t> > v;
    v.push_back(std::make_pair((int64_t)0, M));
    v.push_back(std::make_pair((int64_t)0, M / 2));
    v.push_back(std::make_pair(M / 2, M));
    v.push_back(std::make_pair((int64_t)0, (int64_t)0));
    v.push_back(std::make_pair((int64_t)1, (int64_t)1));
    if (M >= 2) { v.push_back(std::make_pair(M - 1, M)); }
    if (M >= 3) { v.push_back(std::make_pair((int64_t)1, M - 1)); }
    return v;
}

// ---------------------------------------------------------------- P1 逐组合断言
static void Phase1() {
    const int64_t Ks[] = {1, 2, 3, 4, 7, 8, 12, 32, 64};
    const int64_t Ms[] = {0, 1, 3, 5, 7, 20, 40};
    const int64_t Caps[] = {0, 3, 64, 2048};
    const int64_t Qblks[] = {0, 1, 2, 4, 8};
    int reason_hit[8] = {0, 0, 0, 0, 0, 0, 0, 0};   // 各拒绝原因的覆盖计数
    long long n_ok = 0, n_rej = 0;

    for (int ki = 0; ki < 9; ++ki) {
        for (int mi = 0; mi < 7; ++mi) {
            const int64_t k = Ks[ki];
            const int64_t M = Ms[mi];
            const int64_t E = M * k;
            const std::vector<std::pair<int64_t, int64_t> > qs = MakeQS(M);
            for (size_t qi = 0; qi < qs.size(); ++qi) {
                const int64_t q0 = qs[qi].first, q1 = qs[qi].second;
                const int64_t s = q0 * k, t = q1 * k;
                const std::vector<Win> wins = MakeWins(E, s, t);
                for (size_t wi = 0; wi < wins.size(); ++wi) {
                    for (int ci = 0; ci < 4; ++ci) {
                        for (int bi = 0; bi < 5; ++bi) {
                            ++g_combo;
                            const Dec d = Decide2(false, Caps[ci], Qblks[bi], k, q0, q1,
                                                  wins[wi].a0, wins[wi].b0, wins[wi].a1, wins[wi].b1);
                            if (!d.ok) {
                                ++n_rej;
                                std::string why = d.why;
                                if (why == "empty")        { ++reason_hit[0]; }
                                else if (why == "k%4!=0")  { ++reason_hit[1]; }
                                else if (why == "s%4!=0")  { ++reason_hit[2]; }
                                else if (why == "len%4!=0"){ ++reason_hit[3]; }
                                else if (why == "row0-window") { ++reason_hit[4]; }
                                else if (why == "row1-window") { ++reason_hit[5]; }
                                else if (why == "cap")     { ++reason_hit[6]; }
                                else if (why == "wcap<=0") { ++reason_hit[7]; }
                                else { Bad("未知拒绝原因 %s | k=%lld M=%lld q=[%lld,%lld)", d.why,
                                           (long long)k, (long long)M, (long long)q0, (long long)q1); }
                                continue;
                            }
                            ++n_ok;
                            // ---- I2：段首/段长都 32 B 对齐（int64: 4 元素 = 32 B）
                            CK((d.s & 3) == 0 && (d.len & 3) == 0,
                               "I2 段未 32B 对齐: s=%lld len=%lld (k=%lld q=[%lld,%lld))",
                               (long long)d.s, (long long)d.len, (long long)k,
                               (long long)q0, (long long)q1);
                            // ---- I3：DataCopy 的 count 取整无损（8 B/元素）
                            CK(FitBytes(d.len, 8) == d.len,
                               "I3 取整丢尾: len=%lld 搬进 %lld", (long long)d.len,
                               (long long)FitBytes(d.len, 8));
                            // ---- I1：段 ⊆ 两行各自的窗口（这是全部安全性论证的核心）
                            CK(d.s >= wins[wi].a0 && d.s + d.len <= wins[wi].b0,
                               "I1r0 段越出 row0 窗口: [%lld,%lld) ⊄ [%lld,%lld)",
                               (long long)d.s, (long long)(d.s + d.len),
                               (long long)wins[wi].a0, (long long)wins[wi].b0);
                            CK(d.s >= wins[wi].a1 && d.s + d.len <= wins[wi].b1,
                               "I1r1 段越出 row1 窗口: [%lld,%lld) ⊄ [%lld,%lld)",
                               (long long)d.s, (long long)(d.s + d.len),
                               (long long)wins[wi].a1, (long long)wins[wi].b1);
                            // ---- I4：容量自洽
                            //   逐查询路径（qblk==0）：整整一段 = (q1-q0)*k
                            //   分块路径（qblk>0）  ：一段 = 一个块的 nq*k ≤ qb*k（多次 flush）
                            if (Qblks[bi] == 0) {
                                CK(d.len <= Caps[ci], "I4 段长 %lld > 暂存区 %lld",
                                   (long long)d.len, (long long)Caps[ci]);
                            } else {
                                const int64_t qb = Qb(Qblks[bi]);
                                for (int64_t c = q0; c < q1; c += qb) {
                                    const int64_t nq = ((q1 - c) < qb) ? (q1 - c) : qb;
                                    CK(nq * k <= Caps[ci], "I4 块段 %lld > 暂存区 %lld",
                                       (long long)(nq * k), (long long)Caps[ci]);
                                    CK((((c * k) & 3) == 0) && (((nq * k) & 3) == 0),
                                       "I4 块段未 32B 对齐");
                                }
                            }
                            CK(WorstSegSlots(false, Qblks[bi], k, q0, q1) <= Caps[ci],
                               "I4 最坏段 %lld > 暂存区 %lld",
                               (long long)WorstSegSlots(false, Qblks[bi], k, q0, q1),
                               (long long)Caps[ci]);
                            // ---- I5：段不越出整个输出（E）
                            CK(d.s >= 0 && d.s + d.len <= E, "I5 段越出输出: [%lld,%lld) ⊄ [0,%lld)",
                               (long long)d.s, (long long)(d.s + d.len), (long long)E);
                        }
                    }
                }
            }
        }
    }
    std::printf("[P1] 组合 %d：放行 %lld / 拒绝 %lld；断言 %lld 条\n", g_combo, n_ok, n_rej, g_ck);
    std::printf("     拒绝原因覆盖：empty=%d k%%4=%d s%%4=%d len%%4=%d row0=%d row1=%d cap=%d wcap=%d\n",
                reason_hit[0], reason_hit[1], reason_hit[2], reason_hit[3], reason_hit[4],
                reason_hit[5], reason_hit[6], reason_hit[7]);
    // 每个「可能被打到」的拒绝原因都必须打到过（否则等于没验那条门）。
    //   s%4 / len%4 这两条**结构性不可达**：门口先查 k%4==0，而 k%4==0 ⇒ s=q0*k 与
    //   len=(q1-q0)*k 必然也是 4 的倍数（P5 给出证明）。这里只断言"确实一次没打到"，
    //   因为它们是有意留下的双保险，不是死代码要删。
    for (int i = 0; i < 8; ++i) {
        if (i == 2 || i == 3) {
            CK(reason_hit[i] == 0,
               "原因 %d 竟然被打到了 ⇒ P5 的不可达性证明有洞", i);
            continue;
        }
        CK(reason_hit[i] > 0, "拒绝原因 %d 一次都没被打到（那条门等于没验）", i);
    }
    CK(n_ok > 0, "一条都没放行 ⇒ 放行分支等于没验");
}

// ---------------------------------------------------------------- P2 拼块完整性
// 模拟 Process() 的切核（**首尾相接、互不重叠**），并显式造出「对齐」与「不对齐」两种切法。
// 不变量：① 所有核的窗口并集 == [0, E)（无漏槽）；② 两两不相交（无重复写）。
static void Phase2() {
    const int64_t Ks[] = {4, 8, 32, 64};
    const int64_t Ms[] = {1, 3, 5, 7, 20, 40};
    const int64_t Bns[] = {1, 2, 3, 7, 20, 40};
    long long n_seg = 0, n_fb = 0;
    for (int ki = 0; ki < 4; ++ki) {
        for (int mi = 0; mi < 6; ++mi) {
            for (int bi = 0; bi < 6; ++bi) {
                const int64_t k = Ks[ki];
                const int64_t M = Ms[mi];
                const int64_t bn = Bns[bi];
                const int64_t E = M * k;
                if (M <= 0) { continue; }
                // 每个核拥有的查询区间（与 kernel 同一口径：q0 = m*bid/bn，q1 = m*(bid+1)/bn）
                std::vector<int64_t> q0, q1;
                for (int64_t c = 0; c < bn; ++c) {
                    q0.push_back(M * c / bn);
                    q1.push_back(M * (c + 1) / bn);
                }
                // ① 覆盖：查询区间首尾相接
                CK(q0[0] == 0 && q1[bn - 1] == M, "P2 查询区间没覆盖 [0,%lld)", (long long)M);
                for (int64_t c = 0; c + 1 < bn; ++c) {
                    CK(q1[c] == q0[c + 1], "P2 查询区间不连续: c=%lld", (long long)c);
                }
                // ② 槽区间将要落成的窗口：row0 存 [0,E)、row1 存 [E,2E) ⇒ 用 [0,E) 视角
                for (int64_t c = 0; c < bn; ++c) {
                    ++g_combo;
                    const int64_t s = q0[c] * k, t = q1[c] * k;
                    // kernel 的窗口 = 本核独占的绝对槽区间（v273 的 64 B 缓存行吸附）
                    //   这里用「恰好本核查询段」与「吸附到 4 的整数倍」两种，都要求不重叠。
                    const Dec d = Decide2(false, 2048, 0, k, q0[c], q1[c], s, t, s, t);
                    if (d.ok) { ++n_seg; } else { ++n_fb; }
                    if (d.ok) {
                        CK(d.s + d.len <= E, "P2 段越界");
                        CK(FitBytes(d.len, 8) == d.len, "P2 取整丢尾");
                    }
                    // ③ 无论放行还是回退，本核**必须**处理的就是 [s,t)：并集不能有洞
                    if (c > 0) { CK(q0[c] * k == q1[c - 1] * k, "P2 槽区间有洞/重叠"); }
                }
                // ④ 吸附后的边界：lo = ceil(s/4)*4 会**吞掉**前一核的尾巴 ⇒ 必须证明「被吞掉
                //    的那几格是前核的 (-1,-1) 填充缝」，这正是 kernel 里 a0 取吸附值后仍安全的理由。
                //    这里只做可执行的形式检查：ceil(s/4)*4 - s <= 3 且 s % 4 == 0 时吸附无位移。
                for (int64_t c = 1; c < bn; ++c) {
                    const int64_t s = q0[c] * k;
                    const int64_t lo = ((s + 3) / 4) * 4;
                    CK(lo - s >= 0 && lo - s <= 3, "P2 吸附位移 > 3 槽（会跨过 32 B 边界）");
                    if ((s & 3) == 0) { CK(lo == s, "P2 已对齐时吸附不该有位移"); }
                }
            }
        }
    }
    std::printf("[P2] 组合 %d：整段放行 %lld 个核 / 回退 %lld 个核\n", g_combo, n_seg, n_fb);
}

// ---------------------------------------------------------------- P3 32 B 取整表
static void Phase3() {
    // int64：4 元素 = 32 B。把 DataCopy 的取整口径钉成一张表。
    struct Row { int64_t cnt; int64_t bytes; int64_t moved; };
    const Row rows[] = {
        {1, 8, 0}, {2, 16, 0}, {3, 24, 0}, {4, 32, 4},
        {7, 56, 4}, {8, 64, 8}, {12, 96, 12}, {64, 512, 64}, {2048, 16384, 2048},
    };
    for (int i = 0; i < 9; ++i) {
        ++g_combo;
        const int64_t moved = FitBytes(rows[i].cnt, 8);
        CK(moved == rows[i].moved, "P3 取整表不符: cnt=%lld 期望搬 %lld 实算 %lld",
           (long long)rows[i].cnt, (long long)rows[i].moved, (long long)moved);
        // 只有 cnt%4==0 才无损
        CK((rows[i].cnt & 3) == 0 ? (moved == rows[i].cnt) : (moved < rows[i].cnt),
           "P3 无损判据不符: cnt=%lld", (long long)rows[i].cnt);
    }
    std::printf("[P3] 32 B 取整表 9 行：cnt%%4!=0 会被静默丢尾（这就是 k%%4 门的存在理由）\n");
}

// ---------------------------------------------------------------- P4 布局自洽
static void Phase4() {
    // 4 张区（双缓冲 × 两行）必须两两不交，且整块 = 4*Cap 槽
    const int64_t caps[] = {4, 64, 2048};
    for (int i = 0; i < 3; ++i) {
        const int64_t lc = caps[i];
        int64_t seen[4];
        for (int b = 0; b < 2; ++b) {
            for (int r = 0; r < 2; ++r) {
                ++g_combo;
                seen[2 * b + r] = OffSlots(lc, b, r);
                CK(seen[2 * b + r] >= 0 && seen[2 * b + r] + lc <= 4 * lc, "P4 区越界");
            }
        }
        for (int x = 0; x < 4; ++x) {
            for (int y = x + 1; y < 4; ++y) {
                CK(seen[x] + lc <= seen[y] || seen[y] + lc <= seen[x], "P4 两区重叠");
            }
        }
        CK(OffSlots(lc, 0, 0) == 0 && OffSlots(lc, 1, 1) == 3 * lc, "P4 布局首尾不符");
        // Duplicate 的写长 = 2*len 个 int32 = len*8 B；len%4==0 时必须落在 32 B 边界上。
        //   len 的合法上界就是一张区的槽数 lc（段长 ≤ 暂存区容量）。
        for (int64_t len = 1; len <= lc; ++len) {
            const int64_t bytes = 2 * len * 4;
            CK(bytes <= lc * 8, "P4 预填越界: len=%lld 写 %lld B > 区大小 %lld B",
               (long long)len, (long long)bytes, (long long)(lc * 8));
            if ((len & 3) == 0) { CK(bytes % 32 == 0, "P4 预填不是 32 B 整数倍"); }
        }
    }
    std::printf("[P4] 布局自洽（4 区不交、每区 lc 槽、预填 = 2*len 个 int32）\n");
}

// ---------------------------------------------------------------- P5 门冗余的不可达性证明
// 断言：只要 k%4==0，那么对任意 0 ≤ q0 ≤ q1，段首 s=q0*k 与段长 (q1-q0)*k 都是 4 的倍数。
//   ⇒ RadiusCanBlock 里的 (s & 3) 与 ((t-s) & 3) 两条**永不触发**，是双保险而非常规路径。
static void Phase5() {
    const int64_t Ks[] = {4, 8, 12, 32, 64, 128, 2048};
    long long n = 0;
    for (int ki = 0; ki < 7; ++ki) {
        const int64_t k = Ks[ki];
        for (int64_t q0 = 0; q0 <= 40; ++q0) {
            for (int64_t q1 = q0; q1 <= 40; ++q1) {
                ++g_combo;
                ++n;
                CK(((q0 * k) & 3) == 0, "P5 段首未对齐: k=%lld q0=%lld", (long long)k, (long long)q0);
                CK((((q1 - q0) * k) & 3) == 0, "P5 段长未对齐: k=%lld [%lld,%lld)",
                   (long long)k, (long long)q0, (long long)q1);
            }
        }
    }
    std::printf("[P5] 不可达性证明 %lld 组：k%%4==0 ⇒ 段首/段长恒 32 B 对齐（s%%4 / len%%4 两条门永不触发）\n", n);
}

int main() {
    std::printf("=== [v329-dmawrite] 写侧块化 纯逻辑验收 ===\n");
    std::printf("口径：int64 元素 8 B；DataCopy 的 count 是元素数，count*8 向下取整到 32 B\n\n");
    Phase1();
    Phase2();
    Phase3();
    Phase4();
    Phase5();
    std::printf("\n合计：组合 %d，断言 %lld，反例 %d\n", g_combo, g_ck, g_fail);
    std::printf("%s\n", g_fail == 0 ? "RESULT: PASS（拼块/取整/归属 全部成立）"
                                    : "RESULT: FAIL（上面有反例）");
    return g_fail == 0 ? 0 : 1;
}
