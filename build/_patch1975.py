# -*- coding: utf-8 -*-
# v1975-all8-breakthrough 装配脚本：把 v1972(base+A) 与本包唯一的 4 个模块合并。
#   只写 ops/radius/v1975-all8-breakthrough/op_kernel/radius.cpp 一个文件。
import io, sys

DST = 'ops/radius/v1975-all8-breakthrough/op_kernel/radius.cpp'
P1971 = 'ops/radius/v1971-cells-t2/op_kernel/radius.cpp'
P1970 = 'ops/radius/v1970-c6-ubdirect/op_kernel/radius.cpp'


def L(path):
    return io.open(path, encoding='utf-8', newline='').read().split('\n')


def rep(t, old, new, n=1):
    c = t.count(old)
    assert c == n, 'anchor count %d != %d for %r' % (c, n, old[:80])
    return t.replace(old, new)


src = L(DST)
b = L(P1971)
c = L(P1970)

# ============ 模块 B：RadiusCellExactFast（v1971 的 T 查询批） ============
# v1975 的旧函数体 = v1972 L1724..1784（61 行，v1942 原样）
old_b = '\n'.join(src[1723:1784])
assert 'void RadiusCellExactFast' in old_b and old_b.rstrip().endswith('}')
new_b = '\n'.join(b[1741:1938])          # v1971 L1742..1938（197 行）
assert 'void RadiusCellExactFast' in new_b
# [v1975 · B-fix] 拷贝长度 used -> al：`Adds` 的向量落盘是 32 B 粒度，`used` 不是 8 的倍数时
#   会越写 7 个槽（最后一组的最后一行越出本缓冲）；`al = 64*floor(used/64)`（8 的倍数）正好收边。
#   源尾部 [used, al) 是 UB 脏值，但 `CompareScalar` 之后的 `GatherMask` 只读前 `used` 位 ⇒ 语义不受影响。
new_b = rep(new_b, 'Adds(bp0[t*al], u.packed(0), 0.0f, (uint32_t)used);',
            'Adds(bp0[t*al], u.packed(0), 0.0f, (uint32_t)al);   // [v1975 · B-fix] 长度改 al（32 B 收边）')
new_b = rep(new_b, 'Adds(bp1[t*al], u.packed(1), 0.0f, (uint32_t)used);',
            'Adds(bp1[t*al], u.packed(1), 0.0f, (uint32_t)al);')
new_b = rep(new_b, 'Adds(bpI[t*al], u.packed(3), 0.0f, (uint32_t)used);',
            'Adds(bpI[t*al], u.packed(3), 0.0f, (uint32_t)al);')
src[1723:1784] = new_b.split('\n')
# RadiusCellGroup 的 fastOk 闸：放开 ignSame（带 r2 < 1e28 的 fail-closed 数值界）
t = '\n'.join(src)
t = rep(t, '''    //     ① `a.ignSame == 0` —— 剔除自身需要掩码 AND 或回读 `selv`，两者都超出现有真机证据面
    //        （论证见 `RadiusCellExactFast` 的「边界」段）⇒ 一律回父包原路。''',
        '''    //     ① ~~`a.ignSame == 0`~~ **[v1975 · B] 已放开** —— `ignSame == 1` 现在走
    //        `RadiusCellExactFast` 的纯向量自身剔除（`(j-i)^2` 六条满仓实证过的 op）：不回读 `selv`、
    //        不碰 `And/Select`。补偿是一条 fail-closed 的数值界 `a.r2 < 1.0e28f`：只有该分支会往 `d2`
    //        上加 `1.0e30f`，界住 `r2` 就保证「被剔除的 lane 必然落到 `r2` 之外」。''')
t = rep(t, '''    const bool fastOk = (a.ignSame == 0) && kkG > 0 && kkG <= 64 && (kkG & 7) == 0''',
        '''    const bool fastOk = kkG > 0 && kkG <= 64 && (kkG & 7) == 0
                        && (!a.ignSame || a.r2 < 1.0e28f)''')
src = t.split('\n')

