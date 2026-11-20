import io, sys

P = 'ops/radius/v383-wsink2/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

OLD_HELP = '''// ===================== [v382] 写端攒批：与归属区间取交 + 32 B 粒度安全落盘 =====================
// 语义与逐槽 `RadiusPut` 完全等价：
//   ① 只写 [alo,ahi) 内的槽（本核拥有的那段），其余一个字节不碰；
//   ② 中段（4 槽 = 32 B 对齐的部分）用一次 `DataCopyPad`，两端不足 4 槽的仍走标量 ⇒ 绝不踩 32 B 边界。
// 原语形态逐字来自第 162 炮 v372-burstsink（真机 8/8 Pass）：`DataCopyPad(g[s], u, cp)` 三参形态。
__aicore__ inline void RadiusFlushAligned(__gm__ int64_t *op, const GlobalTensor<int64_t> &og,
                                          const LocalTensor<int64_t> &ub,
                                          int64_t s, int64_t cnt, int64_t alo, int64_t ahi) {
    int64_t lo = s;
    int64_t hi = s + cnt;
    if (lo < alo) { lo = alo; }
    if (hi > ahi) { hi = ahi; }
    if (hi <= lo) { return; }
    int64_t lo4 = (lo + 3) & ~(int64_t)3;
    int64_t hi4 = hi & ~(int64_t)3;
    if (lo4 > hi) { lo4 = hi; }
    if (hi4 < lo4) { hi4 = lo4; }
    for (int64_t t = lo; t < lo4; ++t) { op[t] = ub.GetValue((uint32_t)(t - s)); }
    for (int64_t t = hi4; t < hi; ++t) { op[t] = ub.GetValue((uint32_t)(t - s)); }
    if (hi4 > lo4) {
        SetFlag<HardEvent::S_MTE3>(0);
        WaitFlag<HardEvent::S_MTE3>(0);
        DataCopyExtParams cp;
        cp.blockCount = (uint16_t)1u;
        cp.blockLen = (uint32_t)((hi4 - lo4) * 8);
        cp.srcStride = 0u;
        cp.dstStride = 0u;
        cp.rsv = 0u;
        DataCopyPad(og[lo4], ub[(uint32_t)(lo4 - s)], cp);
        SetFlag<HardEvent::MTE3_S>(0);
        WaitFlag<HardEvent::MTE3_S>(0);
    }
}
'''

NEW_HELP = '''// ===================== [v383] 写端攒批：32 B 对齐保底 =====================
// v382 判 Runtime Error（case 1）。病根：`DataCopyPad` 的 UB 源按 `(lo4-s)` 槽偏移，
// 当 `s%4 != 0` 时只剩 8/16/24 B 对齐 ⇒ 崩；且 `LocalTensor<int64_t>::GetValue` 从未上过真机。
// 本版铁律：**UB 源恒为 `ws*[0]`、GM 起点恒为 `s`（4 槽 = 32 B 对齐）、长度恒为 32 B 倍数。**
// 尾段不读回 UB：终点向上取整到 4 槽。多写的槽随后必被覆盖（后续块的命中写、或行尾空槽铺 -1），
// 且两次 DMA 之间都有 `MTE3_S` 等待 ⇒ 顺序确定、互不踩踏。
// 例外（`s%4!=0` / 越出本核归属 / `kk%4!=0`）一律整段回退逐槽 `RadiusPut` ⇒ 语义恒等。
// 原语形态逐字来自第 162 炮 v372-burstsink（真机 8/8 Pass）：`DataCopyPad(g[s], u, cp)` 三参形态。
__aicore__ inline void RadiusFlushChunk(GlobalTensor<int64_t> &og, LocalTensor<int64_t> &ub,
                                        int64_t lo, int64_t hi) {
    if (hi <= lo) { return; }
    SetFlag<HardEvent::S_MTE3>(0);
    WaitFlag<HardEvent::S_MTE3>(0);
    DataCopyExtParams cp;
    cp.blockCount = (uint16_t)1u;
    cp.blockLen = (uint32_t)((hi - lo) * 8);
    cp.srcStride = 0u;
    cp.dstStride = 0u;
    cp.rsv = 0u;
    DataCopyPad(og[lo], ub, cp);
    SetFlag<HardEvent::MTE3_S>(0);
    WaitFlag<HardEvent::MTE3_S>(0);
}
'''

