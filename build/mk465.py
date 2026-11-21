# -*- coding: utf-8 -*-
"""mk465: v464-burstgrid -> v465-row0dma

唯一变量：row0（查询号列）从「每个命中槽一次标量 store」改成
「阶梯预铺（每条查询一次 `Muls<int32_t>`）+ 逐窗一次 `DataCopyPad`」。

槽 s 的 row0 值恒为 floor(s/kk)（空槽随后由收尾环改写成 -1），与扫描结果无关
⇒ 可以在进入 block 循环之前按本核归属区间 [a0,b0) 一次性铺完。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
OPS = os.path.join(ROOT, '..', 'ops', 'radius')
SRC = os.path.join(OPS, 'v464-burstgrid')
DST = os.path.join(OPS, 'v465-row0dma')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(p, encoding='utf-8', newline='').read()
orig_len = len(s)


def rep(old, new, tag):
    global s
    assert s.count(old) == 1, (tag, s.count(old))
    s = s.replace(old, new)


# ---------------------------------------------------------------- R1: sink + 派发
OLD_R1 = """struct RadiusGridSink {
    LocalTensor<int64_t> u0;
    LocalTensor<int64_t> u1;
    int64_t ubase;
    bool    burst;
    __aicore__ inline void Put(int64_t s, int64_t vi, int64_t vj) {
        const uint32_t t = (uint32_t)(s - ubase);
        u0.SetValue(t, vi);
        u1.SetValue(t, vj);
    }
};

// 写点派发：burst 时进 UB，否则逐字回 v431 的两条条件标量写。
template <typename ARGS>
__aicore__ inline void RadiusPut2(RadiusGridSink &sk, const ARGS &a, int64_t s, int64_t vi, int64_t vj,
                                  int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (sk.burst) {
        sk.Put(s, vi, vj);
        return;
    }
    RadiusPut(a.o0, a.o1, s, vi, vj, a0, b0, a1, b1);
}
"""

NEW_R1 = """struct RadiusGridSink {
    LocalTensor<int64_t> u1;      // [v465] 只剩 row1：row0 由阶梯预铺 DMA 落盘
    int64_t ubase;
    bool    burst;
    bool    r0done;               // [v465b] row0 是否已整段预铺过（false ⇒ 逐槽写回 v464 的行为）
    __aicore__ inline void PutR1(int64_t s, int64_t vj) {
        u1.SetValue((uint32_t)(s - ubase), vj);
    }
};

// [v465] 命中点：预铺过就**只写 row1**（row0 那段值恒为 floor(s/kk)，已在 block 循环之前整段 DMA 落盘）；
//   预铺没跑（形状不过 `r0ok` 门）就必须逐槽写 row0，否则那一格整列漏写 ⇒ 行为与 v464 逐字节同。
template <typename ARGS>
__aicore__ inline void RadiusPut2Hit(RadiusGridSink &sk, const ARGS &a, int64_t s, int64_t vi, int64_t vj,
                                     int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (!sk.r0done && s >= a0 && s < b0) { a.o0[s] = vi; }
    if (sk.burst) {
        sk.PutR1(s, vj);
        return;
    }
    if (s >= a1 && s < b1) { a.o1[s] = vj; }
}

// [v465] 空槽收尾：两行都要 (-1,-1)。row0 不在攒批缓冲里 ⇒ 直接 GM 标量写
//   （c3 每核 0~9 槽、c1/c7 每核 60 槽、c4/c5/c6 接近 0 槽 ⇒ 这笔开销可忽略）。
template <typename ARGS>
__aicore__ inline void RadiusPut2Empty(RadiusGridSink &sk, const ARGS &a, int64_t s,
                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    // row0 的 -1 **恒写**：预铺给空槽写的是查询号，必须由这里覆盖成 -1（少这一句 = 空槽全错，29 例里 10 例红）
    if (s >= a0 && s < b0) { a.o0[s] = (int64_t)-1; }
    if (sk.burst) {
        sk.PutR1(s, (int64_t)-1);
        return;
    }
    if (s >= a1 && s < b1) { a.o1[s] = (int64_t)-1; }
}
"""
rep(OLD_R1, NEW_R1, 'R1')

# ---------------------------------------------------------------- R2: UB 布局
OLD_R2 = """    enum { WSLOT = 4096 };                              // 每行攒批槽数（int64）
    enum { WCHUNK = 4096 };                             // 单次 DataCopyPad 的槽数上限（=WSLOT ⇒ 恒一次）
    const uint32_t oW0 = (ubEnd + 63u) & ~63u;
    const uint32_t oW1 = oW0 + (uint32_t)(WSLOT * 8);
    const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);
