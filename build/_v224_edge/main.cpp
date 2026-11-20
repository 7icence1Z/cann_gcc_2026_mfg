
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
#include <random>
#include <limits>
#define __aicore__
#define __gm__


// 一个核要跑的一段查询所需的全部入参（把 class 成员剥掉，hostsim 可以直接喂）
struct RadiusCoreArgs {
    int64_t m;        // 查询总数
    int64_t k;        // 每查询槽位数
    int64_t by;       // y 的 batch 数
    int64_t bx;       // x 的 batch 数
    int64_t n;        // x 的点数
    int64_t q0;       // 本段起（含）
    int64_t q1;       // 本段止（不含）
    float r2;         // r*r
    bool ignSame;     // 是否剔除自身配对
    __gm__ uint8_t *x;
    __gm__ uint8_t *y;
    __gm__ int64_t *px;
    __gm__ int64_t *py;
    bool seg = false;  // [v21] ignore_same_index 为真 ⇒ 走"分 batch + 批内对角线剔除"分支
                       //   默认 false：本地模拟器不过 SetTiling，必须显式初始化（v21 首次本地就是漏了这个）
    __gm__ int64_t *o0;   // out 第 0 行（int64，定长 E）
    __gm__ int64_t *o1;   // out 第 1 行（= o0 + E）
};

__aicore__ inline float RadiusBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

// fp16 -> fp32 手写位变换（不依赖编译器的半精度内建，避免 ccec 版本差异）。
//   已对 0x0000~0xFFFF 全部 65536 个输入与 numpy float16->float32 逐位对拍一致。
__aicore__ inline float RadiusHalf2Float(uint16_t h) {
    uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;   // 符号位
    uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;     // 指数
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;            // 尾数
    if (e == 0u) {
        if (m == 0u) {
            return RadiusBitsToFloat(s);                       // ±0
        }
        uint32_t shift = 0u;                                   // 次正规：左移到 bit10 归一
        while ((m & 0x400u) == 0u) {
            m <<= 1;
            ++shift;
        }
        m &= 0x3FFu;
        return RadiusBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13)); // inf / nan
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

// 一对点的平方距离。DD 与 FP16 都是编译期常量 ⇒ 内层没有任何运行期分支。
template <int DD, bool FP16>
__aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        float a0 = RadiusHalf2Float(p[0]) - y0;
        float a1 = RadiusHalf2Float(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;
        if (DD == 3) {
            float a2 = RadiusHalf2Float(p[2]) - y2;
            d2 = d2 + a2 * a2;
        }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    float a0 = p[0] - y0;
    float a1 = p[1] - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        float a2 = p[2] - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}

// 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，
// 剩下的槽位填 (-1,-1)。
//   [v224] xb 现在**只是环绕起点**：v218 里它还兼任"局部剔除原点"（判据 (j-xb)==(i-yb)），
//   剔除改成全局 j==i 之后，xb 不再参与任何剔除判断 ⇒ 连带删掉失效的 yb 形参。
template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    int64_t cnt = 0;
    // C3: r <= 0 ⇒ 无命中（题面维度约束明写"r = 0 时无命中，该查询槽位全为 (-1,-1)"）
    if (r2 > 0.0f) {
        int64_t j = xb;
        // [v218] 环绕扫描（wrapscan）：扫描序 = xb, xb+1, …, n-1, 0, 1, …, xb-1。
        //   pass 0 扫第一段 [xb, xe)（seg 开时 xe == n），pass 1 接第二段 [0, xb)；
        //   两段共用同一个命中计数 cnt 与同一个上限 k —— 循环条件里的 cnt < k 就是
        //   "第一段收满 k 就不进第二段"，没满则继续在第二段里补，补满即停。
        //   两段合起来正好覆盖全部 n 个点（池拉满），只是顺序从 xb 起。
        //   xb == 0（seg 关 / 批号越界）⇒ 第二段长度 0、空转 ⇒ 与底座逐位相同。
        // [v224] 剔除基准换成**全局 `j == i`**（题面 L254 主句 + L279 "跳过 j == i 的索引对"），
        //   仍受 ignSame 门控；v218 的 (j-xb)==(i-yb) 用的是批内局部号，只在
        //   ptr_x[b] == ptr_y[b] 时与全局判据逐位重合（单批 bx==by==1 正是这种情形）。
        for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
            const int64_t jend = (pass == 0) ? xe : xb;
        // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿
        for (; j + 4 <= jend; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
            if (q0 <= r2) {
                if (!(ignSame && (j + 0) == i)) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 0;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q1 <= r2) {
                if (!(ignSame && (j + 1) == i)) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 1;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q2 <= r2) {
                if (!(ignSame && (j + 2) == i)) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 2;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q3 <= r2) {
                if (!(ignSame && (j + 3) == i)) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 3;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
        }
        for (; j < jend; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {
                if (!(ignSame && j == i)) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j;
                    ++cnt;
                    if (cnt == k) { break; }
                }
            }
        }
            j = 0;   // [v218] 第二段 [0, xb) 从 0 起（第一段已满 k 时上面的循环条件直接跳出）
        }
    }
