// =====================================================================
// [v561-bare]  结构最小化内核 —— 唯一变量 = 「结构重量」，不变量 = 语义
//
// 这一发要回答的问题（lead 2026-11-22 16:5x 定）：
//   判题机上 v471（我们 100 KB 核、读完 tiling 就 return）= 9.163 µs，而榜首 c1 = 5.313 µs
//   ⇒「9.163 是平台地板」**没有证据**，它只是「我们这种核」的地板。
//   所以造一个**能省则省**的核，量它自己的 µs：若 ≤ 6 µs ⇒ 地板 ≈5、我们那 3.85 µs 是结构重量。
//
// 与 v373-ntab（100 KB / 1592 行 / 488 KB 执行段）的差别，逐项：
//   ① blockDim 恒 1（op_host 一行改动）—— 查询并行轴整个拿掉；
//   ② **不建 tiling 结构体**：不 `GET_TILING_DATA_WITH_STRUCT`、不 memcpy 进 UB，
//      直接 `reinterpret_cast<__gm__ const uint32_t*>(tiling)` 逐字段读（偏移即半径头 ABI）；
//   ③ 不建表（v373 每核 2×NB 次 `SetValue`）、不 `SyncAll`、不申请 workspace、
//      不构造任何 `TBuf`/`LocalTensor`（本核一次 UB 也不碰）；
//   ④ 无 vector 臂 / 无 query 分块 / 无 4 点展开 / 无缓存行归属几何 / 无探针分支
//      —— 一条查询一遍升序扫、收满 k 即停、剩余槽位 (-1,-1)；
//   ⑤ 入参一个不动（op 契约不变），但只有用得到的字段被读。
//
// 语义（必须与 v373 单批路径逐字节相同）：
//   单批（`bx<=1 && by<=1`）⇒ 题面 L267/L268 把 `ptr_x` 端点钉成 `[0,N]` ⇒ 扫描窗恒 `[0,n)`、
//   回绕段恒空 ⇒ 老路的输出 ≡「`[0,n)` 升序前 k 个命中，`j==i` 按 `ignore_same_index` 剔除，
//   空槽 `(-1,-1)`」。本核就是这一句的直接实现 ⇒ 等价性是**构造性**的，不是拟合出来的。
//   注意：本核**不支持**多批（`seg`）与探针态 —— 它是量地板的探针包，不是可发的正式包
//   （正式包要带回 v373 的 fail-open 骨架；读数出来之后再谈）。
//
// 本地证据：`build/route_v561/cmp.py`（同一 fixture 喂冻结驱动，v373 列 vs 本列，逐字节）。
// =====================================================================
#include "kernel_operator.h"
#include "radius_tiling.h"

// ======== [CORE-BEGIN] ========

// 与 v373 保持**同名同序**的字段集合（本仓冻结驱动 build/research/2dtile/drv.cpp 逐字段填它）。
struct RadiusCoreArgs {
    int64_t m;
    int64_t k;
    int64_t by;
    int64_t bx;
    int64_t n;
    int64_t q0;
    int64_t q1;
    float r2;
    float r = 0.0f;
    bool ignSame;
    __gm__ uint8_t *x;
    __gm__ uint8_t *y;
    __gm__ int64_t *px;
    __gm__ int64_t *py;
    bool seg = false;
    bool probe = false;
    bool bhead = false;
    __gm__ int64_t *o0;
    __gm__ int64_t *o1;
    int64_t qblk = 0;
};

__aicore__ inline float RadiusBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

// fp16 -> fp32 手写位变换（与 v373 逐字相同：已对 65536 个输入与 numpy 逐位对拍过）
__aicore__ inline float RadiusHalf2Float(uint16_t h) {
    uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;
    uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;
    if (e == 0u) {
        if (m == 0u) {
            return RadiusBitsToFloat(s);
        }
        uint32_t shift = 0u;
        while ((m & 0x400u) == 0u) {
            m <<= 1;
            ++shift;
        }
        m &= 0x3FFu;
        return RadiusBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13));
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

// 一对点的平方距离（DD / FP16 都是编译期常量 ⇒ 内层无运行期分支）
template <int DD, bool FP16>
__aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        const float x0 = RadiusHalf2Float(p[0]);
        const float x1 = RadiusHalf2Float(p[1]);
        const float d0 = x0 - y0;
        const float d1 = x1 - y1;
        if (DD == 3) {
            const float d2 = RadiusHalf2Float(p[2]) - y2;
            return d0 * d0 + d1 * d1 + d2 * d2;
        }
        return d0 * d0 + d1 * d1;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    const float d0 = p[0] - y0;
    const float d1 = p[1] - y1;
    if (DD == 3) {
        const float d2 = p[2] - y2;
        return d0 * d0 + d1 * d1 + d2 * d2;
    }
    return d0 * d0 + d1 * d1;
}

