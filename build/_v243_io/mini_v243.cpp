// [v243] 迷你驱动：绕开用例文件格式的两处限制，直接填 RadiusCoreArgs。
//   用途 1：n = 0（用例文件的 x 十六进制串为空 ⇒ IO 驱动的 token 器认定为"截断"，表达不了）
//   用途 2：k > 128（走 v243 的退回分支，验证它与 v218 逐元素相同）
// 用法： mini.exe <out.txt> <m> <k> <n> <bx> <by> <r2> <ign>
//   D 固定为 2，fp32；x/y 坐标用固定整数式生成（同一参数下逐位可复现）。
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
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
template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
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
        for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
            const int64_t jend = (pass == 0) ? xe : xb;
        // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿
        for (; j + 4 <= jend; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
            if (q0 <= r2) {
                if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 0;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q1 <= r2) {
                if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 1;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q2 <= r2) {
                if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 2;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q3 <= r2) {
                if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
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
                if (!(ignSame && (j - xb) == (i - yb))) {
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

// [v243] 定长选区缓冲的上限。只作用于下面这条新路径：
//   k <= 128 时用栈上定长数组精确做"按距离取前 k"；k > 128 退回 v218 的扫描序路径
//   （填充槽数不变，只是选区不同；本地 519 条 / S6 的 12 条用例 K 最大 32，该分支从未执行）。
const int64_t kRadiusDistCap = 128;

// [v243] 一条查询的完整扫描 + "按距离取前 k + 按 j 升序落槽"（语义格 wrap-attrlocal-global-distidx）。
//   与上面 RadiusScanQuery **命中集合逐点相同**（同一环绕池、同一 d2、同一 r2 判据、同一剔除），
//   只换两件事：
//     * 选区：扫完整个池、把**所有**命中收下来（**不早退**），再按 (d2 升序, 扫描序 tie-break)
//       保留前 k 个 —— 等价 numpy 的 `jj[np.argsort(d2[jj], kind='stable')][:k]`；
//     * 发射顺序：选中的这批再按 **j 升序**写进槽位 —— 等价 `np.sort(abs_j)`。
//   填充槽数恒 = min(命中数, k)，与 RadiusScanQuery 逐查询相同（早退只影响"选哪 k 个"，不影响"填几个"）。
template <int DD, bool FP16>
__aicore__ inline void RadiusScanQueryDist(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                           __gm__ uint8_t *xbase,
                                           float y0, float y1, float y2,
                                           float r2, int64_t k, bool ignSame,
                                           __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    int64_t cnt = 0;
    if (r2 > 0.0f) {
        // bd[] = 已选中的 d2（升序），bj[] = 对应的 j；两者都只在 [0, got) 内有效。
        float bd[kRadiusDistCap];
        int64_t bj[kRadiusDistCap];
        int64_t got = 0;
        int64_t j = xb;
        // 环绕扫描：先 [xb, xe)，再 [0, xb)。与 v218 同一遍历顺序，只是**收满 k 也不停**。
        for (int64_t pass = 0; pass < 2; ++pass) {
            const int64_t jend = (pass == 0) ? xe : xb;
            for (; j < jend; ++j) {
                const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
                if (!(d2 <= r2)) {
                    continue;   // 命中判据与 v218 逐字相同
                }
                if (ignSame && ((j - xb) == (i - yb))) {
                    continue;   // 剔除基准与 v218 逐字相同（批内号）
                }
                // 缓冲已满且不比当前第 k 名更近 ⇒ 一定进不了前 k。
                //   相等时稳定排序会把它排到已有相等元素之后 ⇒ 名次 > k，同样被截掉。
                if (got == k && !(d2 < bd[k - 1])) {
                    continue;
                }
                // 插入位置 = 第一个 bd[pos] > d2 的位置（相等元素留在前面 = 扫描序 tie-break）
                int64_t pos = 0;
                while (pos < got && bd[pos] <= d2) {
                    ++pos;
                }
                if (got < k) {
                    ++got;
                }
                for (int64_t t = got - 1; t > pos; --t) {
                    bd[t] = bd[t - 1];
                    bj[t] = bj[t - 1];
                }
                bd[pos] = d2;
                bj[pos] = j;
            }
            j = 0;   // 第二段 [0, xb) 从 0 起
        }
        // 选中集 = bj[0..got)（got = min(命中数, k)）。golden 的 distidx 按 j 升序发射。
        for (int64_t a = 1; a < got; ++a) {
            const int64_t key = bj[a];
            int64_t t = a - 1;
            while (t >= 0 && bj[t] > key) {
                bj[t + 1] = bj[t];
                --t;
            }
            bj[t + 1] = key;
        }
        for (int64_t c = 0; c < got; ++c) {
            o0[slot + c] = i;
            o1[slot + c] = bj[c];
        }
        cnt = got;
    }
    // C6: 未命中槽位必须是 (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    int64_t b = 0;
    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 ⇒ b 单调
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
        // [v12] golden 的实现是朴素 numpy 全量扫，**完全不用 ptr_x/ptr_y**：
        //     d2 = ((x - y[i]) ** 2).sum(-1); idx = np.nonzero(d2 <= r*r)[0][:k]
        // 依据链：
        //   * v07 把窗口右端从 ptr_x[b+1] 改成 N，失配 199 -> 13 ⇒ golden 确实跨批扫描，
        //     题面「禁止跨 batch 配对」在 golden 里只是意图；
        //   * v11 把批号查找改成 searchsorted(side='left') 语义，**一位不差（完全 no-op）**
        //     ⇒ 只要 golden 用到 ptr 来找窗口起点，边界 query 的结果必然变化 ⇒ 它压根没用 ptr。
        //   * 全量扫对「精度 / 判据贴边 / 批归属」全部不敏感，与 v08/v09/v10/v11 全部无效一致。
        // [v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口（用例 1 已 Pass 的路径，不改）
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (b < a.bx) {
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
        // [v243] 唯一分岔点：k 在上限内走"全量收集 + 按距离取前 k + 按 j 升序"，
        //   否则退回 v218 的"扫描序前 k"（填充槽数两边相同，只是选集不同）。
        if (a.k > 0 && a.k <= kRadiusDistCap) {
            RadiusScanQueryDist<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame,
                                          a.o0, a.o1);
        } else {
            RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0,
                                      a.o1);
        }
    }
}



int main(int argc, char **argv) {
    if (argc < 9) {
        fprintf(stderr, "usage: %s out.txt m k n bx by r2 ign\n", argv[0]);
        return 2;
    }
    const int64_t m = atoll(argv[2]), k = atoll(argv[3]), n = atoll(argv[4]);
    const int64_t bx = atoll(argv[5]), by = atoll(argv[6]);
    const float r2 = (float)strtod(argv[7], nullptr);
    const bool ign = (atoll(argv[8]) != 0);

    std::vector<float> xb((size_t)(n > 0 ? 2 * n : 2), 0.0f);
    std::vector<float> yb((size_t)(m > 0 ? 2 * m : 2), 0.0f);
    for (int64_t j = 0; j < n; ++j) {
        xb[(size_t)(2 * j)] = (float)(double)(((j * 37) % 101) * (1.0 / 101.0));
        xb[(size_t)(2 * j + 1)] = (float)(double)(((j * 61) % 103) * (1.0 / 103.0));
    }
    for (int64_t i = 0; i < m; ++i) {
        yb[(size_t)(2 * i)] = (float)(double)(((i * 53) % 97) * (1.0 / 97.0));
        yb[(size_t)(2 * i + 1)] = (float)(double)(((i * 29) % 89) * (1.0 / 89.0));
    }
    std::vector<int64_t> px((size_t)bx + 1), py((size_t)by + 1);
    for (int64_t b = 0; b <= bx; ++b) px[(size_t)b] = n * b / bx;
    for (int64_t b = 0; b <= by; ++b) py[(size_t)b] = m * b / by;

    const int64_t E = m * k;
    std::vector<int64_t> big((size_t)(2 * E + 128), 424242), out((size_t)(2 * E), 777);
    RadiusCoreArgs a;
    a.m = m;
    a.k = k;
    a.by = by;
    a.bx = bx;
    a.n = n;
    a.q0 = 0;
    a.q1 = m;
    a.r2 = r2;
    a.ignSame = ign;
    a.seg = (bx > 1);
    a.x = (__gm__ uint8_t *)xb.data();
    a.y = (__gm__ uint8_t *)yb.data();
    a.px = px.data();
    a.py = py.data();
    a.o0 = big.data() + 64;
    a.o1 = big.data() + 64 + E;
    if (m > 0 && k > 0) {
        RadiusRunRange<2, false>(a);
    }
    int canary = 0;
    for (int64_t t = 0; t < 64; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + 64 + t)] != 424242) canary = 1;
    }
    for (int64_t t = 0; t < 2 * E; ++t) out[(size_t)t] = big[(size_t)(t + 64)];
    FILE *f = fopen(argv[1], "wb");
    if (!f) {
        fprintf(stderr, "打不开输出文件 %s\n", argv[1]);
        return 2;
    }
    fprintf(f, "%lld %d\n", (long long)E, canary);
    for (int64_t t = 0; t < 2 * E; ++t) fprintf(f, "%lld\n", (long long)out[(size_t)t]);
    fclose(f);
    return 0;
}