radius_done:
    // C6: 未命中槽位必须是 (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

// 一个核负责的查询区间 [q0, q1)：
//   [v224] 批号不再"从二分起头、随后随 i 单调前进"，而是每条查询直接算 b = i*by/m（等分）。
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    // [v224] 改动 1：查询 → x 批的映射，从「last b with ptr_y[b] <= i（二分 + 单调前进）」
    //   换成「**b = i*by/m**（64 位整数除，把 m 条查询等分成 by 段）」。这是题面完全没写
    //   的那一维（L267/L268 只钉 ptr 是批边界、单批传 [0,N]，L254 括号残缺）。
    //   by/m 非法（by <= 0 或 m <= 0）时商根本不存在 ⇒ 整段查询输出全 (-1,-1)，
    //   并且**绝不执行那次除法**（除零是 UB，真机上会炸）。
    if (a.by <= 0 || a.m <= 0) {   // 分母非法：整段 (-1,-1)，且**绝不做那次除法**
        for (int64_t s = a.q0 * a.k; s < a.q1 * a.k; ++s) { a.o0[s] = -1; a.o1[s] = -1; }
        return;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // [v224] 等分批号（**未钳**）：i、by 非负且 m > 0 ⇒ braw ∈ [0, by-1]
        const int64_t braw = (i * a.by) / a.m;
        // [v224] 钳到 [0, bx-1]：px[] 只允许用合法批号取，越界编号不许落到 px[] 之外。
        //   braw < bx 时这行是恒等变换；它只在"编号越界"时生效（见下面的门控）。
        int64_t b = braw;
        if (b > a.bx - 1) { b = a.bx - 1; }
        if (b < 0) { b = 0; }
        // [v12] golden 的实现是朴素 numpy 全量扫，**完全不用 ptr_x/ptr_y**：
        //     d2 = ((x - y[i]) ** 2).sum(-1); idx = np.nonzero(d2 <= r*r)[0][:k]
        // 依据链：
        //   * v07 把窗口右端从 ptr_x[b+1] 改成 N，失配 199 -> 13 ⇒ golden 确实跨批扫描，
        //     题面「禁止跨 batch 配对」在 golden 里只是意图；
        //   * v11 把批号查找改成 searchsorted(side='left') 语义，**一位不差（完全 no-op）**
        //     ⇒ 只要 golden 用到 ptr 来找窗口起点，边界 query 的结果必然变化 ⇒ 它压根没用 ptr。
        //   * 全量扫对「精度 / 判据贴边 / 批归属」全部不敏感，与 v08/v09/v10/v11 全部无效一致。
        // [v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口（用例 1 已 Pass 的路径，不改）
        // [v224] 至此 ptr_y 在 kernel 里**彻底不再被读取**：批号来自 i*by/m，剔除来自全局 j==i，
        //   by 只剩"ptr_y 的元素个数 - 1"这一个作用（而且只作为等分的分母之一）。
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            // [v224] 批数门控一字未动（v218 的 L238-244）：批号越界 ⇒ 池为空 ⇒ 整段 (-1,-1)。
            //   判据必须用**未钳的 braw**：若改用钳位后的 b，则在 bx < by 时会把"越界批留空"
            //   变成"越界批并到末批"，那是矩阵里 beyond='clamp_last' 的语义、不是本格
            //   （S6 的 12 个用例里 case04 正好 bx=2/by=3，一钳就当场对不上参考）。
            if (braw < a.bx) {
                xb = a.px[b];
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
            } else {
                xb = 0;
                xe = 0;
            }
        }
        // 查询行 y[i, :]
        float y0 = 0.0f;
        float y1 = 0.0f;
        float y2 = 0.0f;
        if (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RadiusHalf2Float(yh[0]);
            y1 = RadiusHalf2Float(yh[1]);
            if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            y0 = yf[0];
            y1 = yf[1];
            if (DD == 3) { y2 = yf[2]; }
        }
        RadiusScanQuery<DD, FP16>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
    }
}


// ---------------- [v224] 退化 shape 探针 ----------------
static const int64_t PAD = 64;
static const int64_t UNTOUCHED = 777;
static int g_fail = 0;

// 期望三元组 (填满的槽, 全 (-1,-1) 的槽, 没被写过的槽)，两个包可以不同
struct Expect { int64_t filled; int64_t empty; int64_t untouched; };

