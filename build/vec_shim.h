
// =====================================================================
// AscendC 向量 API 桩 —— 只用于本地语义门禁（tools/radius_hostsim_vec.py）
// 签名照 CANN 9.0.0 官方文档逐页核实（见 docs/research/vector_api.md §2）
// ⚠️ 桩只保证"算法逻辑对不对"，不保证真机 API 名字/语义一定对；
//    桩里出现而文档未核实的调用，禁止进入待提交包（见文档 §6 未核实清单）。
// =====================================================================
namespace AscendC {

constexpr int32_t PIPE_V = 0;
constexpr int32_t PIPE_ALL = 1;
constexpr int32_t PIPE_S = 2;
template <int32_t P> inline void PipeBarrier() {}

// 模拟 192 KB UB（真机 A2 每 AIV 核 192 KB，文档 §2.8）
static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));

enum class TPosition { VECCALC = 0, VECIN = 1, VECOUT = 2 };
enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, S_V = 5, MTE2_MTE3 = 6 };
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
// ⚠️ srcOffset 与 srcBaseAddr **都是字节域**（依据 refs/others 的 linalg_pinv.cpp:63/67，
//    两处都显式乘 sizeof(float)）⇒ 元素下标 = (base + offset) / sizeof(T)。
template <typename T>
inline void Gather(LocalTensor<T> dst, const LocalTensor<T> &src,
                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) {
        const uint32_t byteOff = srcBaseAddr + srcOffset.p[i];
        dst.p[i] = src.p[byteOff / (uint32_t)sizeof(T)];
    }
}

// ---- 规约（本仓实证形态：WholeReduceMax + uint64_t[2] 车道位掩码）----
//   repeat 内被 mask 选中的元素取 max；dstRepStride 单位 = 32B 块 ⇒ 结果落在 dst[r*dstRepStride*8]。
template <typename T>
inline void WholeReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, const uint64_t *mask,
                           int32_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride,
                           int32_t srcRepStride) {
    for (int32_t r = 0; r < repeatTimes; ++r) {
        float m = -3.4e38f;
        const uint32_t off = (uint32_t)r * (uint32_t)srcRepStride * 8u;
        for (int32_t e = 0; e < 64; ++e) {
            if (((mask[0] >> e) & 1ull) == 0ull) continue;
            const float v = (float)src.p[off + (uint32_t)e * (uint32_t)srcBlkStride];
            if (v > m) m = v;
        }
        dst.p[(uint32_t)r * (uint32_t)dstRepStride * 8u] = (T)m;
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
