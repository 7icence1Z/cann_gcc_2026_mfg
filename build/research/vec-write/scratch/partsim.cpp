// 输出归属（ownership）模拟器 —— 只用于 build/research/vec-write/scratch/
//
// 回答一个问题：**每个 8 字节槽到底被几个核写过？**
//   ① 现方案（v324 Process()：快路 = 整查询，慢路 = 按绝对 64 B 缓存行切 + 接缝行）
//   ② 拟议方案（整查询 burst 写 ⇒ 只许走快路：off==0 && k%8==0，按查询号切块）
//
// 关键结构事实（本文件正是靠它把 O(m*k) 降到 O(核数)）：
//   一个核对一行写出的槽集合恒为**一个连续区间**
//     W_r(bid) = [q0*k, q1*k) ∩ [a_r, b_r)              （q0/q1 取该段的查询区间）
//   因为扫描只会按槽号升序、每槽恰好写一次。
//
// 判据（三条全为 0 才算通过）：
//   miss  = 一次都没被写的槽数
//   dup   = 被 ≥2 个核写的槽数
//   share = 被 ≥2 个核碰过的 64 B 缓存行数
// 额外打印 split = "被 ≥2 个核写的查询"数、maxq = 单查询最多几个核写 ——
//   它直接决定"整查询一次 burst"能不能用（split 必须为 0）。
//
// 编译：g++ -O2 -std=c++17 partsim.cpp -o partsim.exe
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <algorithm>

struct Seg { int64_t q0, q1, a0, b0, a1, b1; };

// ---- v324 Process() 的归属计算：逐行抄自 ops/radius/v324-nospin/op_kernel/radius.cpp:531-644 ----
static void part_v324(int64_t m, int64_t kk, int64_t bn, int64_t bid, int64_t off,
                      Seg &s0, Seg &s1, bool &any) {
    const int64_t e = m * kk;
    s0 = Seg{0, 0, 0, 0, 0, 0};
    s1 = Seg{0, 0, 0, 0, 0, 0};
    any = false;
    if (off == 0 && (kk & 7) == 0) {                       // 快路
        const int64_t q0 = m * bid / bn;
        const int64_t q1 = m * (bid + 1) / bn;
        if (q0 >= q1) { return; }
        s0 = Seg{q0, q1, 0, e, 0, e};
        any = true;
        return;
    }
    // 慢路：两个行各自吸附到绝对 64 B 行首
    const int64_t ph0 = ((64 - off) & 63) >> 3;
    const int64_t ph1 = (ph0 - (e & 7)) & 7;
    const int64_t qs0 = m * bid / bn;
    const int64_t qs1 = m * (bid + 1) / bn;
    int64_t lo0, hi0, lo1, hi1;
    if (bid == 0) { lo0 = 0; } else { lo0 = qs0 * kk + ((ph0 - qs0 * kk) & 7); if (lo0 > e) { lo0 = e; } }
    hi0 = qs1 * kk + ((ph0 - qs1 * kk) & 7);
    if (hi0 > e) { hi0 = e; }
    if (bid == bn - 1) { hi0 = e; }
    if (bid == 0) { lo1 = (ph1 < e) ? ph1 : e; }
    else { lo1 = qs0 * kk + ((ph1 - qs0 * kk) & 7); if (lo1 > e) { lo1 = e; } }
    hi1 = qs1 * kk + ((ph1 - qs1 * kk) & 7);
    if (hi1 > e) { hi1 = e; }
    if (bid == bn - 1) { hi1 = e; }
    if (lo0 > hi0) { lo0 = hi0; }
    if (lo1 > hi1) { lo1 = hi1; }

    int64_t qa0 = 0x7FFFFFFFFFFFFFFFLL, qa1 = 0;
    if (lo0 < hi0) { qa0 = lo0 / kk; qa1 = (hi0 + kk - 1) / kk; }
    if (lo1 < hi1) {
        const int64_t t0 = lo1 / kk, t1 = (hi1 + kk - 1) / kk;
        if (t0 < qa0) { qa0 = t0; }
        if (t1 > qa1) { qa1 = t1; }
    }
    if (qa0 < 0) { qa0 = 0; }
    if (qa1 > m) { qa1 = m; }
    if (qa0 < qa1) {
        s0 = Seg{qa0, qa1, lo0, hi0, lo1, hi1};
        any = true;
    }
    // 接缝行：row0 尾段与 row1 头段落在同一条 64 B 行，整行归最后一个核
    if (ph1 > 0 && hi0 == e && lo0 < hi0) {
        const int64_t b1 = (ph1 < e) ? ph1 : e;
        int64_t q1s = (b1 + kk - 1) / kk;
        if (q1s > m) { q1s = m; }
        s1 = Seg{0, q1s, 0, 0, 0, b1};
        any = true;
    }
    if (s0.q0 >= s0.q1 && s1.q0 >= s1.q1) { any = false; }
}