OLD_HIT = '''                // [v382 · 本发唯一变量] 命中槽先攒进 UB，再按"与归属区间取交"一次落盘。
                //   逐槽 RadiusPut 是 2 次 8 B 标量 GM store / 槽（真机 35.6 cycle/槽，第 164 炮 K 斜率实测）；
                //   改为中间段一次 DataCopyPad 后，每 (查询×块) 只剩 2 次 DMA + ≤6 次标量补偿。
                const int64_t cs0 = cntq;
                uint32_t nst = 0u;
                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                    const int64_t g = nbase + (int64_t)sel.GetValue((uint32_t)r);
                    // [v350 · E] ignore_same_index = 取出时逐槽跳过（与 v332 标量内层逐位同口径）
                    if (!(a.ignSame && g == qbase + q)) {
                        ws0.SetValue(nst, qbase + q);
                        ws1.SetValue(nst, g);
                        ++nst;
                        ++cntq;
                    }
                }
                if (nst > 0u) {
                    const int64_t sb = (qbase + q) * kk + cs0;
                    RadiusFlushAligned(a.o0, gWS0, ws0, sb, (int64_t)nst, a0, b0);
                    RadiusFlushAligned(a.o1, gWS1, ws1, sb, (int64_t)nst, a1, b1);
                }
'''

NEW_HIT = '''                // [v383] 攒批门：整段剩余行都归本核 + 起点 4 槽对齐 + kk%4==0 才走 DMA，否则整段回退。
                const int64_t cs0 = cntq;
                const int64_t sb0 = (qbase + q) * kk + cs0;
                const int64_t re0 = (qbase + q) * kk + kk;
                const bool canB = ((kk & 3) == 0) && ((sb0 & 3) == 0)
                                  && (sb0 >= a0) && (sb0 >= a1) && (re0 <= b0) && (re0 <= b1);
                uint32_t nst = 0u;
                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                    const int64_t g = nbase + (int64_t)sel.GetValue((uint32_t)r);
                    // [v350 · E] ignore_same_index = 取出时逐槽跳过（与 v332 标量内层逐位同口径）
                    if (!(a.ignSame && g == qbase + q)) {
                        if (canB) {
                            ws0.SetValue(nst, qbase + q);
                            ws1.SetValue(nst, g);
                        } else {
                            RadiusPut(a.o0, a.o1, sb0 + (int64_t)nst, qbase + q, g, a0, b0, a1, b1);
                        }
                        ++nst;
                        ++cntq;
                    }
                }
                if (canB && nst > 0u) {
                    int64_t hi = sb0 + (int64_t)((nst + 3u) & ~(uint32_t)3);
                    if (hi > re0) { hi = re0; }
                    RadiusFlushChunk(gWS0, ws0, sb0, hi);
                    RadiusFlushChunk(gWS1, ws1, sb0, hi);
                }
'''

OLD_EMP = '''            if (cs >= kk) { continue; }
            // [v382] 空槽同样攒批：两行都填 -1，一次落盘（原来逐槽 2 次 8 B 标量写）
            const uint32_t ne = (uint32_t)(kk - cs);
            for (uint32_t t = 0u; t < ne; ++t) {
                ws0.SetValue(t, (int64_t)-1);
                ws1.SetValue(t, (int64_t)-1);
            }
            RadiusFlushAligned(a.o0, gWS0, ws0, i * kk + cs, (int64_t)ne, a0, b0);
            RadiusFlushAligned(a.o1, gWS1, ws1, i * kk + cs, (int64_t)ne, a1, b1);
'''

NEW_EMP = '''            if (cs >= kk) { continue; }
            // [v383] 空槽：起点 4 槽对齐且整段剩余行归本核时一次 DMA（终点正是行尾，天然对齐），否则逐槽。
            const int64_t se = i * kk + cs;
            const int64_t ree = i * kk + kk;
            const bool canE = ((kk & 3) == 0) && ((se & 3) == 0)
                              && (se >= a0) && (se >= a1) && (ree <= b0) && (ree <= b1);
            if (canE) {
                const uint32_t ne = (uint32_t)(kk - cs);
                for (uint32_t t = 0u; t < ne; ++t) {
                    ws0.SetValue(t, (int64_t)-1);
                    ws1.SetValue(t, (int64_t)-1);
                }
                RadiusFlushChunk(gWS0, ws0, se, ree);
                RadiusFlushChunk(gWS1, ws1, se, ree);
            } else {
                for (int64_t c = cs; c < kk; ++c) {
                    RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);
                }
            }
'''

for tag, old, new in (('HELP', OLD_HELP, NEW_HELP), ('HIT', OLD_HIT, NEW_HIT), ('EMP', OLD_EMP, NEW_EMP)):
    n = s.count(old)
    if n != 1:
        sys.exit('FAIL %s: 出现 %d 次' % (tag, n))
    s = s.replace(old, new)

assert 'RadiusFlushAligned' not in s, 'old helper still referenced'
assert 'ub.GetValue' not in s, 'GetValue still present'
io.open(P, 'w', encoding='utf-8', newline='').write(s)
print('OK 3/3 hunks applied; bytes=%d' % len(s.encode('utf-8')))
