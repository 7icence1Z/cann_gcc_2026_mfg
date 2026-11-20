// =====================================================================
// [norecheck] AscendC 向量 API 桩 —— **本目录私有副本**，只用于 v336 的本地语义对拍。
//
// 来源：build/research/hypmatrix/shim/ascendc_sim.h（md5 见下方命令行打印；逐行照抄）
//   相对来源的**唯一改动**（每处都有注释标 [nrc]）：
//     [nrc] ① 新增 `WholeReduceSum`（本包第 139/140 炮的路径里没有这个 API）：
//            两个 mask 形态（标量计数 / 位型数组）× 一个**独立**的落点假设 H5。
//     [nrc] ② `HypCfg` 加一位 `h5`；`WholeReduceSum` 的落点步长 = {0:1, 1:2, 2:8} 槽。
//     [nrc] ③ 按 API 分类的调用计数器 + Sum 结果的直方图 + UB 最高触达字节（量 UB 预算）。
//            只加计数，不改语义。
//     [nrc] ④ `LocalTensor` 构造时更新 `g_ub_max`（整文件编译时就能量出本包的 UB 足迹）。
//
// ⚠️ 桩只保证"算法逻辑对不对"，**不保证真机 API 名字/语义一定对**。
//    桩里出现而文档未核实的调用，禁止进入待提交包。
//
// 编译期假设（nrc.py 会为每种组合编一份二进制）：
//   H1  mask 语义：0 = 标量是"元素个数"(COUNT，pinv_stable.h:54/1130 的形态)
//                 1 = 标量是"车道位掩码"(BIT)
//   H2  位型数组 mask 的取字：0 = LOW64 / 1 = HIGH64 / 2 = PERREP
//   H3  WholeReduceMax 落点：0 = 每 repeat 2 槽（值 + 索引，pinv_stable.h:1146）
//                           1 = 每 repeat 8 槽（dstRepStride 以 32 B 块计）
//   H4  Gather 域：0 = BYTE / 1 = ELEMENT
//   H5  WholeReduceSum 落点：0 = 每 repeat 1 槽 / 1 = 2 槽 / 2 = 8 槽（pinv_refinement.h:7 是 8）
// =====================================================================
#ifndef NRC_ASCENDC_SIM_H
#define NRC_ASCENDC_SIM_H

#include <cstdint>
#include <cstring>

struct HypCfg { int h1, h2, h3, h4, h5, h6; };
#ifndef NRC_H1
#define NRC_H1 0
#endif
#ifndef NRC_H2
#define NRC_H2 0
#endif
#ifndef NRC_H3
#define NRC_H3 0
#endif
#ifndef NRC_H4
#define NRC_H4 0
#endif
#ifndef NRC_H5
#define NRC_H5 2
#endif
#ifndef NRC_H6
#define NRC_H6 0
#endif
static HypCfg g_hyp {NRC_H1, NRC_H2, NRC_H3, NRC_H4, NRC_H5, NRC_H6};

struct HypStats {
    long long wrmax_calls = 0;
    long long wrmax_sel0 = 0;
    long long gather_calls = 0;
    long long gather_elem_oob = 0;
};
static HypStats g_hstats;

// [nrc] ③ 结构性计数器（只在本地桩里有，真机上不存在）
static long long g_n_bar = 0;      // PipeBarrier 次数
static long long g_n_dc = 0;       // DataCopy GM->UB 元素数
static long long g_n_dcc = 0;      // DataCopy GM->UB 调用次数
static long long g_n_get = 0;      // 标量 GetValue（读 UB）次数
static long long g_n_set = 0;      // 标量 SetValue（写 UB）次数
static long long g_n_vec = 0;      // 逐元素向量指令**调用**次数（不含 Gather / 规约）
static long long g_n_gath = 0;     // Gather 调用次数
static long long g_n_sf = 0;       // SetFlag 次数
static long long g_n_wait = 0;     // WaitFlag 次数
static long long g_n_sum = 0;      // WholeReduceSum 调用次数
static long long g_n_max = 0;      // WholeReduceMax 调用次数
static long long g_n_sum_rep = 0;  // WholeReduceSum 的 repeat 总数
static long long g_n_max_rep = 0;  // WholeReduceMax 的 repeat 总数
static long long g_n_sumB = 0;     // 指针 mask 形态的 WholeReduceSum（form B）调用数
static long long g_n_maxB = 0;     // 指针 mask 形态的 WholeReduceMax（form B）调用数
static long long g_ub_max = 0;     // UB 最高触达字节（构造 LocalTensor 时累计）
// Sum 结果直方图（按 repeat 记）：h[0] = cnt==0、h[1] = cnt==1、h[2] = cnt>=2
static long long g_sum_h[3] = {0, 0, 0};
// Max 结果为正的 repeat 数（v328 的 OR 门用它统计"开门的 64 点块"）
static long long g_max_pos[2] = {0, 0};

