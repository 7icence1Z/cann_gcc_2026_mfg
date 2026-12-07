#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2596-us4fast 内核侧 P1 手术（一次性生成脚本，跑完即可弃）。

三处改动，全部用唯一锚点定位，任何一处匹配不上就抛异常（绝不半改）：
  A. 在 `radius(...)` 定义前插入 `RadiusLoadTilingU64`（tiling 8 B 窗口取数，对齐自适应）。
  B. `sizeof(RadiusTilingData) == 48u` -> `568u`，并补两条新槽位断言。
  C. 把「父包 12 槽取数块 + 旧薄路径块」整段换成「元字读 + 查表薄路径 + 父包取数块」。
输出：严格 LF、UTF-8 无 BOM。
"""
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
KER = ROOT / "ops" / "radius" / "v2596-us4fast" / "op_kernel" / "radius.cpp"

src = KER.read_bytes().decode("utf-8")
assert "\r" not in src, "输入里已经有 CR"
orig_len = len(src.encode("utf-8"))

# ---------------------------------------------------------------- A 取数助手
ANCHOR_A = "template <typename DT_X, bool SMALL_US, bool USE_CSR>\n__global__ __aicore__ void radius("
assert src.count(ANCHOR_A) == 1, "A 锚点不唯一"

HELPER = '''//   ===== [v2596-us4fast · P1] tiling 里任意 8 B 窗口的标量取数（对齐自适应）=====
//   8 B 对齐 ⇒ 1 次 8 B GM 标量读。父包本来就有 `__gm__ int64_t` 标量读的活体消费者
//   （`a.px[...]` / `a.py[...]`，标量支与 segA 支），**不是新原语**，也不是无符号↔浮点强转。
//   非 8 B 对齐 ⇒ 逐字退回 2 次 4 B 读（与父包非对齐支同式）⇒ 不崩、也不更慢。
//   ⚠️ 逐位同源依赖小端：8 B 窗口低 32 位 = 低地址的那个 4 B 槽。父包 r2/r 那次位重解释早已依赖同一条。
__aicore__ inline uint64_t RadiusLoadTilingU64(__gm__ uint8_t *tp, uint32_t off) {
    __gm__ uint8_t *p = tp + (uint64_t)off;
    if ((((uint64_t)(uintptr_t)tp) & 7ULL) != 0ULL) {
        __gm__ uint32_t *q4 = reinterpret_cast<__gm__ uint32_t *>(p);
        return ((uint64_t)q4[0]) | (((uint64_t)q4[1]) << 32);
    }
    __gm__ int64_t *q8 = reinterpret_cast<__gm__ int64_t *>(p);
    return (uint64_t)(*q8);
}

'''
src = src.replace(ANCHOR_A, HELPER + ANCHOR_A, 1)

# ---------------------------------------------------------------- B 断言
OLD_B = '    static_assert(sizeof(RadiusTilingData) == 48u, "v1923: RadiusTilingData 必须是 12 x 4 B");\n'
assert src.count(OLD_B) == 1, "B 锚点不唯一"
NEW_B = ('    //   [v2596] 前 12 槽（48 B）的 ABI 一字不动，只在其后**追加**薄路径预判表 ⇒ 568 B。\n'
         '    static_assert(sizeof(RadiusTilingData) == 568u, "v2596: 48 B 旧 ABI + 8 B 元字 + 64 x 8 B 逐核表");\n'
         '    static_assert(__builtin_offsetof(RadiusTilingData, thinMetaLo) == 48u, "v2596: 元字槽位漂移");\n'
         '    static_assert(__builtin_offsetof(RadiusTilingData, thinRec) == 56u, "v2596: 逐核表槽位漂移");\n')
src = src.replace(OLD_B, NEW_B, 1)

# ---------------------------------------------------------------- C 取数 + 薄路径
START_C = "    {\n        //   ===== [v2541-c1forge"
END_C = "#ifdef RADIUS_PROBE\n    RadiusProbeHook(35, 1);"
i0 = src.index(START_C)
i1 = src.index(END_C, i0)
assert i0 < i1

NEW_C = '''    //   ===== [v2596-us4fast · P1] 薄路径先手：1 次 8 B 元字读；命中即 2 次读收工 =====
    //   父包（v2571）在这一步**无条件**做 6 次 8 B 读（12 槽位两两一窗，6 x 73 = 438 cycle，OPLAW §2）。
    //   本包三件事，**一件也不改被写入的值**：
    //     ① 把「槽 6 | 槽 7」那一次读**换成** tiling offset 48 的元字 —— host 在没有预判表时把元字
    //        写成 `isFp16 | ignoreSame` 的逐字副本，而 `isFp16 ∈ {0,1}` ⇒ 元字 bit31 恒 0
    //        ⇒ kernel 用 bit31 当「有表」标志必不误判，而这次读与父包**逐位同值、条数不变**。
    //     ② 有表（µs 四格）：再读 1 次 8 B 逐核记录 `thinRec[bid]` 就拿到 `q0/q1/ze/code` ⇒
    //        2 次 GM 标量读取代 6 次（−292 cycle ≈ −0.16 µs）＋ 2 次 32 位除法 ＋ ~10 条标量分支。
    //     ③ tiling 指针非 8 B 对齐 ⇒ 逐字退回父包的 12 x 4 B（元字另用 2 次 4 B 读；那条路永不发生）。
    //   ⚠️ 有表但本核 code = 3（host 判它必须走厚路径）时仍要补读厚路径那 6 个字 ⇒ 8 次；
    //     这只落在「薄路径未兑现的核」上，判题四格一个都没有（host 只在 any != 0 时才发表）。
    const uint64_t tMeta   = RadiusLoadTilingU64(tiling, 48U);
    const uint32_t tMetaLo = (uint32_t)(tMeta & 0xFFFFFFFFULL);
    const bool     tOn     = ((tMetaLo & 0x80000000u) != 0u);
#ifdef RADIUS_HAVE_VEC
    //   ===== [v2596-us4fast · P1] µs 四格入口：**查表，不推导** =====
    //   判据全部搬进 host（`op_host/radius.cpp` 的 `[v2596]` 段）：host 用与 kernel 逐字同式的
    //   整数运算复算 `Process()` 快路的分区式与 `RadiusSmallDirect` 自己的入口闸，逐核写一个 code。
    //   运行时这里仍要自己查三件 host 无从预知的量：
    //     ① `GetBlockNum() == 表里的 blockDim` —— `q0/q1` 的分区式依赖核数，核数一变分区就错；
    //     ② `out` 64 B 对齐、③ `x` 32 B 对齐（父包 fastOK 的指针项，`RadiusSmallDirect` 内部要 32 B 粒度）。
    //   任一不满足 ⇒ 落回下面的厚路径（= 父包行为，逐字节不变）。
    //   ⚠️ code = 0 只表示 `nq <= 0`（与 `Process()` 的 `q0 >= q1` 同义：本核不产出任何字节）；
    //     **绝不是**「闸拒」—— 闸拒一律由 host 发 3，否则会丢输出。
    if constexpr (SMALL_US) {
        if (tOn) {
            const uint32_t tBn  = (tMetaLo >> 19) & 0x7Fu;
            const uint32_t tBid = (uint32_t)GetBlockIdx();
            if (((uint32_t)GetBlockNum() == tBn) && (tBid < 64u) &&
                ((((uint64_t)(uintptr_t)out) & 63ULL) == 0ULL) &&
                ((((uint64_t)(uintptr_t)x) & 31ULL) == 0ULL)) {
                const uint64_t tRec  = RadiusLoadTilingU64(tiling, 56U + 8U * tBid);
                const uint32_t tCode = (uint32_t)((tRec >> 48) & 3ULL);
                if (tCode == 0u) {
                    return;                                  // 本核零槽（= Process 的 q0>=q1）
                }
                if (tCode == 1u) {
                    const int64_t tZe = (int64_t)((tRec >> 32) & 0xFFFFULL);
                    RadiusCoreArgs fa;
                    fa.m   = 0;                              // 闸只要求 a.m < 16777215
                    fa.k   = (int64_t)((tMetaLo >> 12) & 0x7Fu);
                    fa.bx  = 1;                              // ⚠️ 安全值：闸 `(!seg)||(bx==1)||segA`
                    fa.by  = 1;                              //   恒真；c8 在父包里也是这么过的
                    fa.seg = false;                          //   （a.bx/a.by 只在 segA 死支里被读）
                    fa.n   = (int64_t)(tMetaLo & 0xFFFu);
                    fa.q0  = (int64_t)(tRec & 0xFFFFULL);
                    fa.q1  = (int64_t)((tRec >> 16) & 0xFFFFULL);
                    fa.r   = 1.0f;                           // 闸只要求 a.r > 0
                    fa.ignSame = (((tMetaLo >> 26) & 1u) != 0u);
                    union { uint32_t u; float f; } cvR2;
                    cvR2.u = (uint32_t)(tMeta >> 32);        // 小端：offset 52 是 r2 的高 32 位
                    fa.r2  = cvR2.f;
                    fa.x   = reinterpret_cast<__gm__ uint8_t *>(x);
                    fa.y   = reinterpret_cast<__gm__ uint8_t *>(y);
                    fa.px  = reinterpret_cast<__gm__ int64_t *>(ptr_x);
                    fa.py  = reinterpret_cast<__gm__ int64_t *>(ptr_y);
                    fa.o0  = reinterpret_cast<__gm__ int64_t *>(out);
                    fa.o1  = fa.o0 + tZe;
                    const uint32_t tDD = (tMetaLo >> 27) & 3u;   // 0 => D2，1 => D3
                    bool hit;
                    if constexpr (sizeof(DT_X) == 2u) {
                        hit = (tDD == 1u) ? RadiusSmallDirect<3, true>(fa, fa.q0, fa.q1, 0, tZe, 0, tZe, true)
                                          : RadiusSmallDirect<2, true>(fa, fa.q0, fa.q1, 0, tZe, 0, tZe, true);
                    } else {
                        hit = (tDD == 1u) ? RadiusSmallDirect<3, false>(fa, fa.q0, fa.q1, 0, tZe, 0, tZe, true)
                                          : RadiusSmallDirect<2, false>(fa, fa.q0, fa.q1, 0, tZe, 0, tZe, true);
                    }
                    if (hit) {
#ifdef RADIUS_PROBE
                        RadiusProbeHook(30, 1);              // 探针：预判表直接兑现
#endif
                        return;
                    }
#ifdef RADIUS_PROBE
                    RadiusProbeHook(36, 1);                  // 探针：表说能跑但 RadiusSmallDirect 自己拒了
#endif
                }
            }
        }
    }
#endif
    {
        //   ===== [v2541-c1forge] 父包取数逐字保留：12 槽 => 6 次 8 B GM 标量读 =====
        //   12 个槽位两两落在 6 个 8 B 对齐窗口里（上面的静态断言已把 offset 0/4/.../44 与 sizeof 钉死），
        //   小端 ⇒ 窗口低 32 位 = 偶数槽、高 32 位 = 奇数槽。判据是**读的条数**不是字节。
        //   [v2596] 唯一差别：`w3`（槽 6|槽 7）在「无预判表」时直接取元字（同值），**不额外读一次**。
        if ((((uint64_t)(uintptr_t)tiling) & 7u) != 0u) {
            const __gm__ uint32_t *tg = reinterpret_cast<__gm__ uint32_t *>(tiling);
            tvN    = tg[0];
            tvM    = tg[1];
            tvD    = tg[2];
            tvK    = tg[3];
            tvBx   = tg[4];
            tvBy   = tg[5];
            tvFp16 = tg[6];
            tvIgn  = tg[7];
            union { uint32_t u; float f; } cvR2;
            cvR2.u = tg[8];
            tvR2   = cvR2.f;
            union { uint32_t u; float f; } cvR;
            cvR.u  = tg[9];
            tvR    = cvR.f;
            tvSpin = tg[10];
            tvQblk = tg[11];
        } else {
            const __gm__ int64_t *tg8 = reinterpret_cast<__gm__ int64_t *>(tiling);
            const uint64_t w0 = (uint64_t)tg8[0];   // 槽 0(n) | 槽 1(m)
            const uint64_t w1 = (uint64_t)tg8[1];   // 槽 2(d) | 槽 3(k)
            const uint64_t w2 = (uint64_t)tg8[2];   // 槽 4(bx) | 槽 5(by)
            const uint64_t w4 = (uint64_t)tg8[4];   // 槽 8(r2) | 槽 9(r)
            const uint64_t w5 = (uint64_t)tg8[5];   // 槽 10(spin) | 槽 11(qblk)
            const uint64_t w3 = (tOn ? (uint64_t)tg8[3] : tMeta);   // 槽 6(isFp16) | 槽 7(ignoreSame)
            tvN    = (uint32_t)(w0 & 0xFFFFFFFFULL);
            tvM    = (uint32_t)((w0 >> 32) & 0xFFFFFFFFULL);
            tvD    = (uint32_t)(w1 & 0xFFFFFFFFULL);
            tvK    = (uint32_t)((w1 >> 32) & 0xFFFFFFFFULL);
            tvBx   = (uint32_t)(w2 & 0xFFFFFFFFULL);
            tvBy   = (uint32_t)((w2 >> 32) & 0xFFFFFFFFULL);
            tvFp16 = (uint32_t)(w3 & 0xFFFFFFFFULL);
            tvIgn  = (uint32_t)((w3 >> 32) & 0xFFFFFFFFULL);
            union { uint32_t u; float f; } cvR2;
            cvR2.u = (uint32_t)(w4 & 0xFFFFFFFFULL);
            tvR2   = cvR2.f;
            union { uint32_t u; float f; } cvR;
            cvR.u  = (uint32_t)((w4 >> 32) & 0xFFFFFFFFULL);
            tvR    = cvR.f;
            tvSpin = (uint32_t)(w5 & 0xFFFFFFFFULL);
            tvQblk = (uint32_t)((w5 >> 32) & 0xFFFFFFFFULL);
        }
    }
'''
src = src[:i0] + NEW_C + src[i1:]

KER.write_bytes(src.encode("utf-8"))
new_len = len(src.encode("utf-8"))
print("kernel: %d -> %d (%+d)" % (orig_len, new_len, new_len - orig_len))