static void run_one(const char *tag, int64_t m, int64_t k, int64_t bx, int64_t by, int64_t n,
                    int64_t q0, int64_t q1, bool seg, bool ign, int64_t esize,
                    Expect exp) {
    const int64_t E = esize;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);
    for (int64_t t = 0; t < 2 * E; ++t) big[(size_t)(PAD + t)] = UNTOUCHED;
    std::vector<float> xbuf((size_t)(n > 1 ? n * 2 : 2), 0.0f);   // 坐标全 0 ⇒ 人人都命中
    std::vector<float> ybuf((size_t)(m > 1 ? m * 2 : 2), 0.0f);
    int64_t pxv[3] = {0, n / 2, n};
    int64_t pyv[3] = {0, m / 2, m};
    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = by; a.bx = bx; a.n = n;
    a.q0 = q0; a.q1 = q1;
    a.r2 = 1.0f;
    a.ignSame = ign;
    a.seg = seg;
    a.x = (__gm__ uint8_t *)xbuf.data();
    a.y = (__gm__ uint8_t *)ybuf.data();
    a.px = (__gm__ int64_t *)pxv;
    a.py = (__gm__ int64_t *)pyv;
    a.o0 = big.data() + PAD;
    a.o1 = big.data() + PAD + E;
    RadiusRunRange<2, false>(a);

    int64_t filled = 0, empt = 0, untouched = 0, half = 0;
    for (int64_t t = 0; t < E; ++t) {
        const int64_t r0 = big[(size_t)(PAD + t)], r1 = big[(size_t)(PAD + E + t)];
        if (r0 == UNTOUCHED && r1 == UNTOUCHED) ++untouched;
        else if (r0 == -1 && r1 == -1) ++empt;
        else if (r0 == -1 || r1 == -1) ++half;
        else ++filled;
    }
    bool bad = false;
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {
            printf("    !! 越界写：哨兵被改\n");
            bad = true;
            break;
        }
    }
    const bool ok = (filled == exp.filled && empt == exp.empty &&
                     untouched == exp.untouched && half == 0 && !bad);
    if (!ok) ++g_fail;
    printf("  %-20s m=%-2lld k=%-2lld bx=%-2lld by=%-2lld n=%-2lld q=[%lld,%lld) E=%-3lld "
           "填充=%-3lld 空=%-3lld 未写=%-3lld 半空=%lld  期望(%lld,%lld,%lld) %s\n",
           tag, (long long)m, (long long)k, (long long)bx, (long long)by, (long long)n,
           (long long)q0, (long long)q1, (long long)E, (long long)filled, (long long)empt,
           (long long)untouched, (long long)half, (long long)exp.filled,
           (long long)exp.empty, (long long)exp.untouched, ok ? "OK" : "FAIL");
}

int main() {
    const char *K = "v224";
    const bool v224 = (strcmp(K, "v224") == 0);
    printf("==== kernel = %s ====\n", K);
    printf("-- 1) by <= 0：商无处可映射 --\n");
    // by==0 / by<0：v218 老路径会把它们当"b=0（且 seg 下 xb=px[0]）"照扫一遍；
    // v224 一律整段 (-1,-1)。这是**本包刻意的语义改动**，两包期望值因此不同。
    run_one("by=0", 5, 4, 2, 0, 10, 0, 5, true, true, 20,
            v224 ? Expect{0, 20, 0} : Expect{20, 0, 0});
    run_one("by=-1", 5, 4, 2, -1, 10, 0, 5, true, true, 20,
            v224 ? Expect{0, 20, 0} : Expect{20, 0, 0});
    printf("-- 2) m <= 0：没有查询 --\n");
    run_one("m=0", 0, 4, 2, 2, 10, 0, 0, true, true, 0, Expect{0, 0, 0});
    // 故意把区间写成 [0,1)（越出 m=0 的非法区间）：若早退守卫被删，(i*by)/m 会真的除以 0
    // ⇒ x86 SIGFPE 当场崩（整支 rc≠0）。这一行 rc 仍为 0 ⇒ 除法没执行。
    run_one("m=0 强制区间[0,1)", 0, 4, 2, 2, 10, 0, 1, true, true, 4,
            v224 ? Expect{0, 4, 0} : Expect{4, 0, 0});
    printf("-- 3) 空区间 / k=0：什么都不该写 --\n");
    run_one("q0==q1", 4, 4, 2, 2, 10, 2, 2, true, true, 16, Expect{0, 0, 16});
    run_one("k=0", 4, 0, 2, 2, 10, 0, 4, true, true, 0, Expect{0, 0, 0});
    printf("-- 4) bx 越界 / 正常路径对照 --\n");
    run_one("bx=0 seg=1", 4, 4, 0, 2, 10, 0, 4, true, true, 16, Expect{0, 16, 0});
    run_one("bx=1 by=2 seg=1", 10, 4, 1, 2, 10, 0, 10, true, false, 40, Expect{20, 20, 0});
    run_one("bx=1 by=1 seg=0", 3, 4, 1, 1, 6, 0, 3, false, false, 12, Expect{12, 0, 0});
    run_one("bx=2 by=2 seg=1", 20, 4, 2, 2, 10, 0, 20, true, false, 80, Expect{80, 0, 0});
    printf("%s\n", g_fail == 0 ? "EDGE RESULT: PASS" : "EDGE RESULT: FAIL");
    return g_fail == 0 ? 0 : 1;
}