static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));

namespace AscendC {

constexpr int32_t PIPE_V = 0;
constexpr int32_t PIPE_ALL = 1;
constexpr int32_t PIPE_S = 2;
template <int32_t P> inline void PipeBarrier() { ++g_n_bar; }

enum class TPosition { VECCALC = 0, VECIN = 1, VECOUT = 2 };
enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, S_V = 5,
                       MTE2_MTE3 = 6, S_MTE3 = 7 };
template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; }
template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; }

// [nrc] fp16 臂需要的最小集合（half / RoundMode / Cast）——与 fp16gate 那份桩同一形态。
//   本包的**新臂只处理 fp32**，但同一份 TU 里还编译着 v328 的 fp16 臂（RadiusVecGateScanHalf），
//   不补这三个名字就整份 TU 编译不过 ⇒ 补的是"能让旧臂照常编译"的最小面。
struct half {
    uint16_t bits;
};
enum class RoundMode { CAST_NONE = 0, CAST_RINT = 1, CAST_FLOOR = 2, CAST_CEIL = 3, CAST_ROUND = 4 };

// half 位型 -> float（IEEE 标准解码；正规数逐位精确，次正规/零/∞/NaN 也按标准处理）
inline float ShimHalfToFloat(uint16_t h) {
    const uint32_t s = (uint32_t)(h & 0x8000u) << 16;
    const uint32_t e = (uint32_t)(h >> 10) & 0x1Fu;
    const uint32_t m = (uint32_t)(h & 0x3FFu);
    uint32_t u;
    if (e == 0u) {
        if (m == 0u) {
            u = s;
        } else {
            int shift = 0;
            uint32_t mm = m;
            while ((mm & 0x400u) == 0u) { mm <<= 1; ++shift; }
            mm &= 0x3FFu;
            u = s | ((uint32_t)(127 - 15 - shift + 1) << 23) | (mm << 13);
        }
    } else if (e == 31u) {
        u = s | 0x7F800000u | (m << 13);
    } else {
        u = s | ((e - 15u + 127u) << 23) | (m << 13);
    }
    float f;
    std::memcpy(&f, &u, 4u);
    return f;
}

inline uint16_t ShimFloatToHalf(float f) {
    uint32_t u;
    std::memcpy(&u, &f, 4u);
    const uint32_t s = (u >> 16) & 0x8000u;
    int32_t e = (int32_t)((u >> 23) & 0xFFu) - 127 + 15;
    uint32_t m = u & 0x7FFFFFu;
    if (e <= 0) { return (uint16_t)s; }
    if (e >= 31) { return (uint16_t)(s | 0x7C00u); }
    uint32_t hm = m >> 13;
    const uint32_t rem = m & 0x1FFFu;
    if (rem > 0x1000u || (rem == 0x1000u && (hm & 1u))) { ++hm; }
    if (hm == 0x400u) { hm = 0u; ++e; if (e >= 31) { return (uint16_t)(s | 0x7C00u); } }
    return (uint16_t)(s | ((uint32_t)e << 10) | hm);
}


inline int32_t GetBlockNum() { return 1; }
inline int32_t GetBlockIdx() { return 0; }