"""
NEW_R2 = """    // ===== [v465] 追加区（全部排在 ubEnd 之后，既有偏移一个不动）=================
    //   oR0  : 阶梯缓冲，R0SLOT*8 B（窗口模板；16 KB 级 DMA 与 plane 载入同量级，真机已跑过）
    //   oW0  : row1 攒批缓冲，WSLOT*8 B（v464 的两行降成一行）
    //   oPAT : 乘子 [1,0,1,0,…]，PATMAX*8 B（int64 视图写 1 ⇒ int32 视图就是 [1,0]）
    enum { R0SLOT = 2048 };
    enum { WSLOT  = 4096 };
    enum { PATMAX = 128 };                             // kk 上限
    const uint32_t oR0  = (ubEnd + 63u) & ~63u;
    const uint32_t oW0  = oR0 + (uint32_t)(R0SLOT * 8);
    const uint32_t oPAT = (oW0 + (uint32_t)(WSLOT * 8) + 63u) & ~63u;
    const uint32_t pEnd = oPAT + (uint32_t)(PATMAX * 8);
"""
rep(OLD_R2, NEW_R2, 'R2')

# ---------------------------------------------------------------- R3: 静态闸
OLD_R3 = """    // [v464] 攒批缓冲的静态闸：放不下就**只关掉攒批**（绝不因为缓冲而把整条向量臂关掉）
    const bool wOK = (wEnd <= (188u * 1024u));
    (void)wOK;
"""
NEW_R3 = """    // [v465] 静态闸（**在任何写之前**）：
    //   ① 阶梯预铺是**无条件**的（它替掉了 row0 的每槽标量写）⇒ 放不下就整条臂退回，不硬撑；
    //   ② row1 攒批是**可选**的 ⇒ 放不下只关掉它。
    if (pEnd > (188u * 1024u) || kk <= 0 || kk > (int64_t)PATMAX) { return false; }
    // [v465b] 阶梯预铺的**适用条件**（不满足就只关掉预铺 ⇒ row0 回 v464 的逐槽标量写，行为逐字节同）：
    //   ① `kk % 8 == 0`：每次 DMA 的起点槽号 × 8 与长度 × 8 都必须是 32 B 倍数；真机 8 格里只有
    //      c1（K=20）不满足 —— 它同时落「慢路 + 8 槽填充带」，正是第 218 炮 WA 的高危区 ⇒ 直接排除；
    //   ② `o0` 基址 32 B 对齐：DMA 目的基址要求（v464 的 burst 守卫里本来就有一条同样的判断）。
    const bool r0ok = (((kk & 7) == 0) && ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0));
    (void)r0ok;
    const bool wOK = (oW0 + (uint32_t)(WSLOT * 8) <= (188u * 1024u));
    (void)wOK;
"""
rep(OLD_R3, NEW_R3, 'R3')

# ---------------------------------------------------------------- R4: chunk 内 sink 构造
OLD_R4 = """        RadiusGridSink sk;
        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WSLOT);
        sk.u1 = LocalTensor<int64_t>(TPosition::VECCALC, oW1, (uint32_t)WSLOT);
        sk.ubase = sbase;
        sk.burst = bs;
"""
NEW_R4 = """        RadiusGridSink sk;
        sk.u1 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WSLOT);
        sk.ubase = sbase;
        sk.burst = bs;
        sk.r0done = r0pre;
"""
rep(OLD_R4, NEW_R4, 'R4')

# ---------------------------------------------------------------- R5: 两个写点
rep("""                        RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);""",
    """                        RadiusPut2Hit(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);""", 'R5a')
rep("""                RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);""",
    """                RadiusPut2Empty(sk, a, i * kk + c, a0, b0, a1, b1);""", 'R5b')

# ---------------------------------------------------------------- R6: flush 只落 row1（整段替换）
i0 = s.find('        // ---- [v464] chunk 攒批落 GM')
assert i0 > 0, 'flush head not found'
j0 = s.find('    }\n    return true;\n', i0)
assert j0 > i0, 'flush tail not found'
NEW_FLUSH = """        // ---- [v465] chunk 攒批落 GM：只剩 row1 一次 DataCopyPad ----
        if (sk.burst) {
            SetFlag<HardEvent::S_MTE3>(0);      // 标量写 UB 完成 -> MTE3 可读（v372 同位同形）
            WaitFlag<HardEvent::S_MTE3>(0);
            GlobalTensor<int64_t> gw1;
            gw1.SetGlobalBuffer(a.o1);
            DataCopyExtParams cp1;
            cp1.blockCount = (uint16_t)1u;
            cp1.blockLen   = (uint32_t)(nslot * 8);   // <= WSLOT*8 = 32 KB
            cp1.srcStride  = 0u;
            cp1.dstStride  = 0u;
            cp1.rsv        = 0u;
            DataCopyPad(gw1[sbase], sk.u1, cp1);
            SetFlag<HardEvent::MTE3_S>(0);      // DMA 读完 UB -> 下一个 chunk 的标量写可以开始
            WaitFlag<HardEvent::MTE3_S>(0);
        }
