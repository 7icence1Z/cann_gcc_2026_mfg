# -*- coding: utf-8 -*-
# =============================================================================
# v2196-c2c8-bcastsub 的唯一生成脚本（**只新建本包，不改任何既有包/脚本**）
#
#   血统：v2192-ms-tail3del（T69 · 8/8 Pass · 38.92）
#   形态：在 v2194-c2c8-pairreduce 的 pairMode 骨架上，把
#         `pE`/`pO` 两个 2048-float 模板 + `Muls/Muls/Add/Sub/Mul`（13*al lane-op）
#         换成真机 8/8 Pass 的**广播 `Sub`**：`Sub(c0, raw, qpair[t*8], 64, al/32, {1,1,0,8,8,0})`
#         + `Mul` + `PairReduceSum`（≈7*al lane-op，零模板、零倍长）。
#         `qpair` 整批一次写进死区 `oIXF`（32 float = 128 B），**全批只 1 道 S_V**。
#
#   另含派单要求的 S_V 核实：毒尾的 `PipeBarrier<PIPE_ALL>` → 精确 `S_V`
#   （该点 MTE2 已由上面的 `MTE2_V` 排干，只剩 S→V 一件真依赖）。
# =============================================================================
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2196-c2c8-bcastsub')
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2194-c2c8-pairreduce')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2192-ms-tail3del')
KERN = os.path.join(PKG, 'op_kernel', 'radius.cpp')

UPL3 = [('op_kernel/radius_tiling.h',), ('op_kernel/tiling_key_radius.h',), ('op_host/radius.cpp',)]


def rd(p):
    with io.open(p, 'rb') as f:
        return f.read()


def txt(p):
    return rd(p).decode('utf-8')