template <typename T>
struct LocalTensor {
    T *p;
    uint32_t len;
    LocalTensor() : p(nullptr), len(0) {}
    LocalTensor(TPosition, uint32_t addr, uint32_t tileSize)
        : p(reinterpret_cast<T *>(::g_vec_ub + addr)), len(tileSize) {
        // [nrc] ④ 量 UB 足迹（32 B 对齐的静态分配，越界就是越界）
        const unsigned long long hi =
            (unsigned long long)addr + (unsigned long long)tileSize * sizeof(T);
        if ((long long)hi > ::g_ub_max) { ::g_ub_max = (long long)hi; }
    }
    LocalTensor operator[](uint32_t pos) const {
        LocalTensor r;
        r.p = p + pos;
        r.len = (len > pos ? len - pos : 0);
        return r;
    }
    T GetValue(uint32_t i) const { ++::g_n_get; return p[i]; }
    void SetValue(uint32_t i, T v) { ++::g_n_set; p[i] = v; }
};

template <typename T>
struct GlobalTensor {
    T *p;
    GlobalTensor() : p(nullptr) {}
    void SetGlobalBuffer(T *ptr) { p = ptr; }
    void SetGlobalBuffer(T *ptr, uint32_t) { p = ptr; }
    GlobalTensor operator[](uint32_t off) const { GlobalTensor r; r.p = p + off; return r; }
};

// ---- 搬运 ----
template <typename T>
inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {
    ++::g_n_dcc;
    ::g_n_dc += (long long)count;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void DataCopy(LocalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void DataCopy(GlobalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) {
    ++::g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = v;
}

// ---- 逐元素 ----
template <typename T>
inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    ++::g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] + s;
}
template <typename T>
inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    ++::g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] * s;
}
template <typename T>
inline void Maxs(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    ++::g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] > s ? src.p[i] : s;
}
template <typename T>
inline void Mins(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    ++::g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] < s ? src.p[i] : s;
}
template <typename T>
inline void Add(LocalTensor<T> dst, const LocalTensor<T> &s0, const LocalTensor<T> &s1, uint32_t count) {
    ++::g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = s0.p[i] + s1.p[i];
}
template <typename T>
inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &s0, const LocalTensor<T> &s1, uint32_t count) {
    ++::g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = s0.p[i] * s1.p[i];
}
template <typename T>
inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &s0, const LocalTensor<T> &s1, uint32_t count) {
    ++::g_n_vec;
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = s0.p[i] - s1.p[i];
}

// ---- 类型转换（fp16 臂用）----
inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode, uint32_t count) {
    ++::g_n_vec;
    for (uint32_t i = 0; i < count; ++i) { dst.p[i] = ShimHalfToFloat(src.p[i].bits); }
}
inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode, uint32_t count) {
    ++::g_n_vec;
    for (uint32_t i = 0; i < count; ++i) { dst.p[i].bits = ShimFloatToHalf(src.p[i]); }
}