// 本核的全部工作：`[q0,q1)` 每条查询扫一遍 `[0,n)`，升序收满 k 即停，空槽 (-1,-1)。
//   **单参**签名 = 本仓冻结驱动 `RadiusRunRange<DD,FP16>(a)` 的调用点，一个字符都不用改。
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    const int64_t n = a.n;
    const int64_t k = a.k;
    for (int64_t i = a.q0; i < a.q1; ++i) {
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
        __gm__ int64_t *o0 = a.o0 + i * k;
        __gm__ int64_t *o1 = a.o1 + i * k;
        int64_t c = 0;
        // 与 v373 同一条门控：`r > 0 || r2 > 0`（题面只把 r <= 0 定为无命中）
        if (a.r > 0.0f || a.r2 > 0.0f) {
            for (int64_t j = 0; j < n; ++j) {
                if (RadiusDist2<DD, FP16>(a.x, j, y0, y1, y2) <= a.r2) {
                    if (!(a.ignSame && j == i)) {
                        o0[c] = i;
                        o1[c] = j;
                        ++c;
                        if (c == k) { break; }
                    }
                }
            }
        }
        for (; c < k; ++c) {
            o0[c] = -1;
            o1[c] = -1;
        }
    }
}
// ======== [CORE-END] ========

// ---- 启动：把「读 tiling」压到最小 --------------------------------------
//   `RadiusTilingData` 的布局就是 ABI（radius_tiling.h，12 个 4 字节字段）：
//     0 n | 1 m | 2 d | 3 k | 4 bx | 5 by | 6 isFp16 | 7 ignoreSame | 8 r2 | 9 r | 10 spin | 11 qblk
//   这里**只读 8 个用得到的**（n/m/d/k/ign/r2/r + isFp16，共 8 个），不建结构体、不进 UB。
//   ⇒ 真机上没有任何 tiling memcpy / 结构体构造 / 模板 key 分发。
// 框架胶水（kernel_meta/..._kernel.cpp:30）是**按名字直接调**的：
//     radius(x,y,ptr_x,ptr_y,out,ws,tiling);        // #define radius radius_0_tilingkey
// ⇒ 入口**不能是模板**（`couldn't infer template argument 'DT_X'`，2026-11-22 真机 BUILD_RC=2 实测）。
//   所以 dtype / D 全在核内按 tiling 字段分派 —— 反正 host 已经把 `isFp16`、`d` 填进 tiling。
extern "C" __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                 GM_ADDR workspace, GM_ADDR tiling) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    // 只「登记」tiling 结构（编译期声明，运行时零成本），**不做** `GET_TILING_DATA_WITH_STRUCT`
    // 那次 GM→UB DMA。缺这一行时框架生成的 kernel 胶水会报
    //   `no matching function for call to 'radius_0_tilingkey'` + `Radius do not registe tiling struct!!!`
    // （2026-11-22 真机 BUILD_RC=2 实测）。它不产生任何 tiling 拷贝。
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    (void)workspace;
    (void)ptr_x;
    (void)ptr_y;
    __gm__ const uint32_t *t = reinterpret_cast<__gm__ const uint32_t *>(tiling);
    RadiusCoreArgs a;
    a.n = static_cast<int64_t>(t[0]);
    a.m = static_cast<int64_t>(t[1]);
    a.k = static_cast<int64_t>(t[3]);
    a.bx = static_cast<int64_t>(t[4]);
    a.by = static_cast<int64_t>(t[5]);
    a.ignSame = (t[7] != 0u);
    a.r2 = *reinterpret_cast<__gm__ const float *>(t + 8);
    a.r = *reinterpret_cast<__gm__ const float *>(t + 9);
    a.q0 = 0;
    a.q1 = a.m;
    a.x = reinterpret_cast<__gm__ uint8_t *>(x);
    a.y = reinterpret_cast<__gm__ uint8_t *>(y);
    a.o0 = reinterpret_cast<__gm__ int64_t *>(out);
    a.o1 = a.o0 + a.m * a.k;
    if (a.m > 0 && a.k > 0 && a.n > 0) {
        const bool fp16 = (t[6] != 0u);
        const bool d3 = (t[2] == 3u);
        if (fp16) {
            if (d3) { RadiusRunRange<3, true>(a); } else { RadiusRunRange<2, true>(a); }
        } else {
            if (d3) { RadiusRunRange<3, false>(a); } else { RadiusRunRange<2, false>(a); }
        }
    }
}