"""
s = s[:i0] + NEW_FLUSH + s[j0:]

# ---------------------------------------------------------------- R7: 阶梯预铺（插在 chunk 循环之前）
ANCHOR = """    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {
"""
PRE = """    // ===== [v465 · 本包唯一变量] row0（查询号列）＝阶梯预铺 + 逐窗一次 DataCopyPad =====
    //   槽 s 的 row0 值**恒为 floor(s/kk)**（空槽稍后由收尾环改写成 -1），与扫描结果完全无关
    //   ⇒ 可以在进入 block 循环之前，按本核归属区间 [a0,b0) 一次性铺完、DMA 落盘。
    //   ★ 为什么这条成立：row0 的写入原先占掉写端的一半（每槽一次 `o0[s] = i`），
    //     现在换成「每条查询一次 `Muls<int32_t>`（2*kk 个 int32）+ 每 R0SLOT 槽一次 DMA」。
    //   窗口对齐到查询边界（win = qper*kk 槽）⇒ 每个 Muls 的 count 恒为 2*kk（32 B 对齐、无尾块）。
    //   ★★ 区间必须用**本核自己的查询槽** `[qs0*kk, qs1*kk)`，**不能用 a0/b0**：
    //     a0/b0 是「写归属」窗口（`Process()` 里：快路恒 `[0,e)`、慢路按绝对 64 B 缓存行吸附并带 8 槽填充）
    //     ⇒ 跨核重叠。预铺在重叠区写的是 `floor(s/kk)`，而空槽的 `-1` 是**按查询归属**写的
    //     ⇒ 邻居的 DMA 一旦落在本核 `-1` 之后，就把 `-1` 覆盖成查询号（2026-11-21 第 218 炮实测
    //     用例 1 WA `0.9925` = 36 个元素，正好落在慢路 kk=20 的 8 槽填充带上）。
    //     v464 的 burst 之所以没这个问题：它只在 `[sbase, sbase+nslot)` 里写（守卫是包含性判断）。
    //   ★ 另外 `b0` 在单核/旧调用里是 +INF（`0x7FFFFFFFFFFFFFFF`），拿它当右端会写穿 o0
    //     （本机 shim 实测 HEAP CORRUPTION，gdb 栈顶落在 DataCopyPad）。
    bool r0pre = false;
    const int64_t e0 = a.m * kk;
    const int64_t lo = qs0 * kk;
    const int64_t hi = ((qs1 * kk) < e0) ? (qs1 * kk) : e0;
    if (r0ok && hi > lo) {
        LocalTensor<int64_t> r0(TPosition::VECCALC, oR0, (uint32_t)R0SLOT);
        LocalTensor<int64_t> p64(TPosition::VECCALC, oPAT, (uint32_t)PATMAX);
        LocalTensor<int32_t> r0i = r0.ReinterpretCast<int32_t>();
        LocalTensor<int32_t> p32 = p64.ReinterpretCast<int32_t>();
        // 乘子 [1,0,1,0,…]：int64 视图写 1 ⇒ int32 视图恰好是 [1,0]（一次，全窗口复用）
        for (int64_t t = 0; t < kk; ++t) { p64.SetValue((uint32_t)t, (int64_t)1); }
        SetFlag<HardEvent::S_V>(0);
        WaitFlag<HardEvent::S_V>(0);
        GlobalTensor<int64_t> gr0;
        gr0.SetGlobalBuffer(a.o0);
        int64_t qper = (int64_t)R0SLOT / kk;
        if (qper < 1) { qper = 1; }
        const int64_t win = qper * kk;
        for (int64_t w = (lo / kk) * kk; w < hi; w += win) {
            const int64_t qA = w / kk;
            for (int64_t t = 0; t < qper; ++t) {
                const int64_t q = qA + t;
                if (q >= a.m) { break; }                       // 防御：窗口越过 m 的部分不铺
                Muls(r0i[2 * t * kk], p32, (int32_t)q, (int32_t)(2 * kk));
            }
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            const int64_t st = (w < lo) ? lo : w;
            const int64_t en = (w + win < hi) ? (w + win) : hi;
            if (en > st) {
                DataCopyExtParams cp0;
                cp0.blockCount = (uint16_t)1u;
                cp0.blockLen   = (uint32_t)((en - st) * 8);    // <= R0SLOT*8 = 16 KB
                cp0.srcStride  = 0u;
                cp0.dstStride  = 0u;
                cp0.rsv        = 0u;
                DataCopyPad(gr0[st], r0[(st - w)], cp0);
            }
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        // ★ MTE3 → S：预铺 DMA 必须先落完，后面空槽收尾环的**标量 GM store** 才能写同一个 o0 段
        //   （两个 pipe，事件不显式同步就没有顺序保证 ⇒ 反序时 -1 会被 DMA 覆盖成查询号）。
        SetFlag<HardEvent::MTE3_S>(0);
        WaitFlag<HardEvent::MTE3_S>(0);
        r0pre = true;
    }

"""
rep(ANCHOR, PRE + ANCHOR, 'R7')

# ---------------------------------------------------------------- 头注释
rep("""// ===================== [v464 · 本包唯一变量] 写端攒批：槽值先进 UB，再按 chunk 一次 DataCopyPad =====================""",
    """// ===================== [v465 · 本包唯一变量] row0 阶梯预铺 DMA（取代每槽一次标量 store）====================""",
    'H1')

io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('wrote', p, len(s), 'bytes (v464 was', orig_len, ')')
print('kernel md5', hashlib.md5(s.encode('utf-8')).hexdigest().upper(), len(s))