# ============ 模块 D：RadiusRunSegVecF32 -> RadiusRunSegVec<DD,FP16> ============
t = '\n'.join(src)
t = rep(t, '''template <int DD>
__aicore__ inline bool RadiusRunSegVecF32(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                          int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t msk = (DD == 3) ? 7 : 3;   // 32B/(DD*4B) 下取整：D2⇒4 点、D3⇒8 点''',
        '''template <int DD, bool FP16>
__aicore__ inline bool RadiusRunSegVec(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    //   [v1975 · D] 32 B 块内含的点数：fp32 是 32/(DD*4)、fp16 是 32/(DD*2) ⇒ 8 的倍数分别取 4/8 与 8/16。
    //   校验：`nbase` 恒为该倍数 ⇒ `nbase*DD*esz % 32 == 0` ⇒ `RadiusGridScan` 的点 DMA 基址 32 B 对齐。
    const int64_t msk = FP16 ? ((DD == 3) ? 15 : 7) : ((DD == 3) ? 7 : 3);''')
t = rep(t, '        if (!RadiusGridScan<DD, false>(ax, qlo, qhi, a0, b0, a1, b1)) { return false; }',
        '        if (!RadiusGridScan<DD, FP16>(ax, qlo, qhi, a0, b0, a1, b1)) { return false; }')
t = rep(t, '''    if (!FP16 && a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {
        if (RadiusRunSegVecF32<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }''',
        '''    //   [v1975 · D] v940 的 fp32-only 逐批旋转臂推广到 <DD, FP16>（与 v1965 逐字同）：
    //   fp16 的 `seg ∧ bx > 1` 隐藏形状也离开逐查询标量链。`RadiusGridScan<DD,true>` 本就被下面的
    //   fp16 臂实例化 ⇒ 代码量零增长；decline 时与基线同样落回标量链。
    if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {
        if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }''')
src = t.split('\n')

# ============ 模块 A2：投毒基址 32 B 对齐 ============
t = '\n'.join(src)
t = rep(t, '''    const uint32_t pf  = nvu;
    const uint32_t pfl = al - pf;''',
        '''    //   [v1975 · A2] 投毒基址必须 32 B 对齐：`nvu == a.n` 是**任意**整数 ⇒ `c0[nvu]` 常常不对齐
    //   （32 B 向量写粒度 ⇒ `ACL 507035` vector core exception）。向下取到 64 lane 的倍数；
    //   `[nvu, al)` 里 `Gather` 覆盖到的部分本就是真值，剩下的尾部仍是 `GRID_FAR`。
    const uint32_t pf  = (nvu / 64u) * 64u;
    const uint32_t pfl = al - pf;''')
# Seg 版（注释尾巴不同）
t = rep(t, '''    const uint32_t pf  = nvu;                          // 只毒 DMA 尾部 [n, al)
    const uint32_t pfl = al - pf;''',
        '''    //   [v1975 · A2] 同 `RadiusSmallDirect`：基址必须 64 lane 对齐（任意 `n` 时 `c0[n]` 不对齐 ⇒ ACL 507035）。
    const uint32_t pf  = (nvu / 64u) * 64u;
    const uint32_t pfl = al - pf;''')

# ============ 模块 A2b：Seg 每次重 Gather 前重新投毒 ============
t = rep(t, '''            Gather(c0, raw, uix, 0u, nvu);
            Gather(c1, raw, uix, 4u, nvu);''',
        '''            //   [v1975 · A2] 每次重 Gather 之前重投毒：`Gather` 的向量落盘按 32 B 取整，可能把
            //   `[nvu, ceil8(nvu))` 这 ≤7 槽写成 `raw` 里的脏值；重投毒保证尾块永远是 `GRID_FAR`。
            if (pfl > 0u) {
                Duplicate(c0[pf], GRID_FAR, pfl);
                Duplicate(c1[pf], GRID_FAR, pfl);
                if (DD == 3) { Duplicate(c2[pf], GRID_FAR, pfl); }
                PipeBarrier<PIPE_V>();
            }
            Gather(c0, raw, uix, 0u, nvu);
            Gather(c1, raw, uix, 4u, nvu);''')