def wr(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def sub1(s, old, new, tag):
    n = s.count(old)
    assert n == 1, '%s: 命中 %d 次（期望 1）' % (tag, n)
    return s.replace(old, new)


# ---------------------------------------------------------------- 0. 建目录
if os.path.isdir(PKG):
    shutil.rmtree(PKG)
os.makedirs(os.path.join(PKG, 'op_kernel'))
os.makedirs(os.path.join(PKG, 'op_host'))

# ------------------------------------------------- 1. 三个非 kernel 文件：逐字节抄基线与 v2194 相同的版本
for (rel,) in UPL3:
    assert rd(os.path.join(SRC, rel)) == rd(os.path.join(BASE, rel)), rel
    b = rd(os.path.join(BASE, rel))
    with io.open(os.path.join(PKG, rel), 'wb') as f:
        f.write(b)

# ------------------------------------------------- 2. kernel：从 v2194 出发，做 6 处替换
k = txt(os.path.join(SRC, 'op_kernel', 'radius.cpp'))

# ---- P1. 桩块：加 `BinaryRepeatParams` 与广播 `Sub` 的精确语义桩 ----
OLD1 = """#if defined(FPGATE_LAND)
namespace AscendC {
template <typename T>
inline void PairReduceSum(LocalTensor<T> dst, const LocalTensor<T> &src,
                          int32_t repeatTime, int32_t mask, int32_t dstRepStride,
                          int32_t srcBlkStride, int32_t srcRepStride) {
    ++g_n_vec;
    (void)srcBlkStride;
    const int32_t per = (mask < 64) ? mask : 64;
    for (int32_t r = 0; r < repeatTime; ++r) {
        const T *s = src.p + (int64_t)r * (int64_t)srcRepStride * 8;
        T *d = dst.p + (int64_t)r * (int64_t)dstRepStride * 32;
        for (int32_t i = 0; i < per / 2; ++i) { d[i] = (T)(s[2 * i] + s[2 * i + 1]); }
    }
}
}
#endif"""

NEW1 = """#if defined(FPGATE_LAND)
namespace AscendC {
// [v2196] `BinaryRepeatParams` 的**逐字字段序**（CANN 910beta3：dstBlk/src0Blk/src1Blk/
//   dstRep/src0Rep/src1Rep，各 uint8_t）。真机先例 `2_roxy/cloud24_accel/v769-retaincells`
//   L2190 的 `{1,1,0,8,8,0}` 就是按这个顺序聚合初始化的 ⇒ 第 3/6 位 = `src1` 的 block/rep
//   stride = 0 ⇒ `src1` 每 8 lane 复用同一个 32 B 块。
struct BinaryRepeatParams {
    uint8_t dstBlkStride;
    uint8_t src0BlkStride;
    uint8_t src1BlkStride;
    uint8_t dstRepStride;
    uint8_t src0RepStride;
    uint8_t src1RepStride;
};

template <typename T>
inline void PairReduceSum(LocalTensor<T> dst, const LocalTensor<T> &src,
                          int32_t repeatTime, int32_t mask, int32_t dstRepStride,
                          int32_t srcBlkStride, int32_t srcRepStride) {
    ++g_n_vec;
    (void)srcBlkStride;
    const int32_t per = (mask < 64) ? mask : 64;
    for (int32_t r = 0; r < repeatTime; ++r) {
        const T *s = src.p + (int64_t)r * (int64_t)srcRepStride * 8;
        T *d = dst.p + (int64_t)r * (int64_t)dstRepStride * 32;
        for (int32_t i = 0; i < per / 2; ++i) { d[i] = (T)(s[2 * i] + s[2 * i + 1]); }
    }
}

// [v2196] 广播 `Sub` 的**精确语义桩**（真机不可见：`FPGATE_LAND` 只由本地 shim 定义）。
//   语义照 CANN 910beta3 的 `Sub(dst, src0, src1, mask, repeatTimes, repeatParams)`：
//     第 r 个 repeat 的第 i 个元素（i < mask，mask <= 64）：
//       dst [ r*dstRepStride *8 + (i/8)*dstBlkStride *8 + i%8 ]
//         = src0[ r*src0RepStride*8 + (i/8)*src0BlkStride*8 + i%8 ]
//         - src1[ r*src1RepStride*8 + (i/8)*src1BlkStride*8 + i%8 ]
//   （repStride 单位 = 32 B = 8 个 fp32；blkStride 单位同上。与 `PairReduceSum` 桩同一口径。）
//   ⇒ 本包 `{1,1,0,8,8,0}`：dst/src0 连续（每 repeat 前进 8 块 = 64 lane），
//     src1 恒读基址那一个 32 B 块 ⇒ 逐 lane 取 `qpair[i%8]` = `[qx,qy,qx,qy,...]` 循环。
template <typename T>
inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &src0, const LocalTensor<T> &src1,
                uint64_t mask, uint8_t repeatTimes, const BinaryRepeatParams &rp) {
    ++g_n_vec;
    const int32_t per = (mask < 64u) ? (int32_t)mask : 64;
    for (int32_t r = 0; r < (int32_t)repeatTimes; ++r) {
        for (int32_t i = 0; i < per; ++i) {
            const int32_t b    = i >> 3;
            const int32_t lane = i & 7;
            const int64_t dOff = (int64_t)r * rp.dstRepStride  * 8 + (int64_t)b * rp.dstBlkStride  * 8 + lane;
            const int64_t aOff = (int64_t)r * rp.src0RepStride * 8 + (int64_t)b * rp.src0BlkStride * 8 + lane;
            const int64_t bOff = (int64_t)r * rp.src1RepStride * 8 + (int64_t)b * rp.src1BlkStride * 8 + lane;
            dst.p[dOff] = (T)(src0.p[aOff] - src1.p[bOff]);
        }
    }
}
}
#endif"""
k = sub1(k, OLD1, NEW1, 'P1 桩')

# ---- P2. 声明：pE/pO → qpair（32 float = 128 B，落死区 oIXF）----
OLD2 = """    //   ===== [v2194] 交错域距离（`PairReduceSum`）的两个 0/1 模板 =====
    //   落点 `oIXF` / `oIXB`：`RadiusSmallDirect` 从 [v2025] 起这两段就是**死区**
    //   （`oIXF`/`oIXB` 只有常量定义，没有任何 tensor 落在上面；见 L2372-2376 的账）
    //   ⇒ **本包新增 UB = 0 字节**，`uEnd` 一字不动。
    //   容量：`2*al <= 2048` 个 float = 8192 B（闸门 `nvu <= 1024`），两块各 8192 B 恰好装下。
    LocalTensor<float>    pE   (TPosition::VECCALC, oIXF,  NB);        // [1,0,1,0,...] 偶 lane
    LocalTensor<float>    pO   (TPosition::VECCALC, oIXB,  NB);        // [0,1,0,1,...] 奇 lane"""
NEW2 = """    //   ===== [v2196] 广播 `Sub` 的查询图案：只占 **32 float = 128 B**（死区 `oIXF`）=====
    //   落点 `oIXF`：`RadiusSmallDirect` 从 [v2025] 起 `oIXF`/`oIXB` 就是**死区**
    //   （只有常量定义，没有任何 tensor 落在上面）⇒ **本包新增 UB = 0 字节**，`uEnd` 一字不动。
    //   `rem <= 4`（`Tb = min(4, 4096/as)`）⇒ 每批至多 4 条查询 × 8 float = 32 float，正好装下。
    //   对齐：`oIXF` 是 128 B 的倍数；`qpair[t*8]` 的偏移 `t*32 B` ⇒ **32 B 对齐**
    //   （广播 `Sub` / `PairReduceSum` 的 32 B 起址红线满足）。
    //   容量：本包**不再需要** `2*al <= 2048` 这个模板容量前提（模板整段消失）。
    LocalTensor<float>    qpair (TPosition::VECCALC, oIXF,  32u);      // [qx,qy] × rem <= 4"""
k = sub1(k, OLD2, NEW2, 'P2 qpair 声明')

# ---- P3. 删掉 pE/pO 的 8 个种子 ----
OLD3 = """        // [v2194] 0/1 模板的 8 个种子（随后与 `ixf` 共用同一道 `S_V` 与同一条倍长循环）
        if (pairMode) {
            pE.SetValue((uint32_t)j, ((j & 1) == 0) ? 1.0f : 0.0f);
            pO.SetValue((uint32_t)j, ((j & 1) == 0) ? 0.0f : 1.0f);
        }
"""
NEW3 = """        // [v2196] `qpair` 是**每批**按查询写的（不像 v2194 的 `pE`/`pO` 是每核一次建好的常量模板）
        //   ⇒ 这里没有任何种子；也正是本包省掉「模板 + 倍长循环」的地方。
"""
k = sub1(k, OLD3, NEW3, 'P3 种子')

# ---- P4. 删掉 pE/pO 的倍长循环（整段消失）----
OLD4 = """    //   ===== [v2194] 0/1 模板倍长到 `2*al` =====
    //   与上面的 `ixf` 倍长**同一手法**：只靠 `Adds(dst, src, 0.0f, cnt)` 拷贝 + `PipeBarrier`，
    //   **不用 `And<int32_t>` / 不用掩码式 `Duplicate`**（本仓 v1771/v1772 两条负结果就是死在掩码式
    //   `Duplicate` 上，见 NOTES §6 的预登记反证条件）。`2*al` 是 128 的倍数 ⇒ `cnt` 必是 8 的倍数
    //   ⇒ `c8p == cnt`，**不会写出 `[0,2*al)` 之外**。
    if (pairMode) {
        const uint32_t l2 = al << 1u;
        for (uint32_t sp = 8u; sp < l2; sp <<= 1) {
            const uint32_t cnt = (l2 - sp < sp) ? (l2 - sp) : sp;
            const int32_t  c8p = (int32_t)((cnt + 7u) & ~7u);
            Adds(pE[sp], pE, 0.0f, c8p);
            Adds(pO[sp], pO, 0.0f, c8p);
            PipeBarrier<PIPE_V>();
        }
    }

"""
NEW4 = """    //   ===== [v2196] `pE`/`pO` 的**倍长整段消失** =====
    //   这是本包相对 `v2194` 最实在的一刀：那 8 轮 `Adds(±0.0f)` × 2 条 = 每核 16 条 `cnt` lane 的
    //   向量拷贝（`cnt` 一路涨到 `al`，合计 ≈ `2*(2*al) = 4*al` lane-op/核）**一条都不发**。
    //   `qpair` 只有 32 float，按查询 8 次标量写即可（≤ 4×8 = 32 次 `SetValue`，一次批内）。

"""
k = sub1(k, OLD4, NEW4, 'P4 倍长删除')

# ---- P5. 毒尾的 `PIPE_ALL` → 精确 `S_V`（派单要求核实）----
OLD5 = """                    PipeBarrier<PIPE_ALL>();                 // S(标量投毒) → V(下面 Duplicate)"""
NEW5 = """                    //   [v2196] 这里**只需要 S_V**：上方 L2569 的 `MTE2_V` 已把点 DMA 与 y DMA
                    //   全部排干，本处唯一真依赖是 S(`SetValue` 投毒) → V(`Duplicate` 写同一段)。
                    //   原来的 `PIPE_ALL` 顺带排干 MTE2/MTE3/S 三条管道，全是白付。
                    SetFlag<HardEvent::S_V>(0);
                    WaitFlag<HardEvent::S_V>(0);             // S(标量投毒) → V(下面 Duplicate)"""
k = sub1(k, OLD5, NEW5, 'P5 毒尾 S_V')

# ---- P6. 算术：Muls/Muls/Add/Sub/Mul → 广播 Sub + Mul + PairReduceSum ----
OLD6 = """        } else {
            //   ===== [v2194 · 唯一变量] 交错域距离：``qp = pE*qx + pO*qy`` ⇒ ``d = raw - qp`` ⇒ ``d*d`` ⇒ `PairReduceSum` =====
            //   逐位等价的依据（与父包的 `Adds(d2,c0,-yy0)` + `Mul` + `Adds(tt,c1,-yy1)` + `Mul` + `Add` 对照）：
            //     ① `Muls(pE, qx)` 的偶 lane = `1.0f*qx` = **恰好** `qx`；奇 lane = `0.0f*qx` = `±0.0`
            //        （符号随 `qx`，IEEE 无例外）；`Muls(pO, qy)` 反之；
            //     ② `Add` 后：偶 lane = `qx + (±0.0)` = `qx`（`qx` 为 `+0.0` 时也是 `+0.0`），奇 lane = `qy`；
            //     ③ `Sub(raw, qp)` = 父包的 `Sub(a,b) ≡ Adds(a,-b)` 逐 lane 同式（父包用的正是 `Adds(...,-y)`）；
            //     ④ `Mul(d,d)` = 父包的 `Mul(d2,d2,d2)`；
            //     ⑤ `PairReduceSum(dst, src, rep, 64, 1, 1, 8)`：每 repeat 吃 64 个 fp32（8 个 32 B 块 =
            //        `srcRepStride = 8`），吐 32 个 fp32（`dstRepStride = 1` ⇒ 输出**连续**拼起来 = 128 B/repeat），
            //        语义 `dst[r*32+i] = src[r*64+2i] + src[r*64+2i+1]` = `dx² + dy²`（一次 fp32 加法 = 父包那次 `Add`）；
            //        `rep = al/32`（`al % 64 == 0` ⇒ `rep` 为偶数且 `<= 32 <= 255`），输出恰好 `al` 个 float。
            //   ⇒ `d2` 与父包**逐位相同**（除 `-0.0/+0.0` 那种平方后仍为 `+0.0` 的情形）。
            //   ⚠️ `dstRepStride = 1` 是硬要求（真机先例 `2_roxy/cloud24_accel/v769-retaincells` L2189-2192 逐字同值）。
            //   ⚠️ 落在 `c0`/`c1`：本档里两个 8 KB 缓冲**已死**（解交错整块被跳过）⇒ 0 新增 UB。
            const uint32_t l2 = al << 1u;
            for (int32_t t = 0; t < rem; ++t) {
                Muls(c0, pE, yy0[t], l2);
                Muls(c1, pO, yy1[t], l2);
                PipeBarrier<PIPE_V>();
                Add(c0, c0, c1, l2);
                PipeBarrier<PIPE_V>();
                Sub(c0, raw, c0, l2);
                PipeBarrier<PIPE_V>();
                Mul(c0, c0, c0, l2);
                PipeBarrier<PIPE_V>();
                PairReduceSum<float>(d2[t * asw], c0, (int32_t)(al >> 5u), 64, 1, 1, 8);
                PipeBarrier<PIPE_V>();
            }
        }"""
NEW6 = """        } else {
            //   ===== [v2196 · 唯一变量] 广播 `Sub` + `Mul` + `PairReduceSum`：零模板、零倍长 =====
            //   三条 op **逐字**取自真机 8/8 Pass 的先例
            //   （`2_roxy/cloud24_accel/v769-retaincells/op_kernel/radius.cpp` L2188-2192）：
            //     `Sub(delta, xy, query, (uint64_t)64, (uint8_t)(al/32), {1,1,0,8,8,0});`  // L2190
            //     `Mul(delta, delta, delta, 2*al);`                                        // L2191
            //     `PairReduceSum(sums, delta, al/32, 64, 1, 1, 8);`                         // L2192
            //   `BinaryRepeatParams` 的第 3/6 位是 `src1` 的 block/rep stride = **0**
            //   ⇒ `src1` 每 8 lane 复用同一个 32 B 块 ⇒ `[qx,qy]` 天然循环。
            //   ⇒ **每查询只剩 3 条向量 op**（`Sub`/`Mul` 各 `2*al` lane，`PairReduceSum` 读 `2*al`、写 `al`）
            //     ≈ `7*al` lane-op，而 `v2194` 的 `pE`/`pO` 形态是 `13*al`（2.6× 父包）⇒ 本包 1.4× 父包。
            //   与父包的逐位等价（`d2[i] = (x_i-qx)² + (y_i-qy)²`）：
            //     ① `Sub` 逐 lane：偶 lane `raw[2j] - qpair[0] = x_j - qx`；奇 lane `raw[2j+1] - qpair[1] = y_j - qy`；
            //     ② `Mul` 平方；③ `PairReduceSum` 每 repeat 做一次 `s[2i]+s[2i+1]` = `dx²+dy²`
            //        —— 与父包 `Adds/Mul/Adds/Mul/Add` 链**同一次加法、同一舍入**。
            //   ⚠️ `dstRepStride = 1` 是硬要求（先例 L2192 逐字同值；`v757/v758` 用 4 是已修掉的错）。
            const uint32_t l2 = al << 1u;
            //   ① 整批把 `rem` 条查询的 `[qx,qy,qx,qy,qx,qy,qx,qy]` 一次写进死区（纯 S 管道标量写）
            //      ⚠️ 若本核有多批（`nq > Tb`），上一批的 `Sub` 读的就是这同一块 128 B ⇒ 换批前要等 V 读完。
            //      判题 c2/c8 每核 `nq = 2 < Tb = 4` ⇒ 只有 1 批 ⇒ 这道 WAR 防护**一次都不会发**。
            if (q0 > 0) {
                SetFlag<HardEvent::V_S>(0);
                WaitFlag<HardEvent::V_S>(0);             // V(上一批 Sub 读 qpair) → S(本批覆写)
            }
            for (int32_t t = 0; t < rem; ++t) {
                const uint32_t qo = (uint32_t)t << 3u;
                for (int32_t c = 0; c < 8; c += 2) {
                    qpair.SetValue(qo + (uint32_t)c,      yy0[t]);
                    qpair.SetValue(qo + (uint32_t)c + 1u, yy1[t]);
                }
            }
            //   ② **全批只此 1 道** S→V（`qpair` 32 次标量写 → 下面第一条 `Sub`）；
            //      不是每查询一道 —— 这是本包相对"每查询一次 S_V"的形态优势。
            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);
            for (int32_t t = 0; t < rem; ++t) {
                Sub(c0, raw, qpair[t * 8], (uint64_t)64, (uint8_t)(al >> 5u), {1, 1, 0, 8, 8, 0});
                PipeBarrier<PIPE_V>();
                Mul(c0, c0, c0, l2);
                PipeBarrier<PIPE_V>();
                PairReduceSum<float>(d2[t * asw], c0, (int32_t)(al >> 5u), 64, 1, 1, 8);
                PipeBarrier<PIPE_V>();
            }
        }"""
k = sub1(k, OLD6, NEW6, 'P6 算术')

# ---- P7. 主注释块里把「pE/pO 模板」的措辞改成「广播 Sub」（不动闸门那一行）----
OLD7 = """    //   本包**不解交错**：直接让 `Sub` 算 `raw - qp`（`qp` = 交错铺开的 `[qx,qy,qx,qy,...]`），
    //   `Mul` 平方后由 ``PairReduceSum(dst, src, rep, 64, 1, 1, 8)`` 一次把相邻两 lane 相加
    //   ⇒ **输出仍是 `d2[t*as` 起头的 `al` 个 float**，与父包 `d2` **逐位相同**（`==` 链见 NOTES §3）。"""
NEW7 = """    //   本包**不解交错**：用**广播 `Sub`**（`src1` 的两个 stride 都是 0，`qpair` 只有 8 个 float）
    //   直接算 `raw - [qx,qy,qx,qy,...]`，`Mul` 平方后由
    //   ``PairReduceSum(dst, src, rep, 64, 1, 1, 8)`` 一次把相邻两 lane 相加
    //   ⇒ **输出仍是 `d2[t*as` 起头的 `al` 个 float**，与父包 `d2` **逐位相同**（`==` 链见 NOTES §3）。"""
k = sub1(k, OLD7, NEW7, 'P7 注释')

assert 'pE' not in k.replace('pE`/`pO', '').replace('`pE`', '').replace('v2194', ''), '仍有 pE 残留'
wr(KERN, k)

# ------------------------------------------------- 3. 汇总
tot = 0
print('%-34s %9s %6s %s' % ('file', 'bytes', 'CRLF', 'md5'))
for rel in ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
    b = rd(os.path.join(PKG, rel))
    tot += len(b)
    print('%-34s %9d %6d %s' % (rel, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest().upper()))
print('total %d B (<390000: %s)' % (tot, tot < 390000))
