# -*- coding: utf-8 -*-
"""生成 ops/radius/v338-seggm/：把 v328 的 seg 臂主循环换成 CompareScalar + GatherMask。

相对 v328-vecgate-fp16 的**唯二**改动：
  A. 新增 `RadiusVecSegScan` / `RadiusVecSegBlk`（插在 `#endif  // RADIUS_HAVE_VEC` 之前，
     即紧接 fp16 门控臂之后）；
  B. `RadiusRunRange` 的逐查询调用点加一个分支：fp32 + seg + probe + n>=256 + xbe>xb ⇒ 走新函数。

其余（op_host / 两个 tiling 头 / fp16 臂 / !seg 向量臂 / [CORE-BEGIN]..[CORE-END] 标量路径）逐字节不动。
脚本对每处锚点做命中数断言：命中 1 次才写，否则抛错且不落盘。
"""
import io
import os
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16')
DST = os.path.join(ROOT, 'ops', 'radius', 'v338-seggm')

NEWFN = r'''// ======== [v338] seg 臂：CompareScalar + GatherMask（官方 DrivingSDK PR#1204 路线，fp32 专用） ========
// 为什么（唯一变量）：`seg` 四格现在**纯标量** —— 每查询 2n 个点、每个点一次 GM 标量读 + 一次
//   `d2 <= r2` 比较 + 一次分支。官方同语义的循环（radius-official L141–169）**零标量复核**：
//   `Adds`×2 + `Mul`×2 + `Add` → `CompareScalar` 出位压缩掩码 → `GatherMask` 就地压紧 → `selectCnt`。
//   本发把那套搬进 `seg` 臂的主循环；其余所有格（fp16 全族、!seg 两臂、标量兜底）一个字节不动。
//
// 语义锚点 = `RadiusScanQuery` 的 v313 三区（本文件 L235–268），**逐行反读**：
//   R1 `[xb, xbe)`              只数命中数 c，不写                （L240–244）
//   ch = min(c, k)                                              （L245）
//   R2 `[0, n)`                 写前 ch 个命中（全局升序）        （L247–254）
//   R3 `[xbe, n)` ++ R4 `[0, xb)`  继续写直到 k                  （L256–268）
//   关系：R1 ⊎ R3 ⊎ R4 恰好是 `[0, n)` 的一次划分 ⇒ R1+R3+R4 = n，R2 = 再一遍全数组
//   ⇒ **每查询点测试量 = 2n**（官方是 1n；这是语义代价，不是实现浪费）。
// 官方分工照抄：算 d2 用 64 对齐长度（`CompareScalar` 的 256 B 硬要求，官方 L15/L116 注释），
//   消费掩码用**精确**长度（官方 L157 第 5 参 = `numBatchPointsX` 而非 AlignedX）。
constexpr int64_t VEC_SCH = 1024;   // 段扫描块宽（本函数自己的 UB 布局，与 VEC_CH 无关）
constexpr int64_t VEC_SA  = 64;     // CompareScalar 的 256 B 对齐单位 = 64 个 fp32

// 一个块 [s, e) 的向量段：算 d2 → 掩码 → (ignSame 清位) → GatherMask → 落前 min(sel,need) 个槽。
// 出参 `sel` = 本块命中数；`cnt` 就地推进（写满 need 就停）。
template <int DD>
__aicore__ inline void RadiusVecSegBlk(const RadiusCoreArgs &a, int64_t i,
                                       int64_t s, int64_t e,
                                       float y0, float y1, float y2,
                                       int64_t slot, int64_t need,
                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1,
                                       LocalTensor<float> &raw, const LocalTensor<uint32_t> &idx,
                                       LocalTensor<float> &c0, LocalTensor<float> &c1,
                                       LocalTensor<float> &c2, LocalTensor<float> &d2,
                                       LocalTensor<float> &tt, LocalTensor<uint8_t> &mk,
                                       LocalTensor<int32_t> &ix,
                                       int64_t &sel, int64_t &cnt) {
    sel = 0;
    const int64_t len = e - s;
    if (len <= 0) { return; }
    const uint32_t al = (uint32_t)(((len + VEC_SA - 1) / VEC_SA) * VEC_SA);   // 256 B 对齐长度
    const uint32_t nf8 = (uint32_t)(((len * DD) + 7) & ~7LL);                  // DataCopy 的 32 B 粒度
    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);
    DataCopy(raw, gx[(uint32_t)(s * DD)], nf8);
    SetFlag<HardEvent::MTE2_V>(0);
    WaitFlag<HardEvent::MTE2_V>(0);
    // 平面先整段填 VEC_FAR，`Gather` 只覆盖 [0,len) ⇒ 尾部 [len,al) 保持 VEC_FAR
    //   ⇒ `Adds` 后 ≈1e30、平方溢出成 inf ⇒ `inf <= r2` 恒假 ⇒ 尾部就是官方说的"不可命中值"。
    Duplicate(c0, VEC_FAR, al);
    Duplicate(c1, VEC_FAR, al);
    if (DD == 3) { Duplicate(c2, VEC_FAR, al); }
    PipeBarrier<PIPE_V>();
    Gather(c0, raw, idx, 0u, (uint32_t)len);      // 第 0 分量（基址 0 B）
    Gather(c1, raw, idx, 4u, (uint32_t)len);      // 第 1 分量（基址 4 B）
    if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)len); }
    PipeBarrier<PIPE_V>();
    SetFlag<HardEvent::V_MTE2>(0);                // WAR：下一块的 DataCopy 不得覆盖 raw
    WaitFlag<HardEvent::V_MTE2>(0);
    // ---- 官方 L144–150 的那 5 遍，长度 = al（对齐）----
    Adds(d2, c0, -y0, al);
    Mul(d2, d2, d2, al);
    Adds(tt, c1, -y1, al);
    Mul(tt, tt, tt, al);
    Add(d2, d2, tt, al);
    if (DD == 3) {
        Adds(tt, c2, -y2, al);
        Mul(tt, tt, tt, al);
        Add(d2, d2, tt, al);
    }
    PipeBarrier<PIPE_V>();
    // 官方 L152 用 `CMPMODE::LT`；我们的契约是 `d2 <= r*r` ⇒ `LE`
    //   （`CMPMODE::LE` 有间接一手先例：`Compare<float,uint8_t,false>(..., CMPMODE::LE, ...)`）。
    CompareScalar(mk, d2, a.r2, CMPMODE::LE, al);
    // ignore_same_index：**不碰掩码位**。位序（LSB/MSB-first）只有间接一手证据，不拿它赌：
    //   改成读回**同一个 d2 值**做**同一次 ≤ 比较** —— "第 (i-s) 号元素在不在掩码里"这个判断
    //   与掩码位序无关，而代价是每查询至多 1 次 UB 读（只有一个块会包含 i）。
    bool selfIn = false;
    if (a.ignSame) {
        const int64_t rel = i - s;
        if (rel >= 0 && rel < len) { selfIn = (d2.GetValue((uint32_t)rel) <= a.r2); }
    }
    PipeBarrier<PIPE_ALL>();                      // 标量读 UB（官方 L160 同位用 PIPE_ALL）
    CreateVecIndex(ix, (int32_t)s, al);           // 绝对下标（官方 L156 用批内基址，同理）
    PipeBarrier<PIPE_V>();
    uint64_t selv = 0;
    GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)len, {1, 1, 0, 0}, selv);
    // selectCnt 由标量单元读回 ⇒ 与官方 L160 同位：PIPE_ALL（自发自收不会漏，官方怎么写就怎么写）
    PipeBarrier<PIPE_ALL>();
    sel = (int64_t)selv - (selfIn ? 1 : 0);       // 有效命中数（已剔除 j==i）
    if (need > 0 && selv > 0) {
        // 压紧后的表里**仍然含** i（掩码没动）⇒ 写的时候跳过它；多给 1 个读额度。
        //   界用**相对余量 room**（`need` 是相对的，`cnt` 是绝对的 —— 拿两者直接比少写）。
        int64_t room = need;
        int64_t take = (int64_t)selv;
        if (take > room + 1) { take = room + 1; }
        for (int64_t t = 0; t < take && room > 0; ++t) {
            const int64_t v = (int64_t)ix.GetValue((uint32_t)t);
            if (selfIn && v == i) { continue; }
            RadiusPut(a.o0, a.o1, slot + cnt, i, v, a0, b0, a1, b1);
            ++cnt; --room;
        }
    }
}

// 一条查询的三区循环（写侧与 `RadiusScanQuery` 逐槽同序；只换"怎么算命中"）。
template <int DD>
__aicore__ inline void RadiusVecSegScan(const RadiusCoreArgs &a, int64_t i,
                                        int64_t xb, int64_t xbe,
                                        float y0, float y1, float y2,
                                        int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t k = a.k;
    const int64_t n = a.n;
    const int64_t slot = i * k;
    int64_t cnt = 0;
    // C3：r <= 0 ⇒ 无命中（与标量 L236 同一个判据）⇒ 全槽 (-1,-1)
    if (!(a.r > 0.0f || a.r2 > 0.0f)) {
        for (int64_t c = 0; c < k; ++c) {
            RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
        }
        return;
    }
    // ---- UB（本函数独占；不与门控臂同时使用同一批偏移）----
    uint32_t cur = 0;
    const uint32_t oRaw = cur; cur += (uint32_t)(VEC_SCH * DD * 4);
    const uint32_t oIdx = cur; cur += (uint32_t)(VEC_SCH * 4);
    const uint32_t oC0  = cur; cur += (uint32_t)(VEC_SCH * 4);
    const uint32_t oC1  = cur; cur += (uint32_t)(VEC_SCH * 4);
    const uint32_t oC2  = cur; cur += (uint32_t)(VEC_SCH * 4);
    const uint32_t oD2  = cur; cur += (uint32_t)(VEC_SCH * 4);
    const uint32_t oTT  = cur; cur += (uint32_t)(VEC_SCH * 4);
    const uint32_t oMK  = cur; cur += (uint32_t)VEC_SCH;          // 1 bit/元素 ⇒ ≤128 B，按 1024 B 留足
    const uint32_t oIX  = cur; cur += (uint32_t)(VEC_SCH * 4);
    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_SCH * DD));
    LocalTensor<uint32_t> idx(TPosition::VECCALC, oIdx, (uint32_t)VEC_SCH);
    LocalTensor<float>    c0(TPosition::VECCALC, oC0, (uint32_t)VEC_SCH);
    LocalTensor<float>    c1(TPosition::VECCALC, oC1, (uint32_t)VEC_SCH);
    LocalTensor<float>    c2(TPosition::VECCALC, oC2, (uint32_t)VEC_SCH);
    LocalTensor<float>    d2(TPosition::VECCALC, oD2, (uint32_t)VEC_SCH);
    LocalTensor<float>    tt(TPosition::VECCALC, oTT, (uint32_t)VEC_SCH);
    LocalTensor<uint8_t>  mk(TPosition::VECCALC, oMK, (uint32_t)VEC_SCH);
    LocalTensor<int32_t>  ix(TPosition::VECCALC, oIX, (uint32_t)VEC_SCH);
    for (uint32_t e = 0; e < (uint32_t)VEC_SCH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();
    int64_t dummy = 0;
    int64_t selc  = 0;
    // R1 `[xb, xbe)`：只数（L240–244）。c 只经 `ch = min(c,k)` 进写法 ⇒ 数到 k 即可停。
    for (int64_t s = xb; s < xbe && selc < k; s += VEC_SCH) {
        const int64_t e = ((xbe - s) < VEC_SCH) ? xbe : (s + VEC_SCH);
        int64_t sel = 0;
        RadiusVecSegBlk<DD>(a, i, s, e, y0, y1, y2, slot, 0, a0, b0, a1, b1,
                            raw, idx, c0, c1, c2, d2, tt, mk, ix, sel, dummy);
        selc += sel;
    }
    const int64_t ch = (selc < k) ? selc : k;
    // R2 `[0, n)`：写前 ch 个（L247–254）
    for (int64_t s = 0; s < n && cnt < ch; s += VEC_SCH) {
        const int64_t e = ((n - s) < VEC_SCH) ? n : (s + VEC_SCH);
        int64_t sel = 0;
        RadiusVecSegBlk<DD>(a, i, s, e, y0, y1, y2, slot, ch - cnt, a0, b0, a1, b1,
                            raw, idx, c0, c1, c2, d2, tt, mk, ix, sel, cnt);
    }
    // R3 `[xbe, n)`（L256–264）⇒ R4 `[0, xb)`（L256/L268 的第二遍）
    for (int64_t s = xbe; s < n && cnt < k; s += VEC_SCH) {
        const int64_t e = ((n - s) < VEC_SCH) ? n : (s + VEC_SCH);
        int64_t sel = 0;
        RadiusVecSegBlk<DD>(a, i, s, e, y0, y1, y2, slot, k - cnt, a0, b0, a1, b1,
                            raw, idx, c0, c1, c2, d2, tt, mk, ix, sel, cnt);
    }
    for (int64_t s = 0; s < xb && cnt < k; s += VEC_SCH) {
        const int64_t e = ((xb - s) < VEC_SCH) ? xb : (s + VEC_SCH);
        int64_t sel = 0;
        RadiusVecSegBlk<DD>(a, i, s, e, y0, y1, y2, slot, k - cnt, a0, b0, a1, b1,
                            raw, idx, c0, c1, c2, d2, tt, mk, ix, sel, cnt);
    }
    // 空槽统一 (-1,-1)（与 L338–340 同一写法）
    for (int64_t c = cnt; c < k; ++c) {
        RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
    }
}

'''

