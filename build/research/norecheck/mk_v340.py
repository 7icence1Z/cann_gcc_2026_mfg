# -*- coding: utf-8 -*-
"""把 v340-gridgm 的 RadiusGridScan 内层换成官方 CompareScalar + GatherMask 机制。

用法：
    python -B build/research/norecheck/mk_v340.py            # 写入
    python -B build/research/norecheck/mk_v340.py --check    # 只检查当前文件是否已是新版

替换范围：从 `template <int DD>\n__aicore__ inline bool RadiusGridScan(` 到
          `\n#endif  // RADIUS_HAVE_VEC` 之前（含旧函数整段）。
"""
import hashlib
import io
import os
import sys

PKG = os.path.join("ops", "radius", "v340-gridgm", "op_kernel", "radius.cpp")
MARK_START = "template <int DD>\n__aicore__ inline bool RadiusGridScan("
MARK_END = "\n#endif  // RADIUS_HAVE_VEC"

NEW = r'''template <int DD>
__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t NB  = (int64_t)GrdChunk<DD>::NB;
    const int64_t QM  = GRID_QMAX;
    const int64_t n   = a.n;
    const int64_t kk  = a.k;
    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);

    // ---- UB 静态布局（起点一律 64 元素 = 256 B 对齐：CompareScalar 的 count 必须 64 对齐）----
    uint32_t cur = 0u;
    const uint32_t LV_MK = (uint32_t)((((NB / 8) + 32) + 31) / 32 * 32);   // 掩码字节数（按 32 B 取整）
    const uint32_t oMK  = cur; cur = ((cur + LV_MK + 63u) & ~63u);
    const uint32_t oC0  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC1  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC2  = cur; cur = ((cur + (uint32_t)((DD == 3 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oD2  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oTT  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);   // 恒等表 ixs（两路都用）
    const uint32_t oIXB = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * 4)) + 63u) & ~63u);  // 字节偏移表 ix（仅 B 路）
    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * DD * 4)) + 63u) & ~63u);
    const uint32_t oQY0 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY1 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY2 = cur; cur = ((cur + (uint32_t)((DD == 3 ? QM : 1) * 4) + 63u) & ~63u);
    const uint32_t oQCT = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
    // 静态闸：UB 预算 196608 B。实算（伪 UB 逐字节账，g_ub_max 实测同值）：
    //   默认 0 路 DD=2 NB=4864 → 164608 B (83.7%) / DD=3 NB=3840 → 164352 B (83.6%)
    //   备选 1 路 DD=2 NB=8192 → 173248 B (88.1%) / DD=3 NB=6912 → 177024 B (90.0%)
    //   超 188 KB 直接交回门控全扫（宁可慢，不越界）；**此闸在任何写之前**。
    if (ubEnd > (188u * 1024u)) { return false; }

    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK,  LV_MK);
    LocalTensor<uint32_t> mk32(TPosition::VECCALC, oMK,  LV_MK / 4u);
    LocalTensor<float>    c0  (TPosition::VECCALC, oC0,  (uint32_t)NB);
    LocalTensor<float>    c1  (TPosition::VECCALC, oC1,  (uint32_t)NB);
    LocalTensor<float>    c2  (TPosition::VECCALC, oC2,  (uint32_t)(DD == 3 ? NB : 1));
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,  (uint32_t)NB);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,  (uint32_t)NB);
    LocalTensor<int32_t>  sel (TPosition::VECCALC, oTT,  (uint32_t)NB);   // GatherMask 落点（int32；复用 tt：不交叠 src）
    LocalTensor<int32_t>  ixs (TPosition::VECCALC, oIX,  (uint32_t)NB);   // 恒等表 ixs[e]=e（GatherMask 的 src，int32）
#if !NRC_GM_PLANE
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, (uint32_t)NB);   // 字节偏移 e*(DD*4)（Gather 用；uint32 是第 140/144 炮证过的形态）
#endif
#if !NRC_GM_PLANE
    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));
#endif
    LocalTensor<float>    qy0 (TPosition::VECCALC, oQY0, (uint32_t)QM);
    LocalTensor<float>    qy1 (TPosition::VECCALC, oQY1, (uint32_t)QM);
    LocalTensor<float>    qy2 (TPosition::VECCALC, oQY2, (uint32_t)(DD == 3 ? QM : 1));
    LocalTensor<uint32_t> qct (TPosition::VECCALC, oQCT, (uint32_t)QM);
    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);

    // ---- 探针 1：掩码位序 + selectCnt 计数口径（一次性，代价 ~10 次 API 调用）----
    //   稀疏指纹 {0,1,32,33}：字内映射若是任何"非恒等、非整字反向"的置换（例如按 (i*7)&31 打乱），
    //   都不会落进下面两条分支 ⇒ 直接交回老路（宁可慢，不错，不静默算错）。
    uint32_t gLsb = 1u;
    {
        // [v340 · 第 146 炮 Compile Error 修复] `CreateVecIndex<T>` 的 T **从 firstValue 推**，
        //   传 uint32 就炸（`cast between floating and unsigned` + `Adds<unsigned>` 静态断言）。
        //   本仓真机证据：`v344-seggm-grid` L1370 `CreateVecIndex(ix, (int32_t)s, al)` 8/8 Pass
        //   ⇒ **dst 与 firstValue 都是 int32_t**；本处只要前 64 项。
        CreateVecIndex(ixs, (int32_t)0, 64u);
        Duplicate(d2, 0.0f, 64u);
        PipeBarrier<PIPE_V>();
        d2.SetValue(0u, 1.0f);
        d2.SetValue(1u, 1.0f);
        d2.SetValue(32u, 1.0f);
        d2.SetValue(33u, 1.0f);
        PipeBarrier<PIPE_ALL>();
        CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u);
        PipeBarrier<PIPE_ALL>();
        const uint32_t w0 = mk32.GetValue(0u);
        const uint32_t w1 = mk32.GetValue(1u);
        if (w0 == 0x3u && w1 == 0x3u) {
            gLsb = 1u;                       // LSB-first（一手先例的形态）
        } else if (w0 == 0xC0000000u && w1 == 0xC0000000u) {
            gLsb = 0u;                       // 32 位字内反向
        } else {
            return false;                    // 位序不认识 ⇒ 交回老路
        }
        uint64_t pc = 0u;
        GatherMask(sel, ixs, mk32, true, 64u, {1, 1, 0, 0}, pc);
        PipeBarrier<PIPE_ALL>();
        if (pc != 4u || sel.GetValue(0u) != 0u || sel.GetValue(1u) != 1u ||
            sel.GetValue(2u) != 32u || sel.GetValue(3u) != 33u) { return false; }
        // 掩码计数口径：元素 40 命中但 maskCount = 32 ⇒ **必须压出 0 个**
        //   （若某实现把 maskCount 当成 calCount = 64，这里会读出 1）
        Duplicate(d2, 0.0f, 64u);
        PipeBarrier<PIPE_V>();
        d2.SetValue(40u, 1.0f);
        PipeBarrier<PIPE_ALL>();
        CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u);
        PipeBarrier<PIPE_ALL>();
        pc = 0u;
        GatherMask(sel, ixs, mk32, true, 32u, {1, 1, 0, 0}, pc);
        PipeBarrier<PIPE_ALL>();
        if (pc != 0u) { return false; }
    }

    // ---- 探针 2（仅 plane 模式）：strided DataCopyPad（blockLen = 4 B）的语义自检 ----
    //   A 路唯一的语义风险就是"blockLen = 4、srcStride = (DD-1)*4"到底按不按预期搬。
    //   拿前 8 个点与 GM 真值逐元素比；不一致 ⇒ **当场交回老路**（NOTES §7 的 RE 归因链）。
#if NRC_GM_PLANE
    if (n >= 8) {
        DataCopyExtParams cpp;
        cpp.blockCount = (uint16_t)8u; cpp.blockLen = 4u;
        cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;
        DataCopyPadExtParams<float> ppp;
        ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
        DataCopyPad(c0, gx[0], cpp, ppp);
        DataCopyPad(c1, gx[1], cpp, ppp);
        if (DD == 3) { DataCopyPad(c2, gx[2], cpp, ppp); }
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        bool ok = true;
        for (uint32_t e = 0; e < 8u; ++e) {
            if (c0.GetValue(e) != xgp[e * (uint32_t)DD + 0u]) { ok = false; }
            if (c1.GetValue(e) != xgp[e * (uint32_t)DD + 1u]) { ok = false; }
            if (DD == 3) {
                if (c2.GetValue(e) != xgp[e * (uint32_t)DD + 2u]) { ok = false; }
            }
        }
        if (!ok) { return false; }
    }
#endif

    // ---- 索引表：A = 本地下标（GatherMask 落点直接是块内偏移）；B = 字节偏移（Gather 拆平面用）----
    // 恒等表（两路都用，int32 —— 与官方同题 kernel indexXTensor 和本仓 v344 真机形态一致）
    CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB);
#if !NRC_GM_PLANE
    // 字节偏移表（只给 Gather 用；**保持 uint32**，这是第 140/144 炮真机证过的形态，不并为 int32）
    for (uint32_t e = 0; e < (uint32_t)NB; ++e) {
        ix.SetValue(e, e * (uint32_t)(DD * 4));
    }
#endif
    PipeBarrier<PIPE_ALL>();

    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {
        const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;
            qy0.SetValue((uint32_t)q, yf[0]);
            qy1.SetValue((uint32_t)q, yf[1]);
            if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }
            qct.SetValue((uint32_t)q, 0u);
            const bool fl = !canScan;
            qfl.SetValue((uint32_t)q, fl ? 1u : 0u);
            if (!fl) { ++remain; }
        }
        PipeBarrier<PIPE_ALL>();

        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
            const int64_t valid = ((n - nbase) < NB) ? (n - nbase) : NB;
            const uint32_t nvu = (uint32_t)valid;
            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐

            // ---- 平面载入 ----
#if NRC_GM_PLANE
            DataCopyExtParams cpp;
            cpp.blockCount = (uint16_t)nvu; cpp.blockLen = 4u;
            cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;
            DataCopyPadExtParams<float> ppp;
            ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
            DataCopyPad(c0, gx[(uint32_t)(nbase * DD) + 0u], cpp, ppp);
            DataCopyPad(c1, gx[(uint32_t)(nbase * DD) + 1u], cpp, ppp);
            if (DD == 3) { DataCopyPad(c2, gx[(uint32_t)(nbase * DD) + 2u], cpp, ppp); }
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
#else
            const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));
            DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Duplicate(c0, GRID_FAR, (uint32_t)NB);
            Duplicate(c1, GRID_FAR, (uint32_t)NB);
            if (DD == 3) { Duplicate(c2, GRID_FAR, (uint32_t)NB); }
            PipeBarrier<PIPE_V>();
            Gather(c0, raw, ix, 0u, nvu);
            Gather(c1, raw, ix, 4u, nvu);
            if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
            PipeBarrier<PIPE_V>();
            // [v340 · lead 2026-11-20 04:1x 定案：**不加尾部投毒**] 官方同题 kernel
            //   （`build/refhunt/_driving/kernels__op_kernel__radius.cpp` L152/L157）就是
            //   "CompareScalar 用补齐后的 numBatchPointsAlignedX、GatherMask 用真实 numBatchPointsX"
            //   这个**不对称形态** ⇒ [valid, al) 的掩码位被 `maskCount = nvu` 排除在外，本来就对；
            //   越写出来的污染位由 GRID_FAR = 1e30 平方成 inf 挡住。少一层未经真机证的屏障舞。
#endif

            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----
            for (int64_t q = 0; q < nq; ++q) {
                if (qfl.GetValue((uint32_t)q) != 0u) { continue; }
                SetFlag<HardEvent::S_V>(0);
                WaitFlag<HardEvent::S_V>(0);
                const float yy0 = qy0.GetValue((uint32_t)q);
                const float yy1 = qy1.GetValue((uint32_t)q);
                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;

                // d2 = (x0-y0)^2 + (x1-y1)^2 [+ (x2-y2)^2] —— 与标量 oracle 的累加次序逐位相同
                Adds(d2, c0, -yy0, al);
                Mul(d2, d2, d2, al);
                Adds(tt, c1, -yy1, al);
                Mul(tt, tt, tt, al);
                Add(d2, d2, tt, al);
                if (DD == 3) {
                    Adds(tt, c2, -yy2, al);
                    Mul(tt, tt, tt, al);
                    Add(d2, d2, tt, al);
                }
                PipeBarrier<PIPE_V>();
                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);

                // ignore_same_index：全局号 j == i 必须剔除（本块内就是第 (i - nbase) 位）
                if (a.ignSame) {
                    const int64_t lx = (qbase + q) - nbase;
                    if (lx >= 0 && lx < valid) {
                        SetFlag<HardEvent::V_S>(0);
                        WaitFlag<HardEvent::V_S>(0);
                        const uint32_t w = (uint32_t)(lx >> 5);
                        const uint32_t bit = gLsb ? (uint32_t)(lx & 31) : (uint32_t)(31 - (lx & 31));
                        const uint32_t mw = mk32.GetValue(w);
                        mk32.SetValue(w, mw & ~(1u << bit));
                        SetFlag<HardEvent::S_V>(0);
                        WaitFlag<HardEvent::S_V>(0);
                    }
                }
                PipeBarrier<PIPE_V>();

                uint64_t selCnt = 0u;
                GatherMask(sel, ixs, mk32, true, nvu, {1, 1, 0, 0}, selCnt);
                PipeBarrier<PIPE_ALL>();

                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                int64_t take = (int64_t)selCnt;
                const int64_t room = kk - cntq;
                if (take > room) { take = room; }           // cnt > K ⇒ 截断（v332 同口径）
                for (int64_t t = 0; t < take; ++t) {
                    const int64_t v = (int64_t)sel.GetValue((uint32_t)t);
                    const int64_t g = nbase + v;   // sel 直接是块内下标 e（不再除 DD*4，无双换算）
                    RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                    ++cntq;
                }
                qct.SetValue((uint32_t)q, (uint32_t)cntq);
                if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(1);
            WaitFlag<HardEvent::V_MTE2>(1);
        }

        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = qbase + q;
            const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
            for (int64_t c = cs; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
    return true;
}

#endif  // RADIUS_HAVE_VEC

// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    // [v326] fp32 且单批（!seg）⇒ 走向量门控扫描（第 137 炮起的新主力路径）
    //   门控条件全部是**编译期或可证**的：`!FP16` 编译期常量；`!a.seg` 与 ① ② 两条等价性前提
    //   一一对应 ⇒ 其余所有格（fp16 的 c3/c5/c7、多批的 c2/c8）走的还是 v325 原路径，一个字节不动。
#ifdef RADIUS_HAVE_VEC
    if (!FP16 && !a.seg && a.n >= 256) {
        // [v332] 先试网格桶分块扫描（fp32 · 单批 · n ≥ 2048）；它自判"不划算"就交回门控全扫。
        //   门控（n ≥ 2048）之外的一切输入 —— fp16 / 多批 / 小 n —— 走的还是 v327 原路，一个字不动。
        if (a.n >= GRID_NB) {
            if (RadiusGridScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        }
        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
    // [v328] fp16 单批（!seg）⇒ 走 fp16 版向量门控扫描（与上面 fp32 那条**同一份门控**）：
    //   等价性前提与 fp32 完全相同（① !seg ⇒ 一条升序全长扫描；② probe 是死开关；
    //   ③ 门是超集、复核用原函数原阈值；④ ignSame/cnt 早退/空槽/32 B 行归属原样），
    //   再叠一条 fp16 专属的：y 解码与命中复核都调**原标量函数**，与基线逐位相同。
    //   `a.n >= 256` 以下（极短数组）继续走 v325 原路径：搬一次块的固定开销不划算。
    if (FP16 && !a.seg && a.n >= 256) {
        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }'''


