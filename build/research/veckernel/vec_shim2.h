
// =====================================================================
// AscendC 向量 API 桩 —— **vec_shim2**（本地 A/B 模型）
//   来源：build/vec_shim.h 的原样拷贝，**只改一处**：WholeReduceMax 的 dst 跨步。
//   为什么另起一份而不是改原件：refs/radius-research/reproduce_vector_layout.py
//   等既有脚本依赖原件的 `8*r` 行为（它们正是用"两种落点"做对照实验），
//   改原件会把那套历史对照一起毁掉。
// ⚠️ 与原件一样：桩只保证"算法逻辑对不对"，不保证真机 API 名字/语义一定对。
// =====================================================================
namespace AscendC {

constexpr int32_t PIPE_V = 0;
constexpr int32_t PIPE_ALL = 1;
constexpr int32_t PIPE_S = 2;
template <int32_t P> inline void PipeBarrier() {}

// 模拟 192 KB UB（真机 A2 每 AIV 核 192 KB）
static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));

enum class TPosition { VECCALC = 0, VECIN = 1, VECOUT = 2 };
enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, S_V = 5, MTE2_MTE3 = 6,
                       S_MTE3 = 7, V_MTE2b = 8 };
template <HardEvent E> inline void SetFlag(int32_t) {}
template <HardEvent E> inline void WaitFlag(int32_t) {}

template <typename T>
struct LocalTensor {
    T *p;
    uint32_t len;
    LocalTensor() : p(nullptr), len(0) {}
    // 文档 D900:00101 的静态 Tensor 形态：addr = UB 字节偏移（32 B 对齐），tileSize = 元素数
    LocalTensor(TPosition, uint32_t addr, uint32_t tileSize)
        : p(reinterpret_cast<T *>(g_vec_ub + addr)), len(tileSize) {}
    // 真机上 operator[] 返回"子张量视图"，不是元素；桩里保持同样的语义
    LocalTensor operator[](uint32_t pos) const {
        LocalTensor r;
        r.p = p + pos;
        r.len = (len > pos ? len - pos : 0);
        return r;
    }
    T GetValue(uint32_t i) const { return p[i]; }
    void SetValue(uint32_t i, T v) { p[i] = v; }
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
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void DataCopy(LocalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void DataCopy(const LocalTensor<T> &dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}
template <typename T>
inline void DataCopy(GlobalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];
}

template <typename T>
inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = v;
}

// ---- 逐元素算术 ----
template <typename T>
inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] + s;
}
template <typename T>
inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] * s;
}
template <typename T>
inline void Maxs(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] > s ? src.p[i] : s;
}
template <typename T>
inline void Mins(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i] < s ? src.p[i] : s;
}
template <typename T>
inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = a.p[i] + b.p[i];
}
template <typename T>
inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = a.p[i] - b.p[i];
}
template <typename T>
inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = a.p[i] * b.p[i];
}

// ---- 跨步取列 ----
// ⚠️ srcOffset 与 srcBaseAddr **都是字节域**（相对于 src 的 UB 基址）。
//   证据（仓内两处，均为真机跑过的提交）：
//     refs/others/code/op_kernel/linalg_pinv.cpp:63  indices.SetValue(i, i * pitch * sizeof(float));
//     refs/others/code/op_kernel/linalg_pinv.cpp:67  Gather(norms, matrix, indices, column * sizeof(float), n);
//     refs/others/code/op_kernel/pinv_pipeline.h:340  Muls(offsets, offsets, int32_t(pitch*4), size);
//     refs/others/code/op_kernel/pinv_pipeline.h:343  Gather(v, a, indices, (p*pitch+p)*4, remaining);
//   ⇒ 元素下标 = (base + offset) / sizeof(T)
template <typename T>
inline void Gather(LocalTensor<T> dst, const LocalTensor<T> &src,
                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) {
        const uint32_t byteOff = srcBaseAddr + srcOffset.p[i];
        dst.p[i] = src.p[byteOff / (uint32_t)sizeof(T)];
    }
}