# ============ 模块 A3：旋转表回绕段的 8 倍数基址 ============
t = rep(t, '''                const uint32_t rbc = (uint32_t)(n - rb);
                const int32_t  t8  = (int32_t)((rb + 7) & ~(int64_t)7);
                Adds(ixrs, ixs, (int32_t)(rb * (int64_t)st), al);              // 前段 [0, n-rb)  += rb*st
                Adds(ixrs[rbc], ixs[rbc], (int32_t)((rb - n) * (int64_t)st), t8);  // 后段回绕 += (rb-n)*st
                Adds(ixfr, ixf, (float)(int32_t)rb, al);
                Adds(ixfr[rbc], ixf[rbc], (float)(int32_t)(rb - n), t8);''',
        '''                const uint32_t rbc  = (uint32_t)(n - rb);          // 回绕段 [rbc, n)
                const uint32_t rbc8 = (rbc + 7u) & ~7u;            // 向量写粒度 = 8 lane（32 B）
                //   [v1975 · A3] 父包把**非 8 倍数**的基址 `ixrs[rbc]` 直接交给 `Adds` ⇒ 32 B 写粒度违规
                //   （`ACL 507035`）。改成三段，每段的基址与长度都是 8 的倍数：
                //     ① `[0, rbc8)`（基址 0）：前段 [0, rbc) 正确；多出的 [rbc, rbc8) 先写成 +rb
                //     ② 夹缝 `[rbc, rbc8)`（≤7 槽）：`SetValue` 逐槽改回 +（rb-n）
                //     ③ `[rbc8, al)`（基址 rbc8）：一律 +（rb-n）；≥ n 的槽永不进 `Gather`，值脏无所谓
                Adds(ixrs, ixs, (int32_t)(rb * (int64_t)st), (int32_t)rbc8);
                Adds(ixfr, ixf, (float)(int32_t)rb, (int32_t)rbc8);
                PipeBarrier<PIPE_V>();
                if (rbc8 > rbc) {
                    PipeBarrier<PIPE_ALL>();                       // V→S
                    for (uint32_t s = rbc; s < rbc8; ++s) {
                        const int32_t w = (int32_t)s + (int32_t)(rb - n);
                        ixrs.SetValue(s, w * st);
                        ixfr.SetValue(s, (float)w);
                    }
                    PipeBarrier<PIPE_ALL>();                       // S→V
                }
                if (rbc8 < (uint32_t)al) {
                    const int32_t rel = (int32_t)((uint32_t)al - rbc8);
                    Adds(ixrs[rbc8], ixs[rbc8], (int32_t)((rb - n) * (int64_t)st), rel);
                    Adds(ixfr[rbc8], ixf[rbc8], (float)(int32_t)(rb - n), rel);
                }''')
src = t.split('\n')

# ============ 模块 C：RadiusUbDirect（v1970 的 291 行纯插入 + 六处修正） ============
cb = '\n'.join(c[2232:2523])          # v1970 L2233..2523
assert 'bool RadiusUbDirect' in cb and cb.rstrip().endswith('}')
# C1 入口对齐闸
cb = rep(cb, '''    if (FP16) { return false; }
    // 严格单批''',
         '''    if (FP16) { return false; }
    //   [v1975 · C1] 入口对齐闸（fail-closed）：`DataCopy` 的源基址与 `DataCopyPad` 的目的基址
    //   都是向量落盘/搬运的 32 B 起点；`a.x` 由 host 保证 32 B，`o0/o1` 的整行起点必须 64 B，
    //   否则 `qg*kk` 的 8 槽步长也补不回来。两道闸都只 return false（不写一个字节）。
    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }
    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||
        ((reinterpret_cast<uint64_t>(a.o1) & 63u) != 0u)) { return false; }
    // 严格单批''')
# C2 分区粒度 64 B
cb = rep(cb, '''    // 分区对齐：qa = 4 / gcd(kk,4)，把所有核的边界统一"向上取整到 qa 的倍数"
    //   ⇒ 相邻核的窗口 [q0*kk, q1*kk) 仍逐槽拼接（ceil 单调），且两端与每组长度的槽数都是 4 的倍数
    //   ⇒ `DataCopyPad` 的基址与长度都严格 32 B 对齐（唯一例外：最后一个核被钳到 m，尾 ≤3 槽走标量）。
    const int32_t qa = ((kk32 & 3) == 0) ? 1 : (((kk32 & 1) == 0) ? 2 : 4);''',
         '''    //   [v1975 · C2] 分区粒度改成 **64 B**（8 槽）：`qa*kk` 必须是 8 的倍数，否则相邻核的
    //   `DataCopyPad` 起点只到 32 B、跨核共享 64 B 缓存行（同地址访问冲突）。
    //   qa = 8 / gcd(kk,8)：kk%8==0→1、kk%4==0→2、kk%2==0→4、奇数→8。
    const int32_t qa = ((kk32 & 7) == 0) ? 1 : (((kk32 & 3) == 0) ? 2 : (((kk32 & 1) == 0) ? 4 : 8));''')