struct Res { long long miss, dup, share, split, maxq; };

static Res run_case(int64_t m, int64_t kk, int64_t bn, int64_t off, bool use_new) {
    const int64_t e = m * kk;
    std::vector<int32_t> d0((size_t)e + 1, 0), d1((size_t)e + 1, 0);
    const int64_t lineBase = off / 64;                        // 绝对行号的起点
    const int64_t nline = lineBase + (off + 16 * e + 63) / 64 + 2;
    std::vector<std::vector<int>> lc((size_t)nline);
    std::vector<std::vector<int>> qc((size_t)m);              // 每条查询被哪些核碰过（任一行）

    for (int64_t bid = 0; bid < bn; ++bid) {
        Seg segs[2];
        bool any = false;
        if (use_new) {
            const int64_t q0 = m * bid / bn, q1 = m * (bid + 1) / bn;
            segs[0] = Seg{q0, q1, 0, e, 0, e};
            segs[1] = Seg{0, 0, 0, 0, 0, 0};
            any = (q0 < q1);
        } else {
            bool a2 = false;
            part_v324(m, kk, bn, bid, off, segs[0], segs[1], a2);
            any = a2;
        }
        if (!any) { continue; }
        for (int t = 0; t < 2; ++t) {
            const Seg &g = segs[t];
            if (g.q0 >= g.q1) { continue; }
            for (int r = 0; r < 2; ++r) {
                const int64_t a = r ? g.a1 : g.a0;
                const int64_t b = r ? g.b1 : g.b0;
                int64_t lo = std::max(a, g.q0 * kk);
                const int64_t hi = std::min(b, g.q1 * kk);
                if (lo >= hi) { continue; }
                std::vector<int32_t> &dd = r ? d1 : d0;
                dd[(size_t)lo] += 1;
                dd[(size_t)hi] -= 1;
                const int64_t bytes0 = off + 8 * (r ? (e + lo) : lo);
                const int64_t bytes1 = off + 8 * (r ? (e + hi - 1) : (hi - 1));
                const int64_t L0 = bytes0 / 64, L1 = bytes1 / 64;
                for (int64_t L = L0; L <= L1; ++L) { lc[(size_t)L].push_back((int)bid); }
                const int64_t i0 = lo / kk, i1 = (hi - 1) / kk;
                for (int64_t i = i0; i <= i1; ++i) { qc[(size_t)i].push_back((int)bid); }
            }
        }
    }
    Res r{0, 0, 0, 0, 0};
    // 前缀和还原"每槽被写次数"
    std::vector<int32_t> c0((size_t)e, 0), c1((size_t)e, 0);
    int32_t acc = 0;
    for (int64_t s = 0; s < e; ++s) { acc += d0[(size_t)s]; c0[(size_t)s] = acc; }
    acc = 0;
    for (int64_t s = 0; s < e; ++s) { acc += d1[(size_t)s]; c1[(size_t)s] = acc; }
    for (int64_t s = 0; s < e; ++s) {
        if (c0[(size_t)s] == 0) { ++r.miss; }
        if (c0[(size_t)s] >= 2) { ++r.dup; }
        if (c1[(size_t)s] == 0) { ++r.miss; }
        if (c1[(size_t)s] >= 2) { ++r.dup; }
    }
    for (size_t L = 0; L < lc.size(); ++L) {
        if (lc[L].empty()) { continue; }
        std::sort(lc[L].begin(), lc[L].end());
        lc[L].erase(std::unique(lc[L].begin(), lc[L].end()), lc[L].end());
        if (lc[L].size() >= 2) { ++r.share; }
    }
    for (int64_t i = 0; i < m; ++i) {
        std::vector<int> &v = qc[(size_t)i];
        std::sort(v.begin(), v.end());
        v.erase(std::unique(v.begin(), v.end()), v.end());
        if (v.size() >= 2) { ++r.split; }
        if ((long long)v.size() > r.maxq) { r.maxq = (long long)v.size(); }
    }
    return r;
}

