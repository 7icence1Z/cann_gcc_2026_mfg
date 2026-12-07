# -*- coding: utf-8 -*-
"""v2271-c3-rawscan：从 v2265 整目录复制 + 插入新臂 + 插入派发（只新建，不改既有包）。"""
import io, os, shutil, hashlib, sys

SRC = r'ops/radius/v2265-c5-postS-ign'
DST = r'ops/radius/v2271-c3-rawscan'

ARM = r'''
// ============================================================================
// [v2271 · 唯一机制变量] c3 档「Chunk-Outer + Query-Tile + 整批早退」原始扫描
//   血统 `ops/radius/v2265-c5-postS-ign`。零全局索引、零 SyncAll、零 workspace。
//   外层按块扫点（每块只 DMA + Cast + 一次常量用户掩码解交错），内层遍历本片仍活跃
//   的查询做 d2 掩码、压实、按扫描序追加；整片全满即 break（稠密 1–2 块即停）。
//   入口判决只读 shape / 对齐 / 16 点样本（同一份输入 ⇒ 全核同值 ⇒ 判决一致），
//   且全部 `return false` 都发生在**任何向量动作之前**（本臂无任何跨核动作）。
//   真机安全：所有向量写基址 8 lane（32 B）对齐、长度 8 的倍数；暂存用 float
//   （j < 2^24 精确可表示），空洞填 -1.0f，末尾用 GT 掩码压实 ⇒ 无 int32 比较。
// ============================================================================
struct RadiusC3RsUB {
    static constexpr int32_t QT  = 16;                 // 每片查询数
    static constexpr int32_t KK  = 64;                 // 门内固定 k == 64
    static constexpr int32_t B   = 1024;               // 每块点数（16 的倍数 ⇒ fp16 DMA）
    static constexpr int32_t AL  = 1088;               // 64 对齐上界
    static constexpr int32_t ST  = 256;                // 每查询暂存 lane 数（≥ KK + 7*块数）
    static constexpr int32_t BASE = 8192;
    static constexpr int32_t oRAW = BASE;
    static constexpr int32_t oHAL = oRAW + 2 * B * 4;
    static constexpr int32_t oPX  = oHAL + 2 * B * 2;
    static constexpr int32_t oPY  = oPX  + AL * 4;
    static constexpr int32_t oDD  = oPY  + AL * 4;
    static constexpr int32_t oTT  = oDD  + AL * 4;
    static constexpr int32_t oRMV = oTT  + AL * 4;
    static constexpr int32_t oJVF = oRMV + AL * 4;
    static constexpr int32_t oSEL = oJVF + AL * 4;
    static constexpr int32_t oMK  = oSEL + AL * 4;
    static constexpr int32_t oDM  = oMK  + 256;
    static constexpr int32_t oSTG = oDM  + 1024;
    static constexpr int32_t oH32 = oSTG + QT * ST * 4;
    static constexpr int32_t oH64 = oH32 + QT * KK * 4;
    static constexpr int32_t oQLX = oH64 + QT * KK * 8;
    static constexpr int32_t oQLY = oQLX + QT * 4;
    static constexpr int32_t oQRW = oQLY + QT * 4;
    static constexpr int32_t oQRH = oQRW + QT * 2 * 4;
    static constexpr int32_t oWF  = oQRH + QT * 2 * 2;
    static constexpr int32_t oWI  = oWF  + (KK + 8) * 4;
    static constexpr int32_t oW2F = oWI  + (KK + 8) * 4;
    static constexpr int32_t oMKQ = oW2F + KK * 4;
    static constexpr int32_t end  = oMKQ + 64;
};
static_assert(RadiusC3RsUB::end <= 188928, "v2271-c3-rawscan UB budget");
static_assert(RadiusC3RsUB::ST >= RadiusC3RsUB::KK + 7 * 24, "v2271 staging covers pads");

template <int DD, bool FP16>
__aicore__ __attribute__((noinline)) bool RadiusC3RawScan(const RadiusCoreArgs &a) {
    if constexpr (DD != 2) { return false; }
    else if constexpr (!FP16) { return false; }
    else {
    using U = RadiusC3RsUB;
    // ---------- 0. 门：只看 shape / 对齐 / 样本密度（全核同值；无向量动作） ----------
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }
    const int64_t n  = a.n;
    const int64_t m  = a.m;
    const int64_t kk = a.k;
    const int64_t bn = a.bn;
    if (bn < 2 || a.bid < 0 || a.bid >= bn) { return false; }
    if (kk != (int64_t)U::KK || m < 1) { return false; }
    if (n < 2048 || n > 24576) { return false; }        // c3 签名；块数 ≤ 24 ⇒ 暂存够
    if (!(a.r > 0.0f) || !(a.r2 > 0.0f) || !(a.r2 <= 3.402823466e38f)) { return false; }
    if ((((uint64_t)(uintptr_t)a.o0) & 31u) != 0u) { return false; }
    if ((((uint64_t)(uintptr_t)a.o1) & 31u) != 0u) { return false; }

    // ---------- 1. 16 点样本 ⇒ 域包 ⇒ 预期命中数（同一份输入 ⇒ 全核同值） ----------
    {
        const int32_t SP = 16;
        float smx = 3.402823466e38f, sMx = -3.402823466e38f;
        float smy = 3.402823466e38f, sMy = -3.402823466e38f;
        for (int32_t t = 0; t < SP; ++t) {
            float p0 = 0.0f, p1 = 0.0f, p2 = 0.0f;
            RadiusLoadPoint<2, true>(a.x, (int64_t)t, p0, p1, p2);
            if (p0 < smx) { smx = p0; }
            if (p0 > sMx) { sMx = p0; }
            if (p1 < smy) { smy = p1; }
            if (p1 > sMy) { sMy = p1; }
        }
        const float dx = sMx - smx;
        const float dy = sMy - smy;
        if (!(dx > 0.0f) || !(dy > 0.0f)) { return false; }
        const float rr = a.r;
        const float hEst = (float)(int32_t)n * 3.14159265358979f * rr * rr / (dx * dy);
        if (!(hEst >= (float)(int32_t)(4 * (int32_t)U::KK))) { return false; }   // 稀疏 ⇒ 退回基线
    }

    // ---------- 2. 查询切片（与基线逐位同式 ⇒ 各核片长和 == m） ----------
    const int64_t qA = m * a.bid / bn;
    const int64_t qB = m * (a.bid + 1) / bn;
    if (qA >= qB) { return true; }

    // ---------- 3. UB 段 ----------
    LocalTensor<float>   raw (TPosition::VECCALC, U::oRAW, (uint32_t)(2 * U::B));
    LocalTensor<half>    hal (TPosition::VECCALC, U::oHAL, (uint32_t)(2 * U::B));
    LocalTensor<float>   px  (TPosition::VECCALC, U::oPX,  (uint32_t)U::AL);
    LocalTensor<float>   py  (TPosition::VECCALC, U::oPY,  (uint32_t)U::AL);
    LocalTensor<float>   dd  (TPosition::VECCALC, U::oDD,  (uint32_t)U::AL);
    LocalTensor<float>   tt  (TPosition::VECCALC, U::oTT,  (uint32_t)U::AL);
    LocalTensor<float>   rmv (TPosition::VECCALC, U::oRMV, (uint32_t)U::AL);
    LocalTensor<float>   jvf (TPosition::VECCALC, U::oJVF, (uint32_t)U::AL);
    LocalTensor<float>   sel (TPosition::VECCALC, U::oSEL, (uint32_t)U::AL);
    LocalTensor<uint8_t> mkv (TPosition::VECCALC, U::oMK,  256u);
    LocalTensor<int32_t> dmsk(TPosition::VECCALC, U::oDM, 1024);
    LocalTensor<float>   stg (TPosition::VECCALC, U::oSTG, (uint32_t)(U::QT * U::ST));
    LocalTensor<int32_t> h32 (TPosition::VECCALC, U::oH32, (uint32_t)(U::QT * U::KK));
    LocalTensor<int64_t> h64 (TPosition::VECCALC, U::oH64, (uint32_t)(U::QT * U::KK));
    LocalTensor<float>   qlx (TPosition::VECCALC, U::oQLX, (uint32_t)U::QT);
    LocalTensor<float>   qly (TPosition::VECCALC, U::oQLY, (uint32_t)U::QT);
    LocalTensor<float>   qrw (TPosition::VECCALC, U::oQRW, (uint32_t)(U::QT * 2));
    LocalTensor<half>    qrh (TPosition::VECCALC, U::oQRH, (uint32_t)(U::QT * 2));
    LocalTensor<float>   wf  (TPosition::VECCALC, U::oWF,  (uint32_t)(U::KK + 8));
    LocalTensor<int32_t> wi  (TPosition::VECCALC, U::oWI,  (uint32_t)(U::KK + 8));
    LocalTensor<float>   w2f (TPosition::VECCALC, U::oW2F, (uint32_t)U::KK);
    LocalTensor<int32_t> w2i = w2f.template ReinterpretCast<int32_t>();
    LocalTensor<uint8_t> mkq (TPosition::VECCALC, U::oMKQ, 64u);
    LocalTensor<int32_t> mkqI = mkq.template ReinterpretCast<int32_t>();

    const uint32_t dwords = (uint32_t)(U::B * 2 / 32);        // 解交错掩码每面 64 字
    RadiusBuildDeintMask<2>(dmsk, dwords);
    for (int32_t t = 0; t < 8; ++t) { rmv.SetValue((uint32_t)t, (float)(int32_t)t); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t sp = 8; sp * 2 <= U::B; sp <<= 1) {
        Adds(rmv[sp], rmv[0], (float)(int32_t)sp, (uint32_t)sp);
        PipeBarrier<PIPE_V>();
    }
    PipeBarrier<PIPE_ALL>();

    int32_t cnt[U::QT];
    int32_t pos[U::QT];

    // ---------- 4. 查询分片 ----------
    for (int64_t t0 = qA; t0 < qB; t0 += (int64_t)U::QT) {
        const int32_t nq = (int32_t)((qB - t0 < (int64_t)U::QT) ? (qB - t0) : (int64_t)U::QT);
        int32_t active = nq;
        // 查询坐标：与点同一布局 ⇒ 同一套 DMA + 常量掩码解交错
        {
            const int32_t qbulk = nq & ~15;
            if (qbulk > 0) {
                GlobalTensor<half> gq;
                gq.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.y));
                DataCopy(qrh, gq[(uint32_t)(t0 * 2)], (uint32_t)(qbulk * 2));
                SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
                Cast(qrw, qrh, RoundMode::CAST_NONE, qbulk * 2);
                PipeBarrier<PIPE_V>();
                uint64_t rq = 0;
                LocalTensor<int32_t> qrwI = qrw.template ReinterpretCast<int32_t>();
                GatherMask(qlx.template ReinterpretCast<int32_t>(), qrwI,
                           dmsk.template ReinterpretCast<uint32_t>(), true, (uint32_t)(qbulk * 2), {1, 1, 0, 0}, rq);
                PipeBarrier<PIPE_V>();
                GatherMask(qly.template ReinterpretCast<int32_t>(), qrwI,
                           dmsk[dwords].template ReinterpretCast<uint32_t>(), true, (uint32_t)(qbulk * 2), {1, 1, 0, 0}, rq);
                PipeBarrier<PIPE_V>();
            }
            for (int32_t t = qbulk; t < nq; ++t) {
                float p0 = 0.0f, p1 = 0.0f, p2 = 0.0f;
                RadiusLoadPoint<2, true>(a.y, t0 + (int64_t)t, p0, p1, p2);
                qlx.SetValue((uint32_t)t, p0);
                qly.SetValue((uint32_t)t, p1);
            }
            PipeBarrier<PIPE_ALL>();
        }
        for (int32_t t = 0; t < nq; ++t) {
            cnt[t] = 0;
            pos[t] = 0;
            Duplicate(stg[t * U::ST], -1.0f, (int32_t)U::ST);
        }
        PipeBarrier<PIPE_V>();

        // ---------- 5. 外层：块（每块只解交错一次） ----------
        for (int64_t st = 0; st < n && active > 0; st += (int64_t)U::B) {
            const int32_t len  = (int32_t)((n - st < (int64_t)U::B) ? (n - st) : (int64_t)U::B);
            const int32_t al   = (len + 63) & ~63;
            const int32_t bulk = len & ~15;
            if (bulk > 0) {
                GlobalTensor<half> gx;
                gx.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
                DataCopy(hal, gx[(uint32_t)(st * 2)], (uint32_t)(bulk * 2));
                SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
                Cast(raw, hal, RoundMode::CAST_NONE, bulk * 2);
                PipeBarrier<PIPE_V>();
                uint64_t r0 = 0;
                LocalTensor<int32_t> rawI = raw.template ReinterpretCast<int32_t>();
                GatherMask(px.template ReinterpretCast<int32_t>(), rawI,
                           dmsk.template ReinterpretCast<uint32_t>(), true, (uint32_t)(bulk * 2), {1, 1, 0, 0}, r0);
                PipeBarrier<PIPE_V>();
                GatherMask(py.template ReinterpretCast<int32_t>(), rawI,
                           dmsk[dwords].template ReinterpretCast<uint32_t>(), true, (uint32_t)(bulk * 2), {1, 1, 0, 0}, r0);
                PipeBarrier<PIPE_V>();
            }
            for (int32_t t = bulk; t < len; ++t) {
                float p0 = 0.0f, p1 = 0.0f, p2 = 0.0f;
                RadiusLoadPoint<2, true>(a.x, st + (int64_t)t, p0, p1, p2);
                px.SetValue((uint32_t)t, p0);
                py.SetValue((uint32_t)t, p1);
            }
            PipeBarrier<PIPE_ALL>();
            if (al > len) {
                Duplicate(px[len], 3.402823466e38f, (int32_t)(al - len));
                Duplicate(py[len], 3.402823466e38f, (int32_t)(al - len));
            }
            Adds(jvf, rmv, (float)(int32_t)st, (uint32_t)al);   // 全局 j（pad lane 越界，d2 = inf 不入选）
            PipeBarrier<PIPE_V>();

            // ---------- 6. 内层：本片仍活跃的查询 ----------
            for (int32_t t = 0; t < nq; ++t) {
                if (cnt[t] >= (int32_t)U::KK) { continue; }
                const float qx = qlx.GetValue((uint32_t)t);
                const float qy = qly.GetValue((uint32_t)t);
                const int64_t qi = t0 + (int64_t)t;
                Adds(dd, px, -qx, (uint32_t)al);
                PipeBarrier<PIPE_V>();
                Mul(dd, dd, dd, (uint32_t)al);
                PipeBarrier<PIPE_V>();
                Adds(tt, py, -qy, (uint32_t)al);
                PipeBarrier<PIPE_V>();
                Mul(tt, tt, tt, (uint32_t)al);
                PipeBarrier<PIPE_V>();
                Add(dd, dd, tt, (uint32_t)al);
                PipeBarrier<PIPE_V>();
                if (a.ignSame && st <= qi && qi < st + (int64_t)len) {
                    RadiusMutable(dd).SetValue((uint32_t)(qi - st), 3.402823466e38f);
                    PipeBarrier<PIPE_ALL>();
                }
                CompareScalar(mkv, dd, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                Duplicate(sel, -1.0f, (int32_t)al);            // 压实后 [c, al) 置 -1（尾部安全）
                PipeBarrier<PIPE_V>();
                uint64_t rc = 0;
                GatherMask(sel.template ReinterpretCast<int32_t>(), jvf.template ReinterpretCast<int32_t>(),
                           mkv.template ReinterpretCast<uint32_t>(), true, (uint32_t)al, {1, 1, 0, 0}, rc);
                PipeBarrier<PIPE_ALL>();
                int32_t c = (int32_t)rc;
                if (c > 0) {
                    const int32_t room = (int32_t)U::KK - cnt[t];
                    if (c > room) { c = room; }
                    const int32_t cz = (c + 7) & ~7;            // 8 的倍数 ⇒ 32 B 对齐写
                    // [c, cz) 的尾部 lane **不需要**补 -1：`sel` 在 GatherMask 之前已整体填 -1
                    //   ⇒ 未截断时 (c == rc) 尾部本来就是 -1；被截断时 (c == room) 尾部是**真实命中**，
                    //   同样按扫描序有效（写回只取前 KK 个）。**绝不能**再 `Duplicate(sel[c & ~7], -1, 8)`：
                    //   那会把 [c&~7, c) 里已压实好的有效命中覆盖掉（v2271 第一版就是这么错的）。
                    Adds(stg[t * U::ST + pos[t]], sel, 0.0f, (uint32_t)cz);
                    PipeBarrier<PIPE_V>();
                    cnt[t] += c;
                    pos[t] += cz;
                    if (cnt[t] >= (int32_t)U::KK) { --active; }
                }
            }
        }

        // ---------- 7. 整片写回：out 行连续 ⇒ 每面一次 DataCopyPad ----------
        for (int32_t t = 0; t < nq; ++t) {                      // 暂存 -> 压实 -> 行
            Duplicate(wf, -1.0f, (int32_t)((U::KK + 8) & ~7));
            PipeBarrier<PIPE_V>();
            CompareScalar(mkv, stg[t * U::ST], -0.5f, CMPMODE::GT, (int32_t)U::ST);
            PipeBarrier<PIPE_V>();
            uint64_t rg = 0;
            GatherMask(wf.template ReinterpretCast<int32_t>(), stg[t * U::ST].template ReinterpretCast<int32_t>(),
                       mkv.template ReinterpretCast<uint32_t>(), true, (uint32_t)U::ST, {1, 1, 0, 0}, rg);
            PipeBarrier<PIPE_V>();
            Cast(h32[t * U::KK], wf, RoundMode::CAST_ROUND, (int32_t)U::KK);
            PipeBarrier<PIPE_V>();
            Cast(h64[t * U::KK], h32[t * U::KK], RoundMode::CAST_NONE, (int32_t)U::KK);
            PipeBarrier<PIPE_V>();
        }
        SetFlag<HardEvent::V_MTE3>(0); WaitFlag<HardEvent::V_MTE3>(0);
        {
            GlobalTensor<int64_t> g1;
            g1.SetGlobalBuffer(&a.o1[t0 * (int64_t)U::KK]);
            DataCopyPad(g1, h64, {1, (uint32_t)((int64_t)nq * U::KK * 8), 0, 0, 0});
        }
        SetFlag<HardEvent::MTE3_V>(0); WaitFlag<HardEvent::MTE3_V>(0);
        for (int32_t t = 0; t < nq; ++t) {                      // 面 0：前 cnt 槽 = 查询号，其余 -1
            const int32_t c = cnt[t];
            Duplicate(wi, (int32_t)(-1), (int32_t)((U::KK + 8) & ~7));
            Duplicate(w2f, 0.0f, (int32_t)U::KK);
            PipeBarrier<PIPE_V>();
            Adds(w2i, w2i, (int32_t)(t0 + (int64_t)t), (uint32_t)U::KK);
            PipeBarrier<PIPE_V>();
            const uint32_t w0 = (c >= 32) ? 0xFFFFFFFFu : ((c <= 0) ? 0u : ((1u << c) - 1u));
            const int32_t  c2 = c - 32;
            const uint32_t w1 = (c2 >= 32) ? 0xFFFFFFFFu : ((c2 <= 0) ? 0u : ((1u << c2) - 1u));
            mkqI.SetValue(0u, (int32_t)w0);
            mkqI.SetValue(1u, (int32_t)w1);
            PipeBarrier<PIPE_ALL>();
            uint64_t rp = 0;
            GatherMask(wi.template ReinterpretCast<int32_t>(), w2i,
                       mkq.template ReinterpretCast<uint32_t>(), true, (uint32_t)U::KK, {1, 1, 0, 0}, rp);
            PipeBarrier<PIPE_V>();
            Cast(h64[t * U::KK], wi, RoundMode::CAST_NONE, (int32_t)U::KK);
            PipeBarrier<PIPE_V>();
        }
        SetFlag<HardEvent::V_MTE3>(0); WaitFlag<HardEvent::V_MTE3>(0);
        {
            GlobalTensor<int64_t> g0;
            g0.SetGlobalBuffer(&a.o0[t0 * (int64_t)U::KK]);
            DataCopyPad(g0, h64, {1, (uint32_t)((int64_t)nq * U::KK * 8), 0, 0, 0});
        }
        SetFlag<HardEvent::MTE3_V>(0); WaitFlag<HardEvent::MTE3_V>(0);
    }
    return true;
    }
}
'''