# C3 y DMA 对齐闸 + 标量兜底
cb = rep(cb, '''        {
            GlobalTensor<float> gy;
            gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
            const uint32_t nf = (uint32_t)(((gn * DD) + 7) & ~((int64_t)7));
            DataCopy(yi, gy[(uint32_t)(qg * DD)], nf);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
        }''',
         '''        {
            //   [v1975 · C3] `DataCopy` 要求 GM 基址 32 B 对齐且长度是 8 元素倍数。
            //   `a.y` 有 host 保证，但 `qg*DD` 是 4 B 步长 ⇒ 只有 `(qg*DD)%8==0` 才能走 DMA；
            //   否则退回逐点标量填 `yi`（与标量链 `RadiusLoadPoint` 逐位同），补一道 S→V。
            const uint32_t nf = (uint32_t)(((gn * DD) + 7) & ~((int64_t)7));
            if (((reinterpret_cast<uint64_t>(a.y) & 31u) == 0u) && (((qg * DD) & 7) == 0)) {
                GlobalTensor<float> gy;
                gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
                DataCopy(yi, gy[(uint32_t)(qg * DD)], nf);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
            } else {
                for (int64_t t = 0; t < gn; ++t) {
                    float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
                    RadiusLoadPoint<2, false>(a.y, qg + t, y0, y1, y2);
                    yi.SetValue((uint32_t)(t * DD), y0);
                    yi.SetValue((uint32_t)(t * DD + 1), y1);
                }
                PipeBarrier<PIPE_ALL>();
            }
        }''')
# C4 所有向量长度 -> kpad
cb = rep(cb, 'Duplicate(tmp1, (int32_t)-1, (uint32_t)kk32);',
         'Duplicate(tmp1, (int32_t)-1, (uint32_t)kpad);   // [v1975 · C4] 长度按 8 槽收边', 2)
# C6 快路砍掉第二次 GatherMask
cb = rep(cb, '''            if (fast != 0) {
                // 快路：零 V→S、零逐命中标量。i 行 = 同一掩码再压一次常量平面。
                Duplicate(cqi, (int32_t)qi, (uint32_t)S);
                PipeBarrier<PIPE_V>();
                uint64_t sv2 = 0;
                GatherMask(tmp0, cqi, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)S, {1, 1, 0, 0}, sv2);
                PipeBarrier<PIPE_V>();
                Adds(rowJ[rof], tmp1, (int32_t)0, (uint32_t)kk32);
                Adds(rowI[rof], tmp0, (int32_t)0, (uint32_t)kk32);
                PipeBarrier<PIPE_V>();
            } else {''',
         '''            if (fast != 0) {
                // 快路：零 V→S、零逐命中标量。
                //   [v1975 · C6] 判据 `tmp1[kk-1] >= 0` 已保证**前 kk 槽全是本查询的命中**
                //   ⇒ `rowI[rof..rof+kk)` 恒等于 `qi`，不需要第二次 `GatherMask(tmp0)`：
                //   直接常量铺满 `kpad`（行内 gap 槽由 `mkp` 在压缩时丢弃，值是什么都不落盘）。
                //   删掉 `Duplicate(cqi, qi, S)` + 第二次全宽 `GatherMask` 两条 op（本组唯一速度项）。
                Adds(rowJ[rof], tmp1, (int32_t)0, (uint32_t)kpad);
                Duplicate(rowI[rof], (int32_t)qi, (uint32_t)kpad);
                PipeBarrier<PIPE_V>();
            } else {''')
# C5 Cast(V) -> DataCopyPad(MTE3) 事件对
cb = rep(cb, '''            PipeBarrier<PIPE_V>();
            {
                GlobalTensor<int64_t> g0;''',
         '''            PipeBarrier<PIPE_V>();
            //   [v1975 · C5] `Cast`(V) → `DataCopyPad`(MTE3) 必须显式事件同步：`PIPE_V` 只排 V 队列，
            //   管不到 MTE3 的搬运起点（漏掉就是读到半写的 `pk64`）。
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g0;''')
cb = rep(cb, '''            PipeBarrier<PIPE_V>();
            {
                GlobalTensor<int64_t> g1;''',
         '''            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);                       // [v1975 · C5] 同上（o1 行）
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g1;''')
# 头注释：确实来自 v1970，并列出六处修正
cb = ('''// ======== [v1975 · 模块 C] UB 直扫臂 `RadiusUbDirect`（血统 `v1970-c6-ubdirect`） ========
//
//   只接 c6 那一类：DD==2 ∧ fp32 ∧ 严格单批 ∧ !ignSame ∧ n∈[512,8192] ∧ k∈[1,32]。
//   调用点在 `RadiusRunRange` 的 `if constexpr (!SMALL_US)` 里、`RadiusQueryCells` 之后
//   （**永不在 SMALL_US 实例中** ⇒ µs 四格二进制不变）。
//
//   与 v1970 的差异只有下面六处硬件修正（每处都是真机/门禁口径下的 fail-closed 或收边）：
//     C1 入口 32 B / 64 B 对齐闸；C2 分区粒度 4 槽 → 8 槽（64 B）；
//     C3 y 分块 DMA 的对齐闸 + 标量兜底；C4 所有向量长度 kk32 → kpad（8 槽）；
//     C5 Cast(V) → DataCopyPad(MTE3) 的 V_MTE3 事件对；C6 快路删掉第二次 GatherMask。
//
''' + cb)
t = '\n'.join(src)
t = rep(t, '''
#endif  // RADIUS_HAVE_VEC

template <int DD, bool FP16, bool SMALL_US = false>
__aicore__ inline void RadiusRunRange(''',
        '\n' + cb + '\n#endif  // RADIUS_HAVE_VEC\n\ntemplate <int DD, bool FP16, bool SMALL_US = false>\n__aicore__ inline void RadiusRunRange(')

