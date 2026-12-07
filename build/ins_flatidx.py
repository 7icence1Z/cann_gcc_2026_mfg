# -*- coding: utf-8 -*-
import io, re

P = 'ops/radius/v2277-flat-idx/op_kernel/radius.cpp'
src = io.open(P, encoding='utf-8', newline='').read()
assert 'RadiusFlatIdx2' not in src, 'already inserted'
lines = src.split('\n')

CODE = r'''
// ===================== [v2277 · FLAT-IDX · 方案 A] =====================
//   DD==2 / fp32 / !seg / !ignSame / bn==40：零 S1-S4、零排序、零 SyncAll、零 GM scratch。
//   P1 bbox：8 段 x 16 点抽样，每核抽全部 8 段 => 40 核逐位一致 => 无跨核归约。
//   P2 8 列 x 5 行矩形（bid=row*8+col）+ r 光晕 => j 升序全扫 + GatherMask 压实常驻池。
//   P3 每核矩形内再切 8x5 子格，子格池 = 其 3x3（R <= 256）=> 摊薄固定价。
//   P4 查询按子格矩形归组（纯 Maxs/Adds 谓词，无 floor / 无位运算 / 无 Select）。
//   P5 i 行整批预填 + j 行逐行 GatherMask，两行 Cast 成 int64 后一次 DataCopyPad。
//   ※ 任一核返回 false 即退回老路；两条路写出的值逐字节相同 => 重叠写良性。
__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a) {
    const int32_t bnI = (int32_t)a.bn, bidI = (int32_t)a.bid, kk = (int32_t)a.k;
    if (bnI != 40 || bidI < 0 || bidI >= 40) { return false; }
    if (kk <= 0 || (kk & 7) != 0 || kk > 64) { return false; }
    if (!(a.r > 0.0f)) { return false; }
    if (a.ignSame || a.seg || a.bx > 1 || a.by > 1) { return false; }
    const int64_t n = a.n, m = a.m;
    if (n < 4096 || n > 30720 || m < 512 || m > 30720) { return false; }
    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0) { return false; }
    if ((reinterpret_cast<uint64_t>(a.y) & 31u) != 0) { return false; }
    const int32_t kk8 = kk;                      // 门已保证 (kk & 7) == 0
    const int32_t PP = 256;                      // 子格池宽（8 的倍数）
    const int32_t NB = 8;                        // 一次并行查询数
    const int32_t PBLK = 512;
    const int32_t QCAP = 1024;
    const int32_t RCAP = 2048;
    const float PSN = 1.0e30f;
    RadiusCsrUB<2> u;
    GlobalTensor<float> gXP, gYP;
    gXP.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
    gYP.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
    GlobalTensor<int64_t> gO0, gO1;
    gO0.SetGlobalBuffer(a.o0); gO1.SetGlobalBuffer(a.o1);
    LocalTensor<float> resX = u.ppx, resY = u.ppy;
    LocalTensor<float> poolX = u.spA, poolY = u.spB;
    LocalTensor<int32_t> resJ = u.ppz.ReinterpretCast<int32_t>();
    LocalTensor<int32_t> poolJ = u.cidD;
    LocalTensor<int32_t> idx0 = u.cidE;
    LocalTensor<float> selX = u.qcb, selY = u.qcb[128];
    LocalTensor<float> qLx = u.hblk, qLy = u.hblk[1024];
    LocalTensor<int32_t> qiL = u.hblk[3072].ReinterpretCast<int32_t>();
    LocalTensor<int32_t> rampP = u.hblk[4096].ReinterpretCast<int32_t>();
    LocalTensor<int32_t> rampQ = u.hblk[6144].ReinterpretCast<int32_t>();
    LocalTensor<int32_t> rowI = u.row32;
    LocalTensor<float> ddx = u.dd, ddy = u.tmp;
    LocalTensor<float> tA = u.spA, tB = u.spB;
    const GatherMaskParams gp = {1, 1, 0, 0};
#define RADIUS_RGM(d, s, c, v) GatherMask((d).ReinterpretCast<int32_t>(), (s).ReinterpretCast<int32_t>(), u.msk.ReinterpretCast<uint32_t>(), true, (uint32_t)(c), gp, (v))

    // ---------- P1: bbox ----------
    float mnx = 3.4e38f, mny = 3.4e38f, mxx = -3.4e38f, mxy = -3.4e38f;
    for (int32_t b8 = 0; b8 < 8; ++b8) {
        int64_t st = ((n * (int64_t)b8) / 8LL) & ~(int64_t)15;
        if (st + 16 > n) { st = (n >= 16) ? (n - 16) : 0; }
        RadiusCsrLoadPts<2, false>(u.raw, u.halves, a.x, st, 16);
        for (int32_t t = 0; t < 16; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * 2));
            const float vy = u.raw.GetValue((uint32_t)(t * 2 + 1));
            if (vx < mnx) { mnx = vx; }
            if (vx > mxx) { mxx = vx; }
            if (vy < mny) { mny = vy; }
            if (vy > mxy) { mxy = vy; }
        }
    }
    const float spx = mxx - mnx, spy = mxy - mny;
    if (!(spx > 1.0e-30f) || !(spy > 1.0e-30f)) { return false; }
    const float cw = ((spx * 0.125f) > a.r) ? (spx * 0.125f) : a.r;
    const float rh = ((spy * 0.2f) > a.r) ? (spy * 0.2f) : a.r;
    const int32_t col = bidI & 7, rw = bidI >> 3;
    const float X0 = mnx + cw * (float)col, X1 = X0 + cw;
    const float Y0 = mny + rh * (float)rw, Y1 = Y0 + rh;
    const float qx0 = (col == 0) ? -3.0e38f : X0;
    const float qx1 = (col == 7) ? 3.0e38f : (X1 - cw * 1.0e-7f);
    const float qy0 = (rw == 0) ? -3.0e38f : Y0;
    const float qy1 = (rw == 4) ? 3.0e38f : (Y1 - rh * 1.0e-7f);
    const float px0 = (col == 0) ? -3.0e38f : (X0 - a.r);
    const float px1 = (col == 7) ? 3.0e38f : (X1 + a.r);
    const float py0 = (rw == 0) ? -3.0e38f : (Y0 - a.r);
    const float py1 = (rw == 4) ? 3.0e38f : (Y1 + a.r);
    const float sw = cw * 0.125f, sh = rh * 0.2f;

    // ---------- 常数坡道 ----------
    LocalTensor<int32_t> r8x = u.cidA, r8y = u.cidB;
    for (int32_t t = 0; t < PBLK; ++t) {
        r8x.SetValue((uint32_t)t, t * 8);
        r8y.SetValue((uint32_t)t, t * 8 + 4);
        idx0.SetValue((uint32_t)t, t);
        rampP.SetValue((uint32_t)t, t * 4);
    }
    for (int32_t q = 1; q < NB; ++q) { Adds(rampP[q * PP], rampP, (int32_t)0, PP); }
    for (int32_t q = 0; q < NB; ++q) { Duplicate(rampQ[q * PP], (int32_t)(4 * q), PP); }
    PipeBarrier<PIPE_ALL>();

    // ---------- P2: 常驻扫描 ----------
    int32_t nRes = 0;
    for (int64_t st = 0; st < n; st += PBLK) {
        int32_t cnt = (int32_t)((n - st < (int64_t)PBLK) ? (n - st) : (int64_t)PBLK);
        cnt = (cnt + 7) & ~7;
        DataCopy(u.raw, gXP[(uint32_t)(st * 2)], (uint32_t)(cnt * 2));
        PipeBarrier<PIPE_V>();
        Gather(ddx, u.raw, r8x.ReinterpretCast<uint32_t>(), 0, (uint32_t)cnt);
        Gather(ddy, u.raw, r8y.ReinterpretCast<uint32_t>(), 0, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
        Adds(tA, ddx, -px0, cnt); Maxs(tA, tA, 0.0f, cnt);
        Adds(tB, ddx, -px1, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -py0, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -py1, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
        if (nRes + cnt + 8 > RCAP) { return false; }
        uint64_t nhv = 0;
        RADIUS_RGM(resX[(uint32_t)nRes], ddx, cnt, nhv);
        const int32_t got = (int32_t)nhv;
        RADIUS_RGM(resY[(uint32_t)nRes], ddy, cnt, nhv);
        Adds(tB.ReinterpretCast<int32_t>(), idx0, (int32_t)st, cnt);
        RADIUS_RGM(resJ[(uint32_t)nRes], tB.ReinterpretCast<int32_t>(), cnt, nhv);
        const int32_t nEnd = (nRes + got + 7) & ~7;
        for (int32_t t = nRes + got; t < nEnd; ++t) {
            resX.SetValue((uint32_t)t, PSN);
            resY.SetValue((uint32_t)t, PSN);
            resJ.SetValue((uint32_t)t, (int32_t)-1);
        }
        nRes = nEnd;
        PipeBarrier<PIPE_V>();
    }

    // ---------- P3: 查询归组到本核矩形 ----------
    int32_t nqc = 0;
    for (int64_t st = 0; st < m; st += PBLK) {
        int32_t cnt = (int32_t)((m - st < (int64_t)PBLK) ? (m - st) : (int64_t)PBLK);
        cnt = (cnt + 7) & ~7;
        DataCopy(u.raw, gYP[(uint32_t)(st * 2)], (uint32_t)(cnt * 2));
        PipeBarrier<PIPE_V>();
        Gather(ddx, u.raw, r8x.ReinterpretCast<uint32_t>(), 0, (uint32_t)cnt);
        Gather(ddy, u.raw, r8y.ReinterpretCast<uint32_t>(), 0, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
        Adds(tA, ddx, -qx0, cnt); Maxs(tA, tA, 0.0f, cnt);
        Adds(tB, ddx, -qx1, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -qy0, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -qy1, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
        if (nqc + cnt + 8 > QCAP) { return false; }
        uint64_t nhv = 0;
        RADIUS_RGM(qLx[(uint32_t)nqc], ddx, cnt, nhv);
        const int32_t got = (int32_t)nhv;
        RADIUS_RGM(qLy[(uint32_t)nqc], ddy, cnt, nhv);
        Adds(tB.ReinterpretCast<int32_t>(), idx0, (int32_t)st, cnt);
        RADIUS_RGM(qiL[(uint32_t)nqc], tB.ReinterpretCast<int32_t>(), cnt, nhv);
        const int32_t qEnd = (nqc + got + 7) & ~7;
        for (int32_t t = nqc + got; t < qEnd; ++t) {
            qLx.SetValue((uint32_t)t, PSN);
            qLy.SetValue((uint32_t)t, PSN);
            qiL.SetValue((uint32_t)t, (int32_t)-1);
        }
        nqc = qEnd;
        PipeBarrier<PIPE_V>();
    }
    if (nqc == 0) { return true; }
    LocalTensor<int32_t> selI = u.cidE;
    LocalTensor<int32_t> gathJ = u.row32[1024];

    // ---------- P5: 逐子格 ----------
    for (int32_t s = 0; s < 40; ++s) {
        const int32_t scx = s & 7, scy = s >> 3;
        const float bx0 = X0 + sw * (float)(scx - 1), bx1 = X0 + sw * (float)(scx + 2);
        const float by0 = Y0 + sh * (float)(scy - 1), by1 = Y0 + sh * (float)(scy + 2);
        const float cx0 = X0 + sw * (float)scx, cx1 = cx0 + sw;
        const float cy0 = Y0 + sh * (float)scy, cy1 = cy0 + sh;
        uint64_t npv = 0;
        if (nRes > 0) {
            Adds(tA, resX, -bx0, nRes); Maxs(tA, tA, 0.0f, nRes);
            Adds(tB, resX, -bx1, nRes); Maxs(tB, tB, 0.0f, nRes);
            Add(tA, tA, tB, nRes);
            Adds(tB, resY, -by0, nRes); Maxs(tB, tB, 0.0f, nRes);
            Add(tA, tA, tB, nRes);
            Adds(tB, resY, -by1, nRes); Maxs(tB, tB, 0.0f, nRes);
            Add(tA, tA, tB, nRes);
            CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)nRes);
            PipeBarrier<PIPE_V>();
            RADIUS_RGM(poolX, resX, nRes, npv);
        }
        const int32_t nPool = (int32_t)npv;
        if (nPool > PP) { return false; }
        if (nRes > 0) {
            RADIUS_RGM(poolY, resY, nRes, npv);
            RADIUS_RGM(poolJ, resJ, nRes, npv);
        }
        const int32_t np8 = (nPool + 7) & ~7;
        for (int32_t t = nPool; t < np8; ++t) {
            poolX.SetValue((uint32_t)t, PSN);
            poolY.SetValue((uint32_t)t, PSN);
            poolJ.SetValue((uint32_t)t, (int32_t)-1);
        }
        if (np8 < PP) {
            Duplicate(poolX[(uint32_t)np8], PSN, PP - np8);
            Duplicate(poolY[(uint32_t)np8], PSN, PP - np8);
            Duplicate(poolJ[(uint32_t)np8], (int32_t)-1, PP - np8);
        }
        PipeBarrier<PIPE_V>();
        // 本子格的查询（矩形谓词）
        Adds(tA, qLx, -cx0, nqc); Maxs(tA, tA, 0.0f, nqc);
        Adds(tB, qLx, -cx1, nqc); Maxs(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        Adds(tB, qLy, -cy0, nqc); Maxs(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        Adds(tB, qLy, -cy1, nqc); Maxs(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)nqc);
        PipeBarrier<PIPE_V>();
        uint64_t nqv = 0;
        RADIUS_RGM(selX, qLx, nqc, nqv);
        const int32_t nqS = (int32_t)nqv;
        if (nqS == 0) { continue; }
        if (nqS > 128) { return false; }
        RADIUS_RGM(selY, qLy, nqc, nqv);
        RADIUS_RGM(selI, qiL, nqc, nqv);
        PipeBarrier<PIPE_V>();
        for (int32_t b = 0; b < nqS; b += NB) {
            const int32_t nb = ((nqS - b) < NB) ? (nqS - b) : NB;
            const int32_t tot = nb * PP;
            Gather(ddx, poolX, rampP.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);
            Gather(ddy, selX, rampQ.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);
            PipeBarrier<PIPE_V>();
            Sub(ddx, ddx, ddy, tot);
            Mul(ddx, ddx, ddx, tot);
            Gather(ddy, poolY, rampP.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);
            Gather(tA, selY, rampQ.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);
            PipeBarrier<PIPE_V>();
            Sub(ddy, ddy, tA, tot);
            Mul(ddy, ddy, ddy, tot);
            Add(ddx, ddx, ddy, tot);
            Duplicate(rowI, (int32_t)-1, 2 * nb * kk8);
            PipeBarrier<PIPE_V>();
            for (int32_t q = 0; q < nb; ++q) {
                const int32_t qi = selI.GetValue((uint32_t)(b + q));
                CompareScalar(u.msk, ddx[q * PP], a.r2, CMPMODE::LE, (uint32_t)PP);
                PipeBarrier<PIPE_V>();
                uint64_t nhv = 0;
                RADIUS_RGM(gathJ, poolJ, PP, nhv);
                int32_t nh = (int32_t)nhv;
                if (nh > kk8) { nh = kk8; }
                const int32_t nh8 = (nh + 7) & ~7;
                const uint32_t jOf = (uint32_t)(nb * kk8 + q * kk8);
                Adds(rowI[jOf], gathJ, (int32_t)0, kk8);
                for (int32_t t = nh; t < nh8; ++t) { rowI.SetValue(jOf + (uint32_t)t, (int32_t)-1); }
                if (nh8 < kk8) { Duplicate(rowI[jOf + (uint32_t)nh8], (int32_t)-1, kk8 - nh8); }
                if (nh > 0) {
                    Duplicate(rowI[(uint32_t)(q * kk8)], qi, nh8);
                    for (int32_t t = nh; t < nh8; ++t) {
                        rowI.SetValue((uint32_t)(q * kk8 + t), (int32_t)-1);
                    }
                }
                PipeBarrier<PIPE_ALL>();
            }
            PipeBarrier<PIPE_V>();
            Cast(u.hits.ReinterpretCast<int64_t>(), rowI, RoundMode::CAST_NONE, 2 * nb * kk8);
            PipeBarrier<PIPE_ALL>();
            for (int32_t q = 0; q < nb; ++q) {
                const int32_t irow = (int32_t)selI.GetValue((uint32_t)(b + q)) * kk;
                DataCopyPad(gO0[(uint32_t)irow], u.hits.ReinterpretCast<int64_t>()[(uint32_t)(q * kk8)],
                            {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                DataCopyPad(gO1[(uint32_t)irow],
                            u.hits.ReinterpretCast<int64_t>()[(uint32_t)(nb * kk8 + q * kk8)],
                            {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
            }
            PipeBarrier<PIPE_ALL>();
        }
    }
#undef RADIUS_RGM
    return true;
}
'''

old_d = '                if (td_.d == 2u) {\n                    if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }'
new_d = ('                if (td_.d == 2u) {\n'
         '                    if (RadiusFlatIdx2(args_)) { return; }   // [v2277 FLAT-IDX] 失败即回退\n'
         '                    if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }')
s2 = '\n'.join(lines)
assert old_d in s2, 'dispatch anchor missing'
s2 = s2.replace(old_d, new_d, 1)
assert 'RadiusFlatIdx2(args_)' in s2
l2 = s2.split('\n')
a2 = None
for i, l in enumerate(l2):
    if l.startswith('template bool RadiusGlobalCSR<2, false, RadiusCsrNoSync>'):
        a2 = i
        break
assert a2 is not None
while a2 > 0 and (l2[a2 - 1].strip() == '' or l2[a2 - 1].lstrip().startswith('//')):
    a2 -= 1
out = '\n'.join(l2[:a2]) + CODE + '\n' + '\n'.join(l2[a2:])
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
sz = len(out.encode('utf-8'))
print('size=%d total=%d headroom=%d crlf=%d' % (sz, sz + 22801 + 1562 + 3430,
      389000 - sz - 22801 - 1562 - 3430, out.count('\r\n')))