// ---- Gather（H4 参数化：BYTE / ELEMENT 两种基址域）----
template <typename T>
inline void Gather(LocalTensor<T> dst, const LocalTensor<T> &src,
                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {
    ++::g_hstats.gather_calls;
    ++::g_n_gath;
    const unsigned char *base_all = ::g_vec_ub;
    const unsigned char *src_byte = reinterpret_cast<const unsigned char *>(src.p);
    for (uint32_t i = 0; i < count; ++i) {
        // 偏移表由**向量**侧读（真机上是 Gather 的地址寄存器流），不计入 g_n_get：
        //   g_n_get 的口径只算"核函数里显式写的标量 UB 读"（GetValue），否则 Gather 会把
        //   每点的偏移读混进来（实测把 get 抬了约 10 倍，账就废了）。
        const uint32_t off = srcOffset.p[i];
        int64_t byte;
        if (::g_hyp.h4 == 0) {
            byte = (int64_t)srcBaseAddr + (int64_t)off;
        } else {
            byte = ((int64_t)srcBaseAddr + (int64_t)off) * (int64_t)sizeof(T);
        }
        const int64_t pos = (int64_t)(src_byte - base_all) + byte;
        if (pos >= 0 && pos + (int64_t)sizeof(T) <= (int64_t)sizeof(::g_vec_ub)) {
            std::memcpy(&dst.p[i], base_all + pos, sizeof(T));
        } else {
            ++::g_hstats.gather_elem_oob;
            dst.p[i] = (T)0;
        }
    }
    // [真机规则 ⑧：向量写按 32 B(8 个 float) 落盘、**不按 calCount 截断**]
    //   ⇒ 模拟"count 不是 8 的倍数时，尾部 [count, ceil8(count)) 也被写"。
    //   偏移表项是齐的（ix 按 NB 建表）⇒ 越写出来的就是 src 里紧接着的真实数据，
    //   与真机"把下一块的点泄漏进本块"同形。v340 的尾部投毒就是为了把它盖回 GRID_FAR。
    const uint32_t cnt8 = (count + 7u) & ~7u;
    for (uint32_t i = count; i < cnt8; ++i) {
        const uint32_t off = srcOffset.p[i];
        int64_t byte;
        if (::g_hyp.h4 == 0) {
            byte = (int64_t)srcBaseAddr + (int64_t)off;
        } else {
            byte = ((int64_t)srcBaseAddr + (int64_t)off) * (int64_t)sizeof(T);
        }
        const int64_t pos = (int64_t)(src_byte - base_all) + byte;
        if (pos >= 0 && pos + (int64_t)sizeof(T) <= (int64_t)sizeof(::g_vec_ub)) {
            std::memcpy(&dst.p[i], base_all + pos, sizeof(T));
        }
    }
}

// ---- 规约公共核（Max，带索引槽）----
// sel[e] = 1 表示第 e 个元素被 mask 选中（e < 64）。
// 落点：slot = r * dstRepStride * (H3 ? 8 : 2)；值在 slot，索引（uint32 位型）在 slot+1。
template <typename T>
inline void HypReduceImpl(LocalTensor<T> &dst, const LocalTensor<T> &src, int32_t repeatTimes,
                          int32_t dstRepStride, int32_t srcBlkStride, int32_t srcRepStride,
                          const uint8_t *sel, bool with_idx) {
    (void)srcBlkStride;
    ++::g_hstats.wrmax_calls;
    const int32_t per = srcRepStride * 8;
    const int32_t mul = (::g_hyp.h3 == 0) ? 2 : 8;
    for (int32_t r = 0; r < repeatTimes; ++r) {
        uint8_t s64[64];
        if (sel == nullptr) { for (int e = 0; e < 64; ++e) s64[e] = 0; }
        else { for (int e = 0; e < 64; ++e) s64[e] = sel[e]; }
        int any = 0;
        for (int e = 0; e < 64; ++e) any += s64[e];
        if (!any) ++::g_hstats.wrmax_sel0;
        const int32_t off = r * per;
        T mx = (T)(-3.4028234663852886e38f);
        uint32_t mi = 0u;
        for (int e = 0; e < 64; ++e) {
            if (!s64[e]) continue;
            const T v = src.p[off + e];
            if (v > mx) { mx = v; mi = (uint32_t)e; }
        }
        const uint32_t slot = (uint32_t)r * (uint32_t)dstRepStride * (uint32_t)mul;
        dst.p[slot] = mx;
        if (with_idx) {
            if (sizeof(T) == 4u) {
                std::memcpy(&dst.p[slot + 1u], &mi, 4u);
            } else {
                dst.p[slot + 1u] = (T)mi;
            }
        }
        // [nrc] "开门的 64 点块"计数（探针那段 repeatTimes=3，主循环 nblk>=4 ⇒ 可区分）
        if (repeatTimes >= 4 && mx > (T)0) { ++::g_max_pos[0]; }
    }
}

// H1：标量 mask
template <typename T>
inline void WholeReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, uint64_t mask,
                           int32_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride,
                           int32_t srcRepStride) {
    ++::g_n_max;
    ::g_n_max_rep += repeatTimes;
    uint8_t sel[64];
    if (::g_hyp.h1 == 0) {                       // COUNT：前 mask 个
        uint64_t cnt = mask > 64u ? 64u : mask;
        for (int e = 0; e < 64; ++e) sel[e] = (e < (int)cnt) ? 1 : 0;
    } else {                                     // BIT：第 e 位选第 e 个
        for (int e = 0; e < 64; ++e) sel[e] = (uint8_t)((mask >> e) & 1ull);
    }
    HypReduceImpl<T>(dst, src, repeatTimes, dstRepStride, srcBlkStride, srcRepStride, sel, true);
}