# C 调用点
t = rep(t, '''        if (a.bx == 1 && a.by == 1 && armWorth &&
            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }''',
        '''        if (a.bx == 1 && a.by == 1 && armWorth &&
            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        //   [v1975 · 模块 C] UB 直扫臂（血统 `v1970-c6-ubdirect`，六处硬件修正见函数头）。
        //   只在 `!SMALL_US`（ms 臂）里存在 ⇒ µs 四格二进制零影响；decline 就继续往下走原路。
        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }''')

# ============ 模块 A1：门口快路的 64 B 独占窗口 ============
old_a = '''    if constexpr (SMALL_US) {
        const int64_t fm = static_cast<int64_t>(tvM);
        const int64_t fk = static_cast<int64_t>(tvK);
        const int64_t fn = static_cast<int64_t>(tvN);
        const bool shapeOK = (tvSpin == 0u) &&
                             (tvN >= 64u) && (tvN <= 2048u) && (tvK > 0u) && (tvK <= 64u) &&
                             (tvD == 2u || tvD == 3u) && (tvR > 0.0f) &&
                             (tvR2 <= 3.402823466e38f) &&
                             ((reinterpret_cast<uint64_t>(x) & 31ULL) == 0ULL);
        //   写回基址闸：`k % 8 == 0` 走父包原样的**行 bulk**（行端 = `qs*kk`，`kk % 8 == 0` ⇒ 64 B 收得紧，
        //   与 v1965 逐字同）；`k % 8 != 0` 走逐查询裁剪写（GM 基址本身无对齐要求，见 `RadiusSmallEmitRow`
        //   的软律 ②；这里仍保留 32 B 一条 fail-closed 闸，宁可不进也不接未验证的相位）。
        const uint64_t outA = reinterpret_cast<uint64_t>(out);
        const bool outOK = ((tvK & 7u) == 0u) ? ((outA & 63ULL) == 0ULL) : ((outA & 31ULL) == 0ULL);
        if (shapeOK && outOK) {
            const int64_t bn = static_cast<int64_t>(GetBlockNum());
            const int64_t bid = static_cast<int64_t>(GetBlockIdx());
            if (bn > 0 && bid >= 0 && bid < bn) {
                const int64_t q0 = fm * bid / bn;
                const int64_t q1 = fm * (bid + 1) / bn;
                const int64_t nq = q1 - q0;
                if (nq <= 0) {
                    return;   // 与 Process() 快路 `q0 >= q1` 的 return 同义：本核零槽可写
                }
                const int64_t ze = fm * fk;
                if (nq * fk <= 1024) {
                    RadiusCoreArgs fa;
                    fa.m = fm;
                    fa.k = fk;
                    //   `bx == 1` 时 `px` 恒为 `[0, n]`（题面 L267/L268 钉死端点）⇒ 单批支路从不读 `px`；
                    //   `by > 1` 只通过 `seg` 影响那条守卫（`!seg || bx == 1` 已放行）⇒ 与单批语义逐槽等价。
                    fa.by = static_cast<int64_t>(tvBy);
                    fa.bx = static_cast<int64_t>(tvBx);
                    fa.seg = (tvBx > 1u || tvBy > 1u);      // 同 SetTiling 的逐字同式
                    fa.n = fn;
                    fa.q0 = q0;
                    fa.q1 = q1;
                    fa.r2 = tvR2;
                    fa.r = tvR;
                    fa.ignSame = (tvIgn != 0u);
                    fa.x = reinterpret_cast<__gm__ uint8_t *>(x);
                    fa.y = reinterpret_cast<__gm__ uint8_t *>(y);
                    fa.px = reinterpret_cast<__gm__ int64_t *>(ptr_x);
                    fa.py = reinterpret_cast<__gm__ int64_t *>(ptr_y);
                    fa.o0 = reinterpret_cast<__gm__ int64_t *>(out);
                    fa.o1 = fa.o0 + ze;
                    // probe/bhead/qblk/n0/head 走结构体默认初值（false/false/0/0/0）。
                    bool hit = false;
                    if (tvBx > 1u) {
                        // 多批：旋转起点 `px[b]` 由函数自己按 `(0, ze)` 窗口算（不经过 Process 的接缝）
                        if constexpr (sizeof(DT_X) == 2u) {
                            hit = (tvD == 3u) ? RadiusSmallDirectSeg<3, true>(fa, q0, q1, 0, ze, 0, ze)
                                              : RadiusSmallDirectSeg<2, true>(fa, q0, q1, 0, ze, 0, ze);
                        } else {
                            hit = (tvD == 3u) ? RadiusSmallDirectSeg<3, false>(fa, q0, q1, 0, ze, 0, ze)
                                              : RadiusSmallDirectSeg<2, false>(fa, q0, q1, 0, ze, 0, ze);
                        }
                    } else {
                        if constexpr (sizeof(DT_X) == 2u) {
                            hit = (tvD == 3u) ? RadiusSmallDirect<3, true>(fa, q0, q1, 0, ze, 0, ze)
                                              : RadiusSmallDirect<2, true>(fa, q0, q1, 0, ze, 0, ze);
                        } else {
                            hit = (tvD == 3u) ? RadiusSmallDirect<3, false>(fa, q0, q1, 0, ze, 0, ze)
                                              : RadiusSmallDirect<2, false>(fa, q0, q1, 0, ze, 0, ze);
                        }
                    }
                    if (hit) {
                        return;   // 快路兑现：0 次 KernelRadius 构造 / 0 次 SetTiling / 0 次接缝计算
                    }
                }
            }
        }
    }'''