int main(void) {
    const int64_t MS[] = {1, 2, 3, 5, 8, 17, 40, 75, 200, 1000};
    const int64_t KS[] = {4, 8, 12, 16, 24, 32, 64, 128};
    const int64_t BN[] = {1, 2, 3, 4, 5, 7, 8, 20, 40, 64};
    const int64_t OFF[] = {0, 8, 16, 24, 32, 40, 48, 56};
    long long nfast = 0, nslow = 0, badFast = 0, badSlow = 0, badNew = 0;
    long long splitSlow = 0, splitSlowMax = 0;
    std::printf("# m k bn off | old miss dup share split maxq | new(fast) miss dup share split maxq\n");
    for (size_t a = 0; a < sizeof(MS) / sizeof(MS[0]); ++a)
    for (size_t b = 0; b < sizeof(KS) / sizeof(KS[0]); ++b)
    for (size_t c = 0; c < sizeof(BN) / sizeof(BN[0]); ++c)
    for (size_t d = 0; d < sizeof(OFF) / sizeof(OFF[0]); ++d) {
        const int64_t m = MS[a], k = KS[b], bn = BN[c], off = OFF[d];
        const bool fast = (off == 0 && (k & 7) == 0);
        Res ro = run_case(m, k, bn, off, false);
        if (fast) {
            ++nfast;
            if (ro.miss || ro.dup || ro.share || ro.split) { ++badFast; }
            Res rn = run_case(m, k, bn, off, true);
            if (rn.miss || rn.dup || rn.share || rn.split) { ++badNew; }
            std::printf("%lld %lld %lld %lld | %lld %lld %lld %lld %lld | %lld %lld %lld %lld %lld\n",
                        (long long)m, (long long)k, (long long)bn, (long long)off,
                        ro.miss, ro.dup, ro.share, ro.split, ro.maxq,
                        rn.miss, rn.dup, rn.share, rn.split, rn.maxq);
        } else {
            ++nslow;
            if (ro.miss || ro.dup || ro.share) { ++badSlow; }
            if (ro.split) { ++splitSlow; if (ro.maxq > splitSlowMax) { splitSlowMax = ro.maxq; } }
            std::printf("%lld %lld %lld %lld | %lld %lld %lld %lld %lld | - - - - -\n",
                        (long long)m, (long long)k, (long long)bn, (long long)off,
                        ro.miss, ro.dup, ro.share, ro.split, ro.maxq);
        }
    }
    std::printf("\n# 快路(miss/dup/share/split 全零)    %lld 个组合，违反 %lld 个\n", nfast, badFast);
    std::printf("# 慢路(miss/dup/share 全零)        %lld 个组合，违反 %lld 个\n", nslow, badSlow);
    std::printf("# 慢路里\"单查询被多核写\"的组合       %lld 个（最多 %lld 个核写同一查询）\n", splitSlow, splitSlowMax);
    std::printf("# 拟议(整查询)在快路 %lld 个组合上违反 %lld 个\n", nfast, badNew);
    return (badFast || badNew) ? 1 : 0;
}