CALL_OLD = '''        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);'''

CALL_NEW = '''#ifdef RADIUS_HAVE_VEC
        // [v338] fp32 的多批格（seg）且探针口开着 ⇒ 走 CompareScalar + GatherMask 三区扫描。
        //   门控 = 标量 v313 判据的**等价条件**（L235 `v313 = probe && xbe > xb && n > 0`）；
        //   `xbe == xb`（空 x 批）时**不进**本路径 ⇒ 与标量走同一支 v307 环绕扫描，逐槽同序。
        if (!FP16 && a.seg && a.probe && a.n >= 256 && xbe > xb) {
            RadiusVecSegScan<DD>(a, i, xb, xbe, y0, y1, y2, a0, b0, a1, b1);
            continue;
        }
#endif
        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);'''


def main():
    src = io.open(os.path.join(SRC, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read()
    assert '\r\n' not in src, 'v328 kernel 里有 CRLF'
    assert src.count(CALL_OLD) == 1, '调用点命中 %d 次（要求 1）' % src.count(CALL_OLD)
    # 插到**第一个** `#endif  // RADIUS_HAVE_VEC`（= 向量臂结束处）
    endmark = '#endif  // RADIUS_HAVE_VEC'
    i0 = src.index(endmark)
    assert src.count(endmark) == 2
    out = src[:i0] + NEWFN + src[i0:]
    assert out.count(CALL_OLD) == 1
    out = out.replace(CALL_OLD, CALL_NEW)

    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with io.open(p, 'wb') as f:
        f.write(out.encode('utf-8'))
    b = io.open(p, 'rb').read()
    import hashlib
    print('kernel %d B  md5 %s  lines %d  crlf %d'
          % (len(b), hashlib.md5(b).hexdigest().upper(), out.count('\n'), b.count(b'\r\n')))
    print('v328 kernel %d B' % len(src.encode('utf-8')))
    print('DELTA +%d B' % (len(b) - len(src.encode('utf-8'))))


if __name__ == '__main__':
    main()