// H2：指针 mask（本包传 {~0ull, 0ull}）
template <typename T>
inline void WholeReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, const uint64_t *mask,
                           int32_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride,
                           int32_t srcRepStride) {
    ++::g_n_max;
    ::g_n_max_rep += repeatTimes;
    ++::g_n_maxB;   // [nrc] 只计数，不改语义（见 driver 的 FPT 行）
    ++::g_hstats.wrmax_calls;
    const int32_t per = srcRepStride * 8;
    const int32_t mul = (::g_hyp.h3 == 0) ? 2 : 8;
    for (int32_t r = 0; r < repeatTimes; ++r) {
        uint64_t w0 = 0ull, w1 = 0ull;
        if (::g_hyp.h2 == 0) {                    // LOW64：mask[0] = 元素 0..63
            w0 = mask[0];
            w1 = mask[1];
        } else if (::g_hyp.h2 == 1) {             // HIGH64：mask[0] = 元素 64..127
            w0 = mask[1];
            w1 = mask[0];
        } else {                                  // PERREP：repeat r 用 mask[r]
            if (r == 0) { w0 = mask[0]; w1 = mask[1]; }
            else if (r == 1) { w0 = mask[1]; w1 = 0ull; }
            else { w0 = 0ull; w1 = 0ull; }
        }
        (void)w1;
        int any = 0;
        for (int e = 0; e < 64; ++e) any += (int)((w0 >> e) & 1ull);
        if (!any) ++::g_hstats.wrmax_sel0;
        const int32_t off = r * per;
        T mx = (T)(-3.4028234663852886e38f);
        uint32_t mi = 0u;
        for (int e = 0; e < 64; ++e) {
            if (!((w0 >> e) & 1ull)) continue;
            const T v = src.p[off + e];
            if (v > mx) { mx = v; mi = (uint32_t)e; }
        }
        const uint32_t slot = (uint32_t)r * (uint32_t)dstRepStride * (uint32_t)mul;
        dst.p[slot] = mx;
        if (sizeof(T) == 4u) {
            std::memcpy(&dst.p[slot + 1u], &mi, 4u);
        } else {
            dst.p[slot + 1u] = (T)mi;
        }
        if (repeatTimes >= 4 && mx > (T)0) { ++::g_max_pos[1]; }
    }
}

// ---- [nrc] ① WholeReduceSum：一个 repeat 内求和，每 repeat 落一个值（**不写索引槽**）----
//   落点步长由 H5 决定：0 = 1 槽（dense）、1 = 2 槽、2 = 8 槽（dstRepStride 以 32 B 块计）。
//   一手先例：pinv_stable.h:54 `WholeReduceSum(red,prod,r8,1,1,1,8)`（计数 mask）、
//   pinv_refinement.h:7 `WholeReduceSum(parts[chunk*8],square[chunk*64],64,owned,1,1,r8/8)`（落点按 8 槽前进）。
inline int32_t HypSumMul() {
    return (::g_hyp.h5 == 0) ? 1 : ((::g_hyp.h5 == 1) ? 2 : 8);
}

template <typename T>
inline void HypSumImpl(LocalTensor<T> &dst, const LocalTensor<T> &src, int32_t repeatTimes,
                       int32_t dstRepStride, int32_t srcBlkStride, int32_t srcRepStride,
                       const uint8_t *sel) {
    (void)srcBlkStride;
    const int32_t per = srcRepStride * 8;
    const int32_t mul = HypSumMul();
    for (int32_t r = 0; r < repeatTimes; ++r) {
        T acc = (T)0;
        for (int e = 0; e < 64; ++e) {
            if (sel != nullptr && !sel[e]) continue;
            acc = (T)(acc + src.p[r * per + e]);
        }
        const uint32_t slot = (uint32_t)r * (uint32_t)dstRepStride * (uint32_t)mul;
        dst.p[slot] = acc;
        if (sizeof(T) == 4u && repeatTimes >= 4) {   // 探针那一发（repeatTimes=3）不计入直方图
            const int64_t iv = (int64_t)acc;
            if (iv == 0) { ++::g_sum_h[0]; }
            else if (iv == 1) { ++::g_sum_h[1]; }
            else { ++::g_sum_h[2]; }
        }
    }
}