// ---- 规约（本仓实证形态：WholeReduceMax + uint64_t[2] 车道位掩码，ORDER_VALUE_INDEX）----
//
//  ✅✅ [vec_shim2 的唯一修正] dst 跨步单位
//      ORDER_VALUE_INDEX + dstRepStride=1 时，**一次 repeat 在 dst 里占 2 个元素**：
//        第 r 次 repeat → 值 = dst[2*r*dstRepStride + 0]、索引 = dst[2*r*dstRepStride + 1]
//      （文档原文："dstRepStride 的单位为两个元素的字节数"；float ⇒ 每次 repeat 前进 8 B）
//      ⇒ dstRepStride=1 时落点步长是 **2 个 float**，不是 8 个。
//
//      证据链（仓内真机实证 > 文档，四处互相独立）：
//       ① refs/others/code/op_kernel/pinv_stable.h:1146-1147
//            float value = red.GetValue(chunk * 2);
//            selected = chunk * 64 + red.ReinterpretCast<uint32_t>().GetValue(chunk * 2 + 1);
//          ⇒ 值在 2*chunk、索引在 2*chunk+1（写死在下标里，无法用别解释）。
//       ② refs/others/code/op_kernel/pinv_stable.h:1130-1132
//            WholeReduceMax(red, prod, 64, chunks, 1, 1, 8);       // 多 repeat，dstRepStride=1
//            WholeReduceMax(red[chunks * 2], ...);                 // 尾块从 **chunks*2** 接着写
//          ⇒ 多 repeat 的累积步长 = 2 元素/repeat（这条正是本仓 v133 缺的先例）。
//       ③ refs/others/code/op_kernel/pinv_pipeline.h:347（与 pinv_window_pipeline.h:92、
//          pinv_cube_residual.h:96 同形）
//            summary = 0x5555 & ((1 << (chunks*2)) - 1)  ⇒ 二次规约只取**偶数 lane**的值
//          ⇒ chunks 个 repeat 一共占 chunks*2 个 lane，每 lane 2 元素 ⇒ 又是 2 元素/repeat。
//       ④ refs/others/code/op_kernel/pinv_pipeline.h:348-349
//            chunk = (*reinterpret_cast<uint32_t*>(&bits)) / 2;      // 索引本身以 2 元素为步
//            selected = p + chunk*64 + red.GetValue(chunk*2+1);
//          ⇒ 索引字段的语义 = repeat 内的**元素号**（0..63），且它是按位型存的
//            （所以 refs 里一律 `ReinterpretCast<uint32_t>()` 再读，不能当 float 值读）。
//
//      ⚠️ 老桩 build/vec_shim.h:117-131 按 `8*r` 写 ⇒ 与 v117b/v133 的 `gg.GetValue(rb*8)` 同错，
//         本地门禁对这条 API 是**循环论证**；refs/radius-research/README.md:7-15 的
//         "164/645 不一致"就是这么产生的。本文件把它改成 2*r，桩与文档/真机先例对齐。
template <typename T>
inline void WholeReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, const uint64_t *mask,
                           int32_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride,
                           int32_t srcRepStride) {
    for (int32_t r = 0; r < repeatTimes; ++r) {
        float m = -3.4e38f;
        uint32_t mi = 0;
        const uint32_t off = (uint32_t)r * (uint32_t)srcRepStride * 8u;   // src 侧单位仍是 32 B 块
        for (int32_t e = 0; e < 64; ++e) {
            if (((mask[0] >> e) & 1ull) == 0ull) continue;
            const float v = (float)src.p[off + (uint32_t)e * (uint32_t)srcBlkStride];
            if (v > m) { m = v; mi = (uint32_t)e; }
        }
        // ←←← 修正点：8u → 2u
        const uint32_t slot = (uint32_t)r * (uint32_t)dstRepStride * 2u;
        dst.p[slot] = (T)m;
        // 索引槽存的是 **uint32 位型**（真机上要用 ReinterpretCast<uint32_t>() 读回）
        if (sizeof(T) == 4u) {
            *reinterpret_cast<uint32_t *>(&dst.p[slot + 1u]) = mi;
        } else {
            dst.p[slot + 1u] = (T)mi;
        }
    }
}

// ---- 规约（高维切分形态：mask/repeat/srcRepStride，srcRepStride 单位 = 32B 块 = 8 个 float）----
template <typename T>
inline void ReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, const LocalTensor<T> &tmp,
                      int32_t mask, int32_t repeat, int32_t srcRepStride, bool calIndex = false) {
    (void)tmp; (void)calIndex;
    for (int32_t r = 0; r < repeat; ++r) {
        const uint32_t off = (uint32_t)r * (uint32_t)srcRepStride * 8u;
        T m = src.p[off];
        for (int32_t i = 1; i < mask; ++i) {
            const T v = src.p[off + (uint32_t)i];
            if (v > m) m = v;
        }
        dst.p[r] = m;
    }
}

}  // namespace AscendC
