import io

P = r'ops\radius\v2157-c6-csr-optc\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
n0 = len(s.encode('utf-8'))

# ---- A: `rowB` 量化 + 周期掩码整块删除（o0 也改逐行写 ⇒ 两者都不再需要）----
OLD = '''    if (rowB > 64) { rowB = 64; }        // [v2051] 记账栈数组上界（`kk8 >= 32` ⇒ 实际上 <= 64，恒不触发）
    //   [v2157 · KEYFIX2] `!kW` 档 `qa == 1` ⇒ 下面这行是 no-op（c3/c4/c5 指令序列不变）；
    //   `kW` 档批起点必须是 `qa` 的整倍数，否则 `o0` 批量写的基址 `(q0+tb)*kk*8` 不落 32 B。
    rowB = (rowB / qa) * qa; if (rowB < qa) { rowB = qa; }
    if (kW) {
        //   [v2157 · KEYFIX2] 周期掩码（`rst` 个槽里只保留前 `kk` 个）——上一版把它放在垫存区回读里，
        //   垫存区删除后，只剩 `o0` 批量写需要它把 `nb*rst` 压成 `nb*kk`。
        int32_t nwp = 1;
        {
            int32_t ga = rst, gb = 32;
            while (gb != 0) { const int32_t gt = ga % gb; ga = gb; gb = gt; }
            nwp = rst / (ga > 0 ? ga : 1);
        }
        int32_t pat[8]; pat[0] = 0; pat[1] = 0; pat[2] = 0; pat[3] = 0;
        pat[4] = 0; pat[5] = 0; pat[6] = 0; pat[7] = 0;
        for (int32_t p = 0; p < nwp * 32; ++p) {
            if ((p % rst) < (int32_t)kk) {
                pat[p >> 5] |= (int32_t)(1u << (uint32_t)(V352_LSB ? (p & 31) : (31 - (p & 31))));
            }
        }
        LocalTensor<int32_t> mw = u.msk.template ReinterpretCast<int32_t>();
        for (int32_t t = 0; t < ((rowB * rst + 31) >> 5); ++t) { mw.SetValue((uint32_t)t, pat[t % nwp]); }
        PipeBarrier<PIPE_ALL>();
    }
'''
NEW = '''    if (rowB > 64) { rowB = 64; }        // [v2051] 记账栈数组上界（`kk8 >= 32` ⇒ 实际上 <= 64，恒不触发）
    //   [v2157 · KEYFIX3] 周期掩码 / `(rowB/qa)*qa` 量化 **都随 o0 批量写一起删除**：
    //   `o0` 也改成逐行按 id 写（`RadiusRow64Out`），不再有「批首址要对齐」这回事。
    //   注：`kk8`（= `rst`，`!kW` 时 = `k`）恒为 8 的整数倍 ⇒ `kk8*8 % 64 == 0` ⇒ `o0` 每行基址天然
    //   64 B 对齐，逐行写永远是纯 DMA（`hd == kk`，零标量尾巴）。
'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

# ---- B: `kW` 不走 vecOut0（它把行号写成「排序位置」，`kW` 必须写 id）----
OLD = '''    const bool vecOut0 = (rowB * kk8 <= 2048);'''
NEW = '''    //   [v2157 · KEYFIX3] `kW` 禁用 vecOut0：那条链把行号 `qifB` 取成「排序位置 `q0+tb+r2`」，
    //   而 `out` 两个面都是**按查询 id** 索引的（见下面 A/B 差异）。`kW` 改走逐行标量构行 + 逐行写。
    const bool vecOut0 = (rowB * kk8 <= 2048) && (!kW);'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