// H1：标量 mask
template <typename T>
inline void WholeReduceSum(LocalTensor<T> dst, const LocalTensor<T> &src, uint64_t mask,
                           int32_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride,
                           int32_t srcRepStride) {
    ++::g_n_sum;
    ::g_n_sum_rep += repeatTimes;
    uint8_t sel[64];
    if (::g_hyp.h1 == 0) {                       // COUNT
        uint64_t cnt = mask > 64u ? 64u : mask;
        for (int e = 0; e < 64; ++e) sel[e] = (e < (int)cnt) ? 1 : 0;
    } else {                                     // BIT
        for (int e = 0; e < 64; ++e) sel[e] = (uint8_t)((mask >> e) & 1ull);
    }
    HypSumImpl<T>(dst, src, repeatTimes, dstRepStride, srcBlkStride, srcRepStride, sel);
}

// H2：指针 mask
template <typename T>
inline void WholeReduceSum(LocalTensor<T> dst, const LocalTensor<T> &src, const uint64_t *mask,
                           int32_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride,
                           int32_t srcRepStride) {
    ++::g_n_sum;
    ::g_n_sum_rep += repeatTimes;
    ++::g_n_sumB;   // [nrc] 指针 mask 形态（form B）的实际调用数
    uint64_t w0 = 0ull;
    if (::g_hyp.h2 == 0) { w0 = mask[0]; }
    else if (::g_hyp.h2 == 1) { w0 = mask[1]; }
    else { w0 = mask[0]; }
    uint8_t sel[64];
    for (int e = 0; e < 64; ++e) sel[e] = (uint8_t)((w0 >> e) & 1ull);
    HypSumImpl<T>(dst, src, repeatTimes, dstRepStride, srcBlkStride, srcRepStride, sel);
}

// =====================================================================================
// [v336-gmask] 官方一手模板（radius-official L141-169）用到的四个接口的模拟：
//   CompareScalar / GatherMask / CreateVecIndex / strided DataCopyPad（DataCopyExtParams）
// 口径一律"照官方分工"：CompareScalar 的 calCount = 64 元素对齐后的长度（尾巴照算），
//   GatherMask 的第 5 参 = **精确**元素数（只消费前这么多位），第 7 参是输出 selectCnt。
// 位序：h6 == 0 ⇒ LSB-first（bit 0 ↔ 元素 0，本仓一手对应的约定）；
//       h6 == 1 ⇒ 反向（bit 0 ↔ 本 64 组里的第 63 个）——只用来做负对照，验证"探针测到反序会改用
//       另一种清位口径、或整臂退回 v328"。真机上两种都能被进臂探针识别（见 radius.cpp [v336-gmask-probe]）。
// =====================================================================================
int64_t g_n_cmp = 0;      // CompareScalar 调用次数（按 (query,chunk) 计）
int64_t g_n_gmask = 0;    // GatherMask 调用次数
int64_t g_n_sel = 0;      // GatherMask 实际压缩出的下标总数（= Σ selectCnt）
int64_t g_n_rmw = 0;      // 标量改掩码位的次数（ignore_same_index 清位）
int64_t g_n_cvi = 0;      // CreateVecIndex 调用次数
int64_t g_n_dcp = 0;      // DataCopyPad 调用次数

enum class CMPMODE { LT = 0, LE = 1, GT = 2, GE = 3, EQ = 4, NE = 5 };

struct DataCopyExtParams {
    uint16_t blockCount;
    uint32_t blockLen;     // 字节
    uint32_t srcStride;    // 字节（= 相邻块之间的**间隙**，不含 blockLen）
    uint32_t dstStride;    // 32 B 块（UB 侧）
    uint32_t rsv;
};

template <typename T>
struct DataCopyPadExtParams {
    bool     isPad;
    uint8_t  leftPadding;
    uint8_t  rightPadding;
    T        paddingValue;
};

struct GatherMaskParams {
    uint8_t  src0BlockStride;
    uint8_t  repeatTimes;
    uint16_t src0RepeatStride;
    uint8_t  src1RepeatStride;
};

// GM→UB，带 stride 的 pad 搬运（官方 radius-official L124-127 的形态）
template <typename T>
inline void DataCopyPad(LocalTensor<T> dst, const GlobalTensor<T> &src,
                        const DataCopyExtParams &cp, const DataCopyPadExtParams<T> &pad) {
    ++g_n_dcp;
    const uint32_t esz = (uint32_t)sizeof(T);
    const uint32_t blkElems = cp.blockLen / esz;
    for (uint32_t b = 0; b < (uint32_t)cp.blockCount; ++b) {
        const T *sp = reinterpret_cast<const T *>(reinterpret_cast<const char *>(src.p)
                                                 + (int64_t)b * (int64_t)(cp.blockLen + cp.srcStride));
        T *dp = reinterpret_cast<T *>(reinterpret_cast<char *>(dst.p)
                                     + (int64_t)b * (int64_t)(cp.blockLen + cp.dstStride * 32u));
        for (uint32_t e = 0; e < blkElems; ++e) { dp[e] = sp[e]; }
        (void)pad;
    }
}