new_a = '''    if constexpr (SMALL_US) {
        const int64_t fm = static_cast<int64_t>(tvM);
        const int64_t fk = static_cast<int64_t>(tvK);
        const int64_t fn = static_cast<int64_t>(tvN);
        const uint64_t xA   = reinterpret_cast<uint64_t>(x);
        const uint64_t outA = reinterpret_cast<uint64_t>(out);
        const bool shapeOK = (tvSpin == 0u) &&
                             (tvN >= 64u) && (tvN <= 2048u) && (tvK > 0u) && (tvK <= 64u) &&
                             (tvD == 2u || tvD == 3u) && (tvR > 0.0f) &&
                             (tvR2 <= 3.402823466e38f) &&
                             ((xA & 31ULL) == 0ULL);
        //   写回基址闸（与 v1972 同）：`k % 8 == 0` 走行 bulk（行端 = `qs*kk`，`kk % 8 == 0` ⇒ 64 B 收得紧）；
        //   `k % 8 != 0` 走逐查询裁剪写（`RadiusSmallEmitRow` 的 GM 基址无对齐要求），仍留一条 32 B fail-closed 闸。
        const bool outOK = ((tvK & 7u) == 0u) ? ((outA & 63ULL) == 0ULL) : ((outA & 31ULL) == 0ULL);
        if (shapeOK && outOK) {
            const int64_t bn  = static_cast<int64_t>(GetBlockNum());
            const int64_t bid = static_cast<int64_t>(GetBlockIdx());
            if (bn > 0 && bid >= 0 && bid < bn) {
                const int64_t kk  = fk;
                const int64_t ze  = fm * kk;                    // 每行槽数（= Process 的 e）
                const int64_t off = static_cast<int64_t>(outA & 63ULL);
                // ======== [v1975 · A1] 逐字复刻 `KernelRadius::Process()` 的 64 B 切分 ========
                //   v1972 的门口快路把 `k % 8 != 0` 也放进了门，却仍用 `(0, ze, 0, ze)` 窗口 ⇒
                //   每条输出行都被所有核整行重写、相邻核共享 64 B 缓存行（同地址访问冲突，且写端
                //   跨核覆盖）。这里改成"照抄 Process 的相位吸附"：两条行各自吸附到**绝对** 64 B
                //   行首，得到本核独占的 `(a0,b0)` / `(a1,b1)`，查询区间取两行槽段的并集（只多 ≤2 条）。
                //   `k % 8 == 0`（此时 `outOK` 已保证 `off == 0`）仍走原来的整行快路，逐字不动。
                bool    ok0 = false, ok1 = false;
                int64_t q0 = 0, q1 = 0, s0lo = 0, s0hi = 0, s1lo = 0, s1hi = 0;
                int64_t tq0 = 0, tq1 = 0, tb1 = 0;
                if (off == 0 && (kk & 7) == 0) {
                    q0 = fm * bid / bn;
                    q1 = fm * (bid + 1) / bn;
                    if (q0 >= q1) { return; }                   // 与 Process 快路同义：本核零槽可写
                    s0lo = 0; s0hi = ze; s1lo = 0; s1hi = ze;
                    ok0 = true;
                } else {
                    const int64_t ph0 = ((64 - off) & 63) >> 3;
                    const int64_t ph1 = (ph0 - (ze & 7)) & 7;
                    const int64_t qs0 = fm * bid / bn;
                    const int64_t qs1 = fm * (bid + 1) / bn;
                    int64_t lo0, hi0, lo1, hi1;
                    if (bid == 0) { lo0 = 0; }
                    else {
                        lo0 = qs0 * kk + ((ph0 - qs0 * kk) & 7);
                        if (lo0 > ze) { lo0 = ze; }
                    }
                    hi0 = qs1 * kk + ((ph0 - qs1 * kk) & 7);
                    if (hi0 > ze) { hi0 = ze; }
                    if (bid == bn - 1) { hi0 = ze; }
                    if (bid == 0) { lo1 = (ph1 < ze) ? ph1 : ze; }
                    else {
                        lo1 = qs0 * kk + ((ph1 - qs0 * kk) & 7);
                        if (lo1 > ze) { lo1 = ze; }
                    }
                    hi1 = qs1 * kk + ((ph1 - qs1 * kk) & 7);
                    if (hi1 > ze) { hi1 = ze; }
                    if (bid == bn - 1) { hi1 = ze; }
                    if (lo0 > hi0) { lo0 = hi0; }
                    if (lo1 > hi1) { lo1 = hi1; }
                    int64_t qa0 = 0x7FFFFFFFFFFFFFFFLL;
                    int64_t qa1 = 0;
                    if (lo0 < hi0) { qa0 = lo0 / kk; qa1 = (hi0 + kk - 1) / kk; }
                    if (lo1 < hi1) {
                        const int64_t u0 = lo1 / kk;
                        const int64_t u1 = (hi1 + kk - 1) / kk;
                        if (u0 < qa0) { qa0 = u0; }
                        if (u1 > qa1) { qa1 = u1; }
                    }
                    if (qa0 < 0) { qa0 = 0; }
                    if (qa1 > fm) { qa1 = fm; }
                    if (qa0 < qa1) {
                        q0 = qa0; q1 = qa1;
                        s0lo = lo0; s0hi = hi0; s1lo = lo1; s1hi = hi1;
                        ok0 = true;
                    }
                    // ---- 接缝行：row0 尾段与 row1 头段落在同一条 64 B 行 ⇒ 整条归最后一个核 ----
                    if (ph1 > 0 && hi0 == ze && lo0 < hi0) {
                        tb1 = (ph1 < ze) ? ph1 : ze;
                        tq0 = 0;
                        tq1 = (tb1 + kk - 1) / kk;
                        if (tq1 > fm) { tq1 = fm; }
                        ok1 = (tq1 > 0);
                    }
                    if (!ok0 && !ok1) { return; }                // 两段都空：本核不写任何槽
                }
                RadiusCoreArgs fa;
                fa.m = fm;
                fa.k = fk;
                //   `bx == 1` 时 `px` 恒为 `[0, n]`（题面 L267/L268 钉死端点）⇒ 单批支路从不读 `px`；
                //   `by > 1` 只通过 `seg` 影响那条守卫（`!seg || bx == 1` 已放行）⇒ 与单批语义逐槽等价。
                fa.by = static_cast<int64_t>(tvBy);
                fa.bx = static_cast<int64_t>(tvBx);
                fa.seg = (tvBx > 1u || tvBy > 1u);              // 同 SetTiling 的逐字同式
                fa.n = fn;
                fa.r2 = tvR2;
                fa.r = tvR;
                fa.ignSame = (tvIgn != 0u);
                fa.x = reinterpret_cast<__gm__ uint8_t *>(x);
                fa.y = reinterpret_cast<__gm__ uint8_t *>(y);
                fa.px = reinterpret_cast<__gm__ int64_t *>(ptr_x);
                fa.py = reinterpret_cast<__gm__ int64_t *>(ptr_y);
                fa.o0 = reinterpret_cast<__gm__ int64_t *>(out);
                fa.o1 = fa.o0 + ze;
                // probe/bhead/qblk/n0/head 走结构体默认初值（false/false/0/0/0）。
                //   小臂自身的容量/形状闸在函数内还有一层（`tot8 = nq*kk8 <= 1024`）；这里只挡明显
                //   过大的核，任一段 decline 就整核回落 `Process`（它按同一套窗口重写 ⇒ 逐字节同）。
                const int64_t cap = 1024;
                bool done = true, hit = false;
                if (ok0) {
                    done = false;
                    if ((q1 - q0) * fk <= cap) {
                        fa.q0 = q0; fa.q1 = q1;
                        if (fa.bx > 1) {
                            if constexpr (sizeof(DT_X) == 2u) {
                                hit = (tvD == 3u) ? RadiusSmallDirectSeg<3, true>(fa, q0, q1, s0lo, s0hi, s1lo, s1hi)
                                                  : RadiusSmallDirectSeg<2, true>(fa, q0, q1, s0lo, s0hi, s1lo, s1hi);
                            } else {
                                hit = (tvD == 3u) ? RadiusSmallDirectSeg<3, false>(fa, q0, q1, s0lo, s0hi, s1lo, s1hi)
                                                  : RadiusSmallDirectSeg<2, false>(fa, q0, q1, s0lo, s0hi, s1lo, s1hi);
                            }
                        } else {
                            if constexpr (sizeof(DT_X) == 2u) {
                                hit = (tvD == 3u) ? RadiusSmallDirect<3, true>(fa, q0, q1, s0lo, s0hi, s1lo, s1hi)
                                                  : RadiusSmallDirect<2, true>(fa, q0, q1, s0lo, s0hi, s1lo, s1hi);
                            } else {
                                hit = (tvD == 3u) ? RadiusSmallDirect<3, false>(fa, q0, q1, s0lo, s0hi, s1lo, s1hi)
                                                  : RadiusSmallDirect<2, false>(fa, q0, q1, s0lo, s0hi, s1lo, s1hi);
                            }
                        }
                        done = hit;
                    }
                }
                if (done && ok1) {
                    done = false;
                    if (tq1 * fk <= cap) {
                        fa.q0 = tq0; fa.q1 = tq1;
                        if (fa.bx > 1) {
                            if constexpr (sizeof(DT_X) == 2u) {
                                hit = (tvD == 3u) ? RadiusSmallDirectSeg<3, true>(fa, tq0, tq1, 0, 0, 0, tb1)
                                                  : RadiusSmallDirectSeg<2, true>(fa, tq0, tq1, 0, 0, 0, tb1);
                            } else {
                                hit = (tvD == 3u) ? RadiusSmallDirectSeg<3, false>(fa, tq0, tq1, 0, 0, 0, tb1)
                                                  : RadiusSmallDirectSeg<2, false>(fa, tq0, tq1, 0, 0, 0, tb1);
                            }
                        } else {
                            if constexpr (sizeof(DT_X) == 2u) {
                                hit = (tvD == 3u) ? RadiusSmallDirect<3, true>(fa, tq0, tq1, 0, 0, 0, tb1)
                                                  : RadiusSmallDirect<2, true>(fa, tq0, tq1, 0, 0, 0, tb1);
                            } else {
                                hit = (tvD == 3u) ? RadiusSmallDirect<3, false>(fa, tq0, tq1, 0, 0, 0, tb1)
                                                  : RadiusSmallDirect<2, false>(fa, tq0, tq1, 0, 0, 0, tb1);
                            }
                        }
                        done = hit;
                    }
                }
                if (done) {
                    return;   // 快路兑现：0 次 KernelRadius 构造 / 0 次 SetTiling / 0 次接缝计算
                }
            }
        }
    }'''
t = rep(t, old_a, new_a)

out = t
assert '\r' not in out, 'CR found'
io.open(DST, 'w', encoding='utf-8', newline='\n').write(out)
print('OK lines=%d bytes=%d' % (out.count('\n') + 1, len(out.encode('utf-8'))))