def main():
    check = "--check" in sys.argv
    with io.open(PKG, "rb") as f:
        src = f.read().decode("utf-8")
    i0 = src.find(MARK_START)
    if i0 < 0:
        print("FAIL: start marker not found")
        return 2
    i1 = src.find(MARK_END, i0)
    if i1 < 0:
        print("FAIL: end marker not found")
        return 2
    old = src[i0:i1]
    # 判"已是新版"看整文件里的两个指纹（不用切片，切片边界随函数长度变）
    already = ("[v340] 内层 = 官方" in src) and ("GatherMask(sel, ix, mk32, true, nvu" in src)
    if check:
        print("CHECK: already_v340=%s old_len=%d" % (already, len(old)))
        return 0 if already else 1
    if already:
        print("SKIP: already v340")
        return 0
    new_src = src[:i0] + NEW + src[i1:]

    # 顺带删掉 r1 查出的死代码（RadiusGridAdv / RadiusGridWinCnt：全文件无调用点）
    d0 = new_src.find("// 逐路推进：把 ccur 推到本格内下一个**真命中**处")
    d1 = new_src.find("// 主扫描。返回 false")
    if d0 > 0 and d1 > d0:
        new_src = new_src[:d0] + new_src[d1:]
    data = new_src.encode("utf-8")
    with io.open(PKG, "wb") as f:
        f.write(data)
    print("WROTE bytes=%d crlf=%d md5=%s old_len=%d new_len=%d"
          % (len(data), data.count(b"\r\n"),
             hashlib.md5(data).hexdigest().upper(), len(old), len(NEW)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