// UB→GM，3 参（celu.h:122 / radius-official L165）
template <typename T>
inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src,
                        const DataCopyExtParams &cp) {
    ++g_n_dcp;
    const uint32_t esz = (uint32_t)sizeof(T);
    const uint32_t blkElems = cp.blockLen / esz;
    for (uint32_t b = 0; b < (uint32_t)cp.blockCount; ++b) {
        T *dp = reinterpret_cast<T *>(reinterpret_cast<char *>(dst.p)
                                     + (int64_t)b * (int64_t)(cp.blockLen + cp.dstStride));
        const T *sp = reinterpret_cast<const T *>(reinterpret_cast<const char *>(src.p)
                                                 + (int64_t)b * (int64_t)(cp.blockLen + cp.srcStride * 32u));
        for (uint32_t e = 0; e < blkElems; ++e) { dp[e] = sp[e]; }
    }
}

// 稠密 ud index：dst[e] = first + e
template <typename T>
inline void CreateVecIndex(LocalTensor<T> dst, T first, uint32_t count) {
    ++g_n_cvi;
    for (uint32_t e = 0; e < count; ++e) { dst.p[e] = (T)(first + (T)e); }
}

// 逐元素比较 → 位压缩掩码（1 bit/元素）。dst 是 uint8 张量，按位写。
template <typename T>
inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<T> &src, T scalar,
                          CMPMODE mode, uint32_t calCount) {
    ++g_n_cmp;
    const uint32_t bytes = (calCount + 7u) / 8u;
    for (uint32_t i = 0; i < bytes; ++i) { dst.p[i] = 0u; }
    for (uint32_t e = 0; e < calCount; ++e) {
        bool hit = false;
        const T v = src.p[e];
        switch (mode) {
            case CMPMODE::LT: hit = (v <  scalar); break;
            case CMPMODE::LE: hit = (v <= scalar); break;
            case CMPMODE::GT: hit = (v >  scalar); break;
            case CMPMODE::GE: hit = (v >= scalar); break;
            case CMPMODE::EQ: hit = (v == scalar); break;
            default:          hit = (v != scalar); break;
        }
        if (hit) {
            // 按 32 位字写（与 GatherMask 的读法同构）：
            //   h6=0 LSB-first / h6=1 字内反向 / h6=2 打乱（**负对照**：与读法不一致 ⇒ 必须被探针拒识）
            uint32_t bit;
            if (::g_hyp.h6 == 0)      { bit = (e & 31u); }
            else if (::g_hyp.h6 == 1) { bit = (31u - (e & 31u)); }
            else                      { bit = ((e * 7u) & 31u); }
            uint32_t *wp = reinterpret_cast<uint32_t *>(dst.p);
            wp[e >> 5] = wp[e >> 5] | (1u << bit);
        }
    }
}

// 压缩：把"掩码选中"的元素按下标升序压紧。dst 与 src 可以是同一块内存（官方 L157 就是 in-place）。
template <typename T>
inline void GatherMask(LocalTensor<T> dst, const LocalTensor<T> &src,
                       const LocalTensor<uint32_t> &mask, bool srcMode, uint32_t maskCount,
                       GatherMaskParams, uint64_t &selectCnt) {
    (void)srcMode;
    ++g_n_gmask;
    uint64_t n = 0;
    for (uint32_t e = 0; e < maskCount; ++e) {
        const uint32_t w = mask.p[e >> 5];
        const uint32_t bit = (::g_hyp.h6 == 0) ? (e & 31u) : (31u - (e & 31u));
        if (((w >> bit) & 1u) != 0u) { dst.p[n] = src.p[e]; ++n; }
    }
    g_n_sel += (int64_t)n;
    selectCnt = n;
}

}  // namespace AscendC

#endif  // NRC_ASCENDC_SIM_H