# ---- C: 每批把「位置 -> id」表读进 u.qif，构行时用 id ----
OLD = '''        int32_t nb = (int32_t)nq - tb; if (nb > rowB) { nb = rowB; }
#ifdef RADIUS_PROBE
        RadiusProbeHook(3, (int32_t)nb);                    // 探针：阶段 6 每批行数
#endif
'''
NEW = '''        int32_t nb = (int32_t)nq - tb; if (nb > rowB) { nb = rowB; }
#ifdef RADIUS_PROBE
        RadiusProbeHook(3, (int32_t)nb);                    // 探针：阶段 6 每批行数
#endif
        if (kW) {
            //   [v2157 · KEYFIX3] `u.qif` = 本批的「排序位置 -> 全局查询 id」置换表（`u.qif` 容量 qblk=128 >= rowB）
            DataCopyPad(u.qif, gQJ[(uint32_t)(q0 + tb)], {1u, (uint32_t)(nb * 4), 0u, 0u, 0u}, padF);
            PipeBarrier<PIPE_ALL>();                        // MTE2 落地 → 下面 S 读 GetValue
        }
'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

OLD = '''                const int64_t qi = q0 + tb + r2;'''
NEW = '''                const int64_t qi = kW ? (int64_t)(int32_t)u.qif.GetValue((uint32_t)(tb + r2))
                                      : (q0 + tb + r2);'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

# ---- D: o0 落盘：`GatherMask` 压实批写 → 逐行按 id 写 ----
OLD = '''        if (kW) {
            uint64_t nh = 0;
            GatherMask(u.spA.template ReinterpretCast<int32_t>(), u.row32,
                       u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)(nb * rst), {1, 1, 0, 0}, nh);
            PipeBarrier<PIPE_V>();
            Cast(u.row64(), u.spA.template ReinterpretCast<int32_t>(), RoundMode::CAST_NONE,
                 (uint32_t)(nb * (int32_t)kk));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            // [v2157] 同 o1：`nb*kk*8` 未必是 32 B 的整倍数 ⇒ 走 TAILPAD
            RADIUS_TAILPAD(gO0, a.o0, (int64_t)(q0 + tb) * kk, u.row64(), nb * (int32_t)kk);
        } else {'''
NEW = '''        if (kW) {
            //   [v2157 · KEYFIX3] `o0` 与 `o1` 同一口径：逐行按 **查询 id** 落到 `o0 + id*kk`。
            //   旧的「`GatherMask` 压实成 `nb*kk` 紧行 + 按排序位置 `(q0+tb)*kk` 连续写」把行号当成了
            //   排序位置 ⇒ `qif` 不是恒等置换时整片行错位（本地 `g3-n512` 首次暴露：`o1` 全对、`o0` 的
            //   `cnt` 直方图与 A 完全同构但错位，例如 A 行 7 = [7,7,7] vs B = [7,7,-1]）。
            Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            RadiusRowWriteG0(gO0, a.o0, u.qif, u.row64(), tb, nb, (int32_t)kk, (int32_t)kk8);
        } else {'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

# ---- E: 新助手 `RadiusRowWriteG0`（不能加第 6 个 noinline ⇒ 只写 inline）----
OLD = '''template <int DD, bool FP16, class SyncFn>
__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR'''
NEW = '''//   [v2157 · KEYFIX3] `o0` 逐行落盘：第 `r2` 行内容在 `src[r2*kk8 ...]`，落点是 `o0 + id(r2)*kk`。
//   `o0` 恒 64 B 对齐 且 `kk8 % 8 == 0` ⇒ 每行字节偏移都是 64 B 的整倍数 ⇒ `RadiusRow64Out` 走纯 DMA 分支。
__aicore__ inline void RadiusRowWriteG0(const GlobalTensor<int64_t> &gt, __gm__ int64_t *gp,
                                        const LocalTensor<float> &qif, const LocalTensor<int64_t> &src,
                                        int32_t tb, int32_t nb, int32_t kk, int32_t kk8) {
    for (int32_t r2 = 0; r2 < nb; ++r2) {
        const int64_t rid = (int64_t)(int32_t)qif.GetValue((uint32_t)(tb + r2));
        RadiusRow64Out(gt, gp, rid * (int64_t)kk, src[(uint32_t)(r2 * kk8)], kk);
    }
}

template <int DD, bool FP16, class SyncFn>
__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok', n0, '->', len(s.encode('utf-8')))