DISPATCH_ANCHOR = 'if (RadiusGlobalCSR<2, true>(args_, DevSyncAll{})) { return; }'
DISPATCH_NEW = 'if (RadiusC3RawScan<2, true>(args_)) { return; }\n                    ' + DISPATCH_ANCHOR
# 臂定义必须落在 `[CORE-BEGIN]`/`[CORE-END]` 之间：本地 hostsim 只编译那一段
# （落在外面 ⇒ 本地门禁一个字节都看不到新臂，34/34 会退化成"旧路自比旧路"）。
CLASS_ANCHOR = '// ======== [CORE-END] ========'


def main():
    if os.path.isdir(DST):
        print('DST already exists:', DST)
        return 1
    shutil.copytree(SRC, DST)
    p = os.path.join(DST, 'op_kernel', 'radius.cpp')
    src = io.open(p, encoding='utf-8', newline='').read()
    assert src.count(CLASS_ANCHOR) == 1, src.count(CLASS_ANCHOR)
    assert src.count(DISPATCH_ANCHOR) == 1, src.count(DISPATCH_ANCHOR)
    out = src.replace(CLASS_ANCHOR, ARM + '\n' + CLASS_ANCHOR)
    out = out.replace(DISPATCH_ANCHOR, DISPATCH_NEW)
    assert out.count('RadiusC3RawScan<2, true>(args_)') == 1
    io.open(p, 'w', encoding='utf-8', newline='\n').write(out)
    print('patched', p, len(out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
